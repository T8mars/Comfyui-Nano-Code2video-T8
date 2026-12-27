from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import json, zipfile, struct, io
import pytest
from PIL import Image
from nano_film.common import Home, FilmError, key, inside, write_json, file_sha, safe_error
from nano_film.assets import Catalog, glb_info
from nano_film.project import (
    template,
    shot,
    timeline,
    total,
    validate,
    ProjectStore,
    patch_sheet,
    protect,
    retime,
    GROUPS,
)
from nano_film.director import suggest, parse_reply, model_path
from nano_film.render import render_key, options, preview_indices
from nano_film.production import resize
from nano_film import audio
from studio.service import Studio
from nano_film.agent import Tools


@pytest.fixture
def home(tmp_path):
    return Home(tmp_path / "私有 资料", base=tmp_path / "独立 端")


@pytest.mark.parametrize(
    "raw", ["/home/owner/movie.mp4", "file:///tmp/movie.mp4", r"\\server\share\stuff", "//NAS/share/scene"]
)
def test_portable_project_ignores_no_extension_paths(raw):
    p = template()
    p["extension"] = {"nested": [raw]}
    with pytest.raises(FilmError):
        validate(p)
    p["extension"] = {"nested": ["01/03/2026 · A/B", "光 / 影"]}
    validate(p)


@pytest.mark.parametrize("kind,count", [("product", 3), ("walk", 3), ("music", 6), ("blank", 1)])
@pytest.mark.parametrize("fps", [1, 23, 24, 25, 30, 60, 120])
def test_templates(kind, count, fps):
    p = template(kind, fps=fps)
    assert len(p["shots"]) == count
    assert total(p) == (12 if count > 1 else 4) * fps
    assert list(timeline(p))[-1][2] == total(p)
    for s in p["shots"]:
        assert all(0 <= f < s["frames"] for f in preview_indices(s))
        assert preview_indices(s)[0] == 0 and preview_indices(s)[-1] == s["frames"] - 1


def test_chinese_instruction(home):
    p = template()
    p["locks"] = ["scene"]
    plan = suggest(home, p, "只给 S02 加一个向左环绕 45° 的版本，末尾停 8 帧")
    after, diff = patch_sheet(p, plan["changes"], plan["revision"])
    assert [d["id"] for d in diff] == ["S02"]
    assert after["shots"][1]["hold"] == 8 and after["shots"][1]["end_az"] == -18
    assert after["takes"]["S02"][0]["shot"] == p["shots"][1]
    assert after["shots"][0] == p["shots"][0] and after["shots"][2] == p["shots"][2]
    assert p["scene"] == after["scene"]
    assert suggest(home, p, "第二镜匀速推近")["changes"][0]["id"] == "S02"


@pytest.mark.parametrize(
    "target", ["S02", "s02", "S2", "Ｓ０２", "第二镜", "第二个镜头", "第 2 个镜头", "第2镜头", "镜头 2"]
)
def test_select_one_adjacent_chinese(home, target):
    p = template()
    plan = suggest(home, p, f"只改{target}向左绕45度，末尾停8帧，别动其他镜头")
    assert [d["id"] for d in plan["changes"]] == ["S02"]
    fields = plan["changes"][0]["set"]
    assert (fields["end_az"], fields["hold"]) == (-18, 8)


@pytest.mark.parametrize(
    "text,ids",
    [
        ("只改S99推近", None),
        ("第零镜拉远", None),
        ("第4个镜头推近", None),
        ("S01-S03推近", None),
        ("只给S01绕拍", ["S02"]),
        ("S03固定机位", ["S99"]),
        ("不要改S02，向右绕30度", None),
        ("别改S01，S01左绕", None),
        ("S01向左绕，S99向右绕", None),
        ("不要改任何镜头", None),
    ],
)
def test_ambiguous_or_invalid_scope_stops_before_request(home, text, ids):
    class NoCalls:
        def complete(self, *args, **kwargs):
            pytest.fail("发起了不应发送的请求")

    with pytest.raises(FilmError):
        suggest(home, template(), text, ids, provider="zzai", client=NoCalls(), authorized=True)


