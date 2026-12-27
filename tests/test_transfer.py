"""Cross-surface operations must be reversible, frame-exact and local."""

import json
import random
from copy import deepcopy
from itertools import combinations
from pathlib import Path
import zipfile
import pytest

from nano_film.agent import Tools
from nano_film.assets import Catalog
from nano_film.common import Home, FilmError, file_sha, read_json
from nano_film.editing import (
    MATCH_GROUPS,
    match_shots,
    match_changes,
    section_for,
    title_cues,
    subtitles,
    active_copy,
    export_file,
)
from nano_film.project import template, validate, shot, retime, camera_key, total, ProjectStore, key
from studio.service import Studio


def prepared():
    p = template()
    src = shot(p, "S01")
    dst = shot(p, "S02")
    src.update(
        hold=7, curve_end=0.5, spin_end=37, title="云 白", subtitle="BETWEEN", title_from=24, title_to=72
    )
    src["object_track"] = [dict(f=0, scale=0.5), dict(f=88, scale=2.0)]
    camera_key(src, 39, dict(az=60, lens=45))
    retime(dst, 48)
    p["comments"] = [dict(shot="S02", f=21, text="别动这条批注")]
    return validate(p)


@pytest.mark.parametrize(
    "groups", [list(x) for size in range(1, 5) for x in combinations(MATCH_GROUPS, size)]
)
def test_matching_scales_only_requested_groups(groups):
    p = prepared()
    original = deepcopy(p)
    targets = ["S02", "S03"]
    q, diff = match_shots(p, "S01", targets, groups)
    preview, before = match_shots(p, "S01", targets, groups, apply=False)
    assert preview == p == original and before == diff
    assert {d["id"] for d in diff} == set(targets)
    assert total(q) == total(p) and q["comments"] == p["comments"]
    assert shot(q, "S01") == shot(p, "S01")
    for sid in targets:
        assert q["takes"][sid][-1]["shot"] == shot(p, sid)
        target = shot(q, sid)
        src = deepcopy(shot(p, "S01"))
        retime(src, target["frames"])
        fields = set.union(*(MATCH_GROUPS[g] for g in groups))
        assert all(target[k] == (src[k] if k in fields else shot(p, sid)[k]) for k in target)
    assert not any(
        key in ["frames", "locks", "note", "label", "replacement"] for d in diff for key in d["fields"]
    )


def test_match_clears_stale_camera_curve_and_respects_replacements():
    p = prepared()
    shot(p, "S02")["curve_end"] = 0.5
    shot(p, "S02").update(replacement="X", source_in=0.1, source_out=0.4)
    p["assets"]["X"] = dict(name="x.mp4", kind="video", ext="mp4", sha="e" * 64)
    q, d = match_shots(p, "S03", ["S02"], ["camera"])
    assert shot(q, "S02")["curve_end"] == 1 and shot(q, "S02")["replacement"] == "X"
    assert shot(q, "S02")["source_out"] == 0.4
    with pytest.raises(FilmError, match="一致"):
        match_shots(q, "S03", ["S02"], ["camera"])


@pytest.mark.parametrize(
    ("group", "lock"), [("camera", "camera"), ("light", "light"), ("object", "object"), ("titles", "edit")]
)
def test_match_locked_last_shot_aborts_everything(group, lock):
    p = prepared()
    shot(p, "S03")["locks"] = [lock]
    old = deepcopy(p)
    with pytest.raises(FilmError, match="S03"):
        match_shots(p, "S01", ["S02", "S03"], [group])
    assert old == p


@pytest.mark.parametrize(
    ("targets", "groups"),
    [
        ([], ["light"]),
        (["S02", "S02"], ["camera"]),
        (["S01"], ["object"]),
        (["S02"], []),
        (["S04"], ["camera"]),
        (["S02"], ["source"]),
        (["S03"], ["light", "light"]),
        ([[]], ["camera"]),
    ],
)
def test_invalid_transfers(targets, groups):
    with pytest.raises(FilmError):
        match_changes(prepared(), "S01", targets, groups)