def test_scope_is_chronological_and_preserves_ids(home):
    p = template()
    p["shots"].reverse()
    assert list(d["id"] for d in suggest(home, p, "第一镜右绕60度")["changes"]) == ["S03"]
    plan = suggest(home, p, "别动S03和S01，只给S02右绕60度", ["S01", "S02", "S03"])
    assert [d["id"] for d in plan["changes"]] == ["S02"]
    assert plan["changes"][0]["set"]["end_az"] == 87
    both = suggest(home, p, "S01、S03拉远")
    assert [x["id"] for x in both["changes"]] == ["S03", "S01"]
    assert all(x["set"]["move"] == "pull" for x in both["changes"])


def test_per_shot_numeric_directives(home):
    p = template()
    plan = suggest(home, p, "S01推近，35mm；S02向左环绕45度，末尾停8帧。第三个镜头固定机位，85毫米")
    a, b, c = [op["set"] for op in plan["changes"]]
    assert [x["move"] for x in (a, b, c)] == ["dolly", "orbit", "still"]
    assert a["lens"] == 35 and c["lens"] == 85 and "lens" not in b
    assert b["hold"] == 8 and "hold" not in a and "hold" not in c
    assert b["end_az"] == -18


def test_preservation_is_not_a_move(home):
    p = template()
    with pytest.raises(FilmError):
        suggest(home, p, "S02不要向左绕")
    assert [d["id"] for d in suggest(home, p, "第二镜向左绕45度别动其他镜头")["changes"]] == ["S02"]
    assert all(s["set"]["lens"] == 85 for s in suggest(home, p, "镜头85mm")["changes"])


def test_unknown_instruction_is_not_an_automatic_request(home):
    with pytest.raises(FilmError):
        suggest(home, template(), "随便想一个故事")
    assert not home.folder("cloud").exists()


@pytest.mark.parametrize(
    "name,value",
    [
        ("camera", {"hold": 1}),
        ("light", {"lighting": "sun"}),
        ("edit", {"title": "不可改"}),
        ("object", {"spin": 45}),
        ("source", {"fit": "trim"}),
    ],
)
def test_lock_groups(name, value):
    p = template()
    shot(p, "S02")["locks"] = [name]
    with pytest.raises(FilmError):
        patch_sheet(p, [{"id": "S02", "set": value}])


@pytest.mark.parametrize(
    "lock,field,value", [("scene", "scene", None), ("sequence", "shots", None), ("audio", "volume", 0.1)]
)
def test_global_locks(lock, field, value):
    p = template()
    p["locks"] = [lock]
    q = deepcopy(p)
    if field == "scene":
        q["scene"]["yaw"] = 1
    elif field == "shots":
        q["shots"].reverse()
    else:
        q[field] = value
    with pytest.raises(FilmError):
        protect(p, q)


def test_instruction_has_priority_over_gguf(home):
    class Local:
        def complete(self, *args, **kw):
            return (
                '{"shots":[{"label":"弧光","move":"still","lighting":"sun","note":"有光掠过","ease":"smooth"}]}',
                {"total_tokens": 123},
            )

    changes = suggest(
        home, template(), "第二镜向左环绕45度，末尾停8帧", provider="zzai", authorized=True, client=Local()
    )
    assert changes["changes"][0]["set"]["end_az"] == -18
    assert changes["changes"][0]["set"]["move"] == "orbit"
    assert changes["usage"]["total_tokens"] == 123


def test_reject_invalid_response(home):
    class Broken:
        def complete(self, *args, **kw):
            return '{"shots":[{"move":"run_some_code","script":"bad"}]}', {}

    p = template()
    with pytest.raises(FilmError):
        suggest(home, p, "只改第二镜", provider="zzai", client=Broken())
    assert p["revision"] == 0
    for raw in ["{}", "未返回内容", '{"shots":34}']:
        with pytest.raises(FilmError):
            parse_reply(raw)


def test_cache_invalidation(home):
    p = template()
    params = options(home, p, "draft")
    ids = lambda q: [render_key(q, s, params, 1) for s in q["shots"]]
    a = ids(p)
    p["volume"] = 0.37
    shot(p, "S02")["label"] = "test"
    shot(p, "S03")["title"] = "test"
    assert ids(p) == a
    shot(p, "S02")["end_az"] += 10
    b = ids(p)
    assert [x != y for x, y in zip(a, b)] == [False, True, False]
    p["scene"]["roughness"] = 0.91
    assert all(x != y for x, y in zip(ids(p), b))
    assert render_key(p, p["shots"][0], params, 2) != ids(p)[0]


def test_save_compare_swap_and_restore(home):
    db = ProjectStore(home)
    p = db.save(template())
    a = deepcopy(p)
    a["name"] = "新名字"
    updated = db.save(a)
    with pytest.raises(FilmError):
        db.save(p)
    q = db.restore(p["id"], 1, 2)
    assert (q["revision"], q["name"]) == (3, p["name"])
    assert db.load(p["id"], 2) == updated
    assert db.save(q) == q


def test_optimistic_concurrency(home):
    db = ProjectStore(home)
    p = db.save(template())

    def run(i):
        try:
            db.save({**p, "name": "修订 " + str(i)})
            return True
        except FilmError:
            return False

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(run, range(6))) == 1
    assert db.load(p["id"])["revision"] == 2


def test_retime_keyframes():
    s = shot(template(), "S03")
    s["keys"] = [{"f": 0, "az": 0}, {"f": 95, "az": 60}]
    retime(s, 48)
    assert [x["f"] for x in s["keys"]] == [0, 47] and s["hold"] == 8
    retime(s, 120, "speed")
    assert s["hold"] == 80 and s["keys"][1]["f"] == 47
    with pytest.raises(FilmError):
        retime(s, 10, "speed")
    retime(s, 1)
    assert s["hold"] == 0 and s["title_from"] == 0


def test_music_snap():
    p = template("music")
    q = deepcopy(p)
    p["beats"] = [i * 11 for i in range(25)]
    audio.snap(p, 4)
    assert total(q) == total(p)
    assert [s["frames"] for s in p["shots"]] == [44, 44, 44, 44, 44, 68]
    with pytest.raises(FilmError):
        audio.snap(q, 24)


@pytest.mark.parametrize("ratio", ["16:9", "9:16", "4:5", "1:1", "4:3", "original"])
def test_ratio(ratio):
    p = template()
    r = resize(p, ratio)
    assert r["width"] % 2 == r["height"] % 2 == 0
    if ratio == "9:16":
        assert (r["width"], r["height"]) == (720, 1280)
        assert shot(r, "S03")["title_pos"] == "bottom"
    assert shot(p, "S03")["title_pos"] == "right"


@pytest.mark.parametrize(
    "value", ["../file", ".", r"..\escape", "con", "PRN", "LPT1", "C:/bad", "s02/2", "", 5]
)
def test_invalid_ids(value):
    with pytest.raises(FilmError):
        key(value)


@pytest.mark.parametrize(
    "value", ["C:/a/private", r"C:\users\test", "https://example.invalid/x", "sk-" + "a" * 36]
)
def test_project_leaks(value):
    p = template()
    p["unknown"] = value
    with pytest.raises(FilmError):
        validate(p)


def test_bad_fields():
    p = template()
    s = shot(p, "S02")
    for changes in [
        {"locks": ["other"]},
        {"lens": float("nan")},
        {"hold": 96},
        {"frames": False},
        {"keys": [{"f": 105, "az": 6}]},
    ]:
        q = deepcopy(p)
        shot(q, "S02").update(changes)
        with pytest.raises(FilmError):
            validate(q)
    with pytest.raises(FilmError):
        patch_sheet(p, [dict(id="S02", set={"python": 'print("x")'})])
    with pytest.raises(FilmError):
        patch_sheet(p, [dict(id="S02", set={"hold": 1})], expected=2)