def test_transfer_random_short_and_long_timelines():
    rng = random.Random(712928)
    for _ in range(200):
        p = prepared()
        dst = shot(p, "S02")
        retime(
            dst, rng.choice([1, 2, 3, 4, 24, 45, 120, 14400, rng.randint(1, 1000)]), comments=p["comments"]
        )
        q, d = match_shots(p, "S01", ["S02"], list(MATCH_GROUPS))
        t = shot(q, "S02")
        assert len(d) == 1 and max(x["f"] for x in t["keys"]) <= t["frames"] - 1
        assert t["title_from"] < (t["title_to"] or t["frames"]) <= t["frames"]
        assert q["comments"] == p["comments"]


def test_active_copy_contains_needed_assets_and_no_notes():
    p = prepared()
    for i, kind, ext in [
        (1, "audio", "wav"),
        (2, "video", "mp4"),
        (3, "texture", "png"),
        (4, "env", "hdr"),
        (5, "glb", "glb"),
        (6, "glb", "glb"),
        (7, "glb", "glb"),
        (8, "video", "mp4"),
    ]:
        p["assets"][f"A{i}"] = dict(name=f"a{i}.{ext}", kind=kind, ext=ext, sha=str(i) * 64)
    p["audio"] = "A1"
    p["scene"].update(
        preset="glb",
        model="A5",
        texture="A3",
        env="A4",
        props=[
            dict(shape="glb", model="A6", color="#ffcc00", size=[1] * 3, rotation=[0] * 3, location=[0] * 3)
        ],
    )
    p["shots"][0]["replacement"] = "A2"
    p["takes"]["S01"] = [dict(id="old", name="旧视频", shot=dict(p["shots"][0], replacement="A8"))]
    before = deepcopy(p)
    q = active_copy(p)
    assert p == before
    assert set(q["assets"]) == {f"A{i}" for i in range(1, 7)}
    assert not q["takes"] and not q["comments"] and all(not s["note"] for s in q["shots"])
    q["scene"]["preset"] = "primitives"
    r = active_copy(q)
    assert "A5" not in r["assets"] and not r["scene"]["model"] and "A6" in r["assets"]


def test_missing_unused_asset_active_export_roundtrip(tmp_path):
    h = Home(tmp_path)
    cat = Catalog(h)
    p = prepared()
    import wave

    file = tmp_path / "score.wav"
    with wave.open(str(file), "wb") as out:
        out.setparams((1, 2, 48000, 0, "NONE", "uncompressed"))
        out.writeframes(b"\0\0" * 4800)
    audio = p["audio"] = cat.import_file(p, file)
    p["assets"]["absent"] = dict(name="gone.mp4", kind="video", ext="mp4", sha="e" * 64)
    p["takes"]["S01"] = [dict(id="old", name="旧视频", shot=dict(p["shots"][0], replacement="absent"))]
    svc = Studio(h)
    p = svc.db.save(p)
    ref = dict(project=p["id"], revision=p["revision"])
    details = svc.operate("handoff", ref)
    assert details["active"] == [audio] and len(details["titles"]) == 2
    with pytest.raises(FilmError):
        svc.operate("export", dict(ref, format="nfilm"))
    zipfile_path = Path(svc.operate("export", dict(ref, format="active")))
    with zipfile.ZipFile(zipfile_path) as z:
        assert set(z.namelist()) == {"project.json", "media/" + audio + ".wav"}
        assert z.read("media/" + audio + ".wav") == file.read_bytes()
    fresh = Catalog(Home(tmp_path / "fresh"))
    q = fresh.unpack(zipfile_path)
    assert not fresh.missing(q) and not q["takes"] and not q["comments"]
    assert file_sha(fresh.resolve(q, audio)) == file_sha(file)
    assert svc.db.load(p["id"]) == p and svc.cat.missing(p) == ["absent"]