def test_path_and_duplicate_handles(tmp_path, home):
    roots = [tmp_path / "模型 A", tmp_path / "模型 B"]
    for i, folder in enumerate(roots):
        folder.mkdir()
        (folder / "版本.gguf").write_bytes(b"GGUF" + bytes([i]))
    (roots[0] / "bad.gguf").write_bytes(b"bad")
    (roots[0] / "image.safetensors").write_bytes(b"ignored")
    home.settings({"models": list(map(str, roots))})
    idx = list(Catalog(home).scan())
    assert sum(1 for item in idx if item["compatible"]) == 2
    assert not home.folder("models").exists()
    with pytest.raises(FilmError):
        model_path(home, "版本.gguf")
    assert model_path(home, str(roots[0] / "版本.gguf")) == roots[0] / "版本.gguf"
    home.settings({"models": [str(roots[1])]})
    assert model_path(home, "版本.gguf") == roots[1] / "版本.gguf"


def test_exchange_and_relocate(home, tmp_path):
    p = template()
    p["future_field"] = {"keep": 123}
    cat = Catalog(home)
    image = tmp_path / "构图 参考.png"
    Image.new("RGB", (12, 16), "#faf0f3").save(image)
    aid = cat.import_file(p, image)
    p["scene"]["texture"] = aid
    archive = cat.pack(p, tmp_path / "作品.nfilm")
    with zipfile.ZipFile(archive) as z:
        assert len(z.namelist()) == 2
        assert str(tmp_path) not in z.read("project.json").decode()
    second = Catalog(Home(tmp_path / "第二套", base=tmp_path / "nothing"))
    q = second.unpack(archive)
    assert q["id"] != p["id"] and q["future_field"] == p["future_field"]
    assert file_sha(second.resolve(q, aid)) == file_sha(image)
    new = tmp_path / "新 素材盘"
    new.mkdir()
    path = image.rename(new / "重新定位.png")
    assert cat.missing(p) == [aid]
    home.settings({"assets": [str(new)]})
    assert cat.resolve(p, aid) == path
    assert Studio(home).activate(ProjectStore(home).save(p))["unknown"] == ["future_field"]


def test_refuse_extras(home, tmp_path):
    zpath = tmp_path / "bad.nfilm"
    with zipfile.ZipFile(zpath, "w") as z:
        z.writestr("project.json", json.dumps(template()))
        z.writestr("../extra", "bad")
    with pytest.raises(FilmError):
        Catalog(home).unpack(zpath)
    assert not (tmp_path / "extra").exists()


def test_invalid_glb(tmp_path):
    f = tmp_path / "外部数据.glb"
    b = json.dumps(dict(meshes=[{}], buffers=[dict(uri="relative.bin")])).encode()
    f.write_bytes(struct.pack("<4s4I", b"glTF", 2, 20 + len(b), len(b), 0x4E4F534A) + b)
    with pytest.raises(FilmError):
        glb_info(f)


def test_mcp_boundaries(home):
    p = ProjectStore(home).save(template())
    t = Tools(home, only=p["id"])
    a = {"project": p["id"], "revision": p["revision"]}
    for name, data in [
        ("create_project", {"name": "no"}),
        ("read_project", {"project": "elsewhere"}),
        ("produce", {**a, "mode": "movie"}),
        ("export_project", {**a, "approved": True}),
        ("apply_proposal", {**a, "proposal": "a", "approved": True}),
    ]:
        with pytest.raises(FilmError):
            t.call(name, data)
    d = t.call("propose", {**a, "instruction": "第二镜向左环绕45度，末尾停8帧"})
    assert d["diff"][0]["id"] == "S02"
    assert ProjectStore(home).load(p["id"]) == p
    assert Studio(home).operate("proposals", a)[0]["id"] == d["proposal"]
    assert all("cloud" not in row["name"] for row in t.list_tools())


def test_local_independence(home, monkeypatch):
    monkeypatch.setenv("PATH", "")
    gui = Studio(home)
    r = gui.boot()
    assert "cloud_enabled" not in r["config"]["values"]
    assert not r["config"]["tools"]["blender"]
    with pytest.raises(FilmError):
        gui.operate("cloud_history_bad", {})
    assert gui.operate("history", {"project": r["project"]["id"]})[0]["revision"] == 1