@pytest.mark.parametrize("fps", [1, 23, 24, 25, 29, 30, 59, 60, 120])
def test_srt_uses_absolute_cuts(fps, tmp_path):
    p = template(fps=fps)
    for i, s in enumerate(p["shots"]):
        s.update(title=f"第{i + 1}幕\n上", subtitle="落版", title_from=0, title_to=0)
        retime(s, 1 + i)
    text = subtitles(p)
    assert "00:00:00,000 --> " in text and text.count(" --> ") == 3
    assert "第2幕 上\r\n落版" in text
    intervals = [line.split(" --> ") for line in text.splitlines() if " --> " in line]
    assert all(a[1] == b[0] for a, b in zip(intervals, intervals[1:]))
    dest = export_file(Home(tmp_path), p, tmp_path, "film", "srt")
    assert dest.read_bytes().decode("utf-8-sig") == text
    assert title_cues(p)[-1]["end"] == total(p)


def test_export_errors(tmp_path):
    h = Home(tmp_path)
    for mode, name in [("bad", "x"), ("active", ".."), ("srt", "x")]:
        with pytest.raises(FilmError):
            export_file(h, template("blank"), tmp_path, name, mode)


def test_match_proposal_studio_and_agent(tmp_path):
    h = Home(tmp_path)
    studio = Studio(h)
    p = studio.db.save(prepared())
    ref = dict(project=p["id"], revision=p["revision"])
    data = dict(targets=["S02"], groups=["light", "titles"])
    a = studio.operate("match", dict(ref, source="S01", **data))
    client = Tools(h, write=True, only=p["id"])
    b = client.call("propose", dict(ref, match_from="S01", **data))
    assert a["diff"] == b["diff"] and a["changes"] == b["changes"]
    for wrong in (dict(ref, match_from="S01"), dict(ref, match_from="S01", instruction="推近", **data)):
        with pytest.raises(FilmError):
            client.call("propose", wrong)
    assert studio.db.load(p["id"]) == p
    applied = client.call("apply_proposal", dict(ref, proposal=b["proposal"], approved=True))
    ref["revision"] = applied["revision"]
    for mode in ("active", "srt", "json"):
        out = client.call("export_project", dict(ref, approved=True, format=mode))
        assert (h.directory("exports") / out["file"]).is_file()
    with pytest.raises(FilmError):
        studio.operate("apply", a)


@pytest.mark.parametrize(
    "ids,mode,a,b",
    [
        ([], "movie", 1, 2),
        (["S01", "S02"], "movie", 1, 2),
        (["S02"], "boards", 4, 8),
        (["S02"], "movie", 41, 49),
        (["S01"], "movie", 8, 8),
        (["S02"], "movie", 0.1, 0),
    ],
)
def test_invalid_section(ids, mode, a, b):
    with pytest.raises(FilmError):
        section_for(prepared(), ids, mode, a, b)


def test_agent_section_quota(tmp_path, monkeypatch):
    h = Home(tmp_path)
    h.settings({"agent_max_frames": 8})
    monkeypatch.setattr(h, "tool", lambda *args: "blender")
    monkeypatch.setattr("nano_film.agent.subprocess.Popen", lambda *a, **k: None)
    tool = Tools(h, full=True)
    p = tool.projects.save(prepared())
    base = dict(project=p["id"], revision=1, shots=["S02"], mode="movie", start=40, end=0)
    out = tool.call("produce", base)
    req = read_json(h.root / "jobs" / out["job"] / "request.json")
    assert req["section"] == [40, 48] and out["frame_budget"] == 8
    for data in (dict(base, start=39), dict(base, start=48), dict(base, shots=[]), dict(base, mode="boards")):
        with pytest.raises(FilmError):
            tool.call("produce", data)


def test_sound_snap_validates_before_persist(tmp_path):
    svc = Studio(Home(tmp_path))
    p = svc.db.save(prepared())
    ref = dict(project=p["id"], revision=p["revision"])
    for every in (0, -2, 1.5, True, "2", 1):
        with pytest.raises(FilmError):
            svc.operate(
                "snap", dict(ref, sound=dict(audio="", beats=[], audio_offset=0, volume=2), every=every)
            )
        assert p == svc.db.load(p["id"])
