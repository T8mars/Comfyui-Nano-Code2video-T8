"""Portable upgrade and recoverability tests. Failures use isolated fixtures."""

from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
import json, shutil
import pytest
from PIL import Image
from nano_film.common import Home, FilmError, read_json, write_json, file_sha, Cancelled
from nano_film.project import template, ProjectStore
from nano_film import render
from nano_film.assets import Catalog
from studio.service import Studio


@pytest.fixture
def session(tmp_path):
    h = Home(tmp_path / "工作空间", tmp_path / "旧版 程序")
    exe = h.base / "tools/blender/blender.exe"
    exe.parent.mkdir(exist_ok=True, parents=True)
    exe.write_bytes(b"placeholder for tests only")
    p = ProjectStore(h).save(template(width=64, height=64))
    return h, p, render.options(h, p, "draft")


def test_disk_full_abort_and_retry(session, monkeypatch):
    h, p, opts = session
    w = Studio(h)
    monkeypatch.setattr(render.shutil, "disk_usage", lambda _p: SimpleNamespace(free=0))
    monkeypatch.setattr(
        render, "run", lambda *a, **k: pytest.fail("disk preflight should skip external tools")
    )
    j = w.enqueue(dict(project=p["id"], revision=1, mode="frame", ids=["S01"], quality="draft", frame=2))
    with pytest.raises(FilmError, match="磁盘"):
        w.produce(j, lambda e: None)
    state = read_json(w.job_file(j["id"]))
    assert state["state"] == "failed" and "磁盘" in state["error"] and j["id"] not in w._jobs
    record = next(h.directory("exports").glob("*/*/render.local.json"))
    assert read_json(record)["state"] == "interrupted"
    nxt = w.enqueue(dict(retry=j["id"]))
    assert nxt["id"] != j["id"] and nxt["revision"] == 1 and nxt["options"] == j["options"]
    w.stop(nxt["id"])
    with pytest.raises(Cancelled):
        w.produce(nxt, lambda e: None)
    assert not w._jobs


def fake_render(monkeypatch, errors=()):
    requests = []

    def run(args, **kwargs):
        req = read_json(args[-1])
        requests.append(req["frames"])
        if len(requests) in errors:
            raise FilmError("CUDA out of memory")
        dest = Path(req["dest"])
        if req["save_blend"]:
            (dest / "scene.blend").write_bytes(b"generated scene" * 100)
            kwargs["on_line"]('NF|{"event":"saved"}')
        (dest / "frames").mkdir(exist_ok=True)
        for frame in req["frames"]:
            Image.new("RGB", (64, 64), (frame, 10, 30)).save(dest / "frames" / f"{frame:06}.png")
            kwargs["on_line"]("NF|" + json.dumps(dict(event="frame", frame=frame)))

    monkeypatch.setattr(render, "run", run)
    return requests


def test_out_of_vram_manual_cpu_retry(session, monkeypatch):
    h, p, opts = session
    calls = fake_render(monkeypatch, {1})
    renderer = render.Renderer(h)
    with pytest.raises(FilmError, match="out of memory"):
        renderer.render(p, "S02", opts, [4, 5])
    assert len(calls) == 1
    result = renderer.render(p, "S02", dict(opts, device="CPU"), [4, 5])
    assert result["rendered"] == 2 and result["reused"] == 0
    assert result["meta"]["params"]["device"] == "CPU"
    assert not list((h.directory("cache") / "shots").glob("*/call-*.json"))


def test_damaged_frame_and_hand_edited_scene(session, monkeypatch):
    h, p, opts = session
    requests = fake_render(monkeypatch)
    renderer = render.Renderer(h)
    r = renderer.render(p, "S01", opts, [0, 1, 2])
    changed = Path(r["blend"])
    changed.write_bytes(b"user changes saved separately" * 60)
    old = file_sha(changed)
    Path(r["rgb"][1]).write_bytes(b"truncated")
    r = renderer.render(p, "S01", opts, [0, 1, 2])
    assert r["rendered"] == 1 and r["reused"] == 2
    assert requests == [[0, 1, 2], [1]]
    preserved = list(changed.parent.glob("preserved-*.blend"))
    assert len(preserved) == 1 and file_sha(preserved[0]) == old
    assert file_sha(changed) != old
    assert render.png_ok(Path(r["rgb"][1]), 64, 64)


def test_private_upgrade_and_remove(session, tmp_path):
    h, p, opts = session
    shared = tmp_path / "共享库"
    shared.mkdir()
    f = shared / "保留.gguf"
    f.write_bytes(b"GGUF dummy metadata")
    before = file_sha(f)
    h.settings({"models": [str(shared)]})
    lesson = Path(__file__).resolve().parents[1] / "sample/AURA.nfilm"
    gui = Studio(h)
    loaded = gui.operate("import", gui.allow(lesson))
    x = deepcopy(loaded["project"])
    x["name"] = "旧项目"
    x = gui.db.save(x)
    assert not gui.cat.missing(x)
    backup = tmp_path / "新版 程序" / "Library"
    shutil.copytree(h.root, backup)
    h.root.rename(tmp_path / "原资料 已移走")
    h.base.rename(tmp_path / "旧程序 已移走")
    new = Home(backup, base=backup.parent)
    restored = Studio(new).boot()
    assert restored["project"] == x and not restored["missing"]
    assert ProjectStore(new).load(x["id"], 1)["name"] == loaded["project"]["name"]
    assert [p["path"] for p in Catalog(new).scan()] == [str(f)]
    new.settings({"models": []})
    assert f.exists() and file_sha(f) == before and not any(Catalog(new).scan())


def test_default_node_and_studio_data_separation(tmp_path, monkeypatch):
    monkeypatch.delenv("NANOFILM_HOME", raising=False)
    x = Home(base=tmp_path / "便携应用")
    node = Home(tmp_path / "插件/Library", base=tmp_path / "插件")
    a = Studio(x).boot()["project"]
    b = ProjectStore(node).save(template("music"))
    assert not ProjectStore(node).path(a["id"]).exists()
    assert not ProjectStore(x).path(b["id"]).exists()
    x.base.rename(tmp_path / "工作台已卸载")
    assert ProjectStore(node).load(b["id"]) == b
    node.base.rename(tmp_path / "插件已卸载")
    backup = Home(base=tmp_path / "工作台已卸载")
    assert ProjectStore(backup).load(a["id"]) == a


def test_read_json_during_atomic_replace(tmp_path, monkeypatch):
    import os

    path = tmp_path / "status.json"
    path.write_bytes(b'\xef\xbb\xbf{"state":"done"}')
    original = Path.open
    fails = 0

    def sharing(self, *args, **kwargs):
        nonlocal fails
        if self == path and fails < 3 and os.name == "nt":
            fails += 1
            raise PermissionError("File is being renamed")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", sharing)
    assert read_json(path, {"state": "old"}) == {"state": "done"}
    assert fails == (3 if os.name == "nt" else 0)
    with pytest.raises(FilmError, match="清单过大"):
        read_json(path, limit=4)
    assert read_json(tmp_path / "missing", []) == []
    with pytest.raises(FileNotFoundError):
        read_json(tmp_path / "missing")


def test_persistent_denial_never_returns_empty_config(tmp_path, monkeypatch):
    path = tmp_path / "config.json"

    def blocked(self, *args, **kwargs):
        raise PermissionError("persistent")

    monkeypatch.setattr(Path, "open", blocked)
    monkeypatch.setattr("time.sleep", lambda t: None)
    with pytest.raises(PermissionError):
        read_json(path, {})


@pytest.mark.parametrize("flag", ["running", "queued"])
def test_interrupted_worker_detection(session, flag):
    import time
    from nano_film.common import lock
    from nano_film.agent import Tools

    h, p, opts = session
    tool = Tools(h, False, True, p["id"])
    folder = h.folder("jobs") / "test"
    write_json(folder / "request.json", {"project": p["id"], "revision": 1})
    state = {"state": flag, "job": "test", "updated": time.time() - 80}
    write_json(folder / "status.json", state)
    call = lambda action: tool.call(action, {"job": "test"})
    # A heavy frame may legitimately take longer than the heartbeat.
    with lock(folder / "worker.lock"):
        assert call("status") == state
        with pytest.raises(FilmError, match="仍在执行"):
            call("resume")
    assert call("status")["state"] == "interrupted"
    assert read_json(folder / "status.json")["state"] == "interrupted"
    assert len(list(h.folder("jobs").iterdir())) == 1


def test_failed_worker_launch_visible(session, monkeypatch):
    from nano_film.agent import Tools

    h, p, _ = session
    tool = Tools(h)

    def fail(*args, **kw):
        raise OSError("test launch failure")

    monkeypatch.setattr("subprocess.Popen", fail)
    with pytest.raises(OSError):
        tool.produce(p, {"mode": "boards", "quality": "draft"})
    [entry] = h.folder("jobs").glob("*/status.json")
    assert read_json(entry)["state"] == "failed"


def test_concurrent_desktop_and_abandoned_job(session):
    import time
    from concurrent.futures import ThreadPoolExecutor

    h, p, _ = session
    a = Studio(h)
    b = Studio(h)
    job = a.enqueue(dict(project=p["id"], revision=1, mode="boards", quality="draft"))
    rid = job["id"]

    def retry(app):
        try:
            return app.enqueue(dict(retry=rid))
        except FilmError:
            return None

    assert retry(a) is None and retry(b) is None
    assert b.job_list(p["id"])[0]["external"]
    assert not a.job_list(p["id"])[0].get("external")
    a.release(rid)
    assert b.job_list(p["id"])[0]["state"] == "interrupted"
    with ThreadPoolExecutor(2) as pool:
        got = list(pool.map(retry, [a, b]))
    assert sum(bool(x) for x in got) == 1
    app, nxt = next((app, x) for app, x in zip([a, b], got) if x)
    assert retry(a) is None
    app.stop(nxt["id"])
    with pytest.raises(Cancelled):
        app.produce(nxt, lambda e: None)
    assert {r["state"] for r in b.job_list(p["id"])} == {"cancelled", "interrupted"}
    assert not app._leases and not app._jobs
    assert read_json(a.job_file(rid))["continued"] == nxt["id"]


def test_job_release_on_storage_failure(session, monkeypatch):
    h, p, _ = session
    a = Studio(h)
    job = a.enqueue(dict(project=p["id"], revision=1, mode="boards", quality="draft"))

    def blocked(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr("studio.service.write_json", blocked)
    with pytest.raises(OSError):
        a.produce(job, lambda e: None)
    assert not a._leases and not a._jobs
    assert Studio(h).job_list(p["id"])[0]["state"] == "interrupted"


def test_per_project_limit_and_bad_jobs(session):
    h, p, _ = session
    a = Studio(h)
    job = a.enqueue(dict(project=p["id"], revision=1, mode="boards", quality="draft"))
    a.release(job["id"])
    for i in range(102):
        ident = "b" + str(i)
        a.job_file(ident).write_text(json.dumps(dict(job, id=ident, project="other")), encoding="utf-8")
    a.job_file("malformed").write_text("not json")
    assert a.job_list(p["id"])[0]["id"] == job["id"]
    write_json(a.db.path(p["id"]) / "proposals" / "invalid.json", [])
    assert a.operate("proposals", dict(project=p["id"], revision=1)) == []


def test_agent_resume_repeated_request_queues_one_worker(session, monkeypatch):
    import time
    from concurrent.futures import ThreadPoolExecutor
    from nano_film.agent import Tools

    h, p, _ = session
    tool = Tools(h)
    spawned = []
    monkeypatch.setattr("subprocess.Popen", lambda cmd, **kwargs: spawned.append(cmd))
    folder = h.folder("jobs") / "test"
    write_json(
        folder / "request.json", {"project": p["id"], "revision": 1, "mode": "boards", "quality": "draft"}
    )
    write_json(folder / "status.json", {"state": "failed", "job": "test", "updated": time.time()})
    with ThreadPoolExecutor(4) as pool:
        calls = list(pool.map(lambda _: tool.call("resume", {"job": "test"}), range(4)))
    assert len({r["job"] for r in calls}) == len(spawned) == 1
    assert calls[0]["job"] != "test"


def test_renderer_copy_retains_cache_but_different_binary_invalidates(session, tmp_path, monkeypatch):
    import os

    h, p, options = session
    calls = fake_render(monkeypatch)
    original = Path(h.tool("blender"))
    a = render.Renderer(h).render(p, "S01", options, [3])
    alternate = tmp_path / "外接软件" / "blender.exe"
    alternate.parent.mkdir()
    shutil.copyfile(original, alternate)
    os.utime(alternate, (1600000000, 1600000000))
    h.settings({"blender": str(alternate)})
    b = render.Renderer(h).render(p, "S01", options, [3])
    assert original.stat().st_mtime_ns != alternate.stat().st_mtime_ns
    assert b["reused"] == 1 and a["cache_key"] == b["cache_key"] and calls == [[3]]
    alternate.write_bytes(b"Z" * original.stat().st_size)
    c = render.Renderer(h).render(p, "S01", options, [3])
    assert c["cache_key"] != a["cache_key"] and c["rendered"] == 1 and calls == [[3], [3]]


def test_failed_fsync_keeps_original_and_removes_temp(tmp_path, monkeypatch):
    manifest = tmp_path / "state.json"
    write_json(manifest, {"ok": True})

    def fail(fd):
        raise OSError("no disk space")

    monkeypatch.setattr("os.fsync", fail)
    with pytest.raises(OSError):
        write_json(manifest, {"ok": False})
    assert read_json(manifest) == {"ok": True} and not list(tmp_path.glob(".stage-*.tmp"))


@pytest.mark.parametrize(
    "options",
    [
        {"ratios": []},
        {"ratios": ["1:1", "1:1"]},
        {"ratios": ["9:16", "n/a"]},
        {"section": [0, 12]},
        {"section": [48, 48], "ids": ["S02"]},
        {"section": [92, 97], "ids": ["S02"]},
        {"section": [0, 12], "ids": ["S02"], "mode": "boards"},
        {"ids": ["S99"]},
        {"ids": ["S01", "S01"]},
        {"mode": "frame", "frame": -2},
        {"mode": "frame", "frame": 0.5},
        {"mode": "frame", "frame": 96},
        {"samples": 1025},
        {"controls": "maybe"},
        {"keep_frames": "yes"},
        {"device": "invalid"},
    ],
)
def test_bad_jobs_rejected_before_queue(session, options):
    from nano_film.production import render_movie

    h, p, _ = session
    studio = Studio(h)
    task = dict(project=p["id"], revision=p["revision"], mode="movie", quality="draft")
    task.update(options)
    with pytest.raises(FilmError):
        studio.enqueue(task)
    if "ratios" not in options:
        with pytest.raises(FilmError):
            render_movie(h, p, **options)
    assert not studio._jobs and not studio._leases and not studio.job_list(p["id"])
    assert not h.directory("exports").exists()


def test_no_retry_for_another_project(session):
    h, p, _ = session
    a = Studio(h)
    j = a.enqueue(dict(project=p["id"], revision=1, mode="boards", quality="draft"))
    a.release(j["id"])
    with pytest.raises(FilmError, match="项目"):
        a.enqueue(dict(project="different", retry=j["id"]))
    assert "continued" not in read_json(a.job_file(j["id"]))
    r = a.enqueue(dict(project=p["id"], retry=j["id"]))
    assert r["project"] == j["project"] and r["name"] == p["name"]
    a.release(r["id"])


def test_analyze_and_commit_music_once(session, monkeypatch):
    h, p, _ = session
    a = Studio(h)
    d = dict(
        project=p["id"],
        revision=p["revision"],
        sound=dict(audio="builtin", audio_offset=0.5, volume=0.34, beats=[]),
    )

    def fail(*args):
        raise FilmError("模拟音频不可用")

    monkeypatch.setattr("studio.service.audio.analyze", fail)
    with pytest.raises(FilmError, match="模拟"):
        a.operate("analyze_sound", d)
    assert a.db.load(p["id"]) == p
    monkeypatch.setattr(
        "studio.service.audio.analyze", lambda *args: dict(beats=[12, 24], wave=[0.2, 0.5], bpm=120)
    )
    q = a.operate("analyze_sound", d)
    assert q["analysis"]["beats"] == q["data"]["beats"] == [12, 24] and q["data"]["volume"] == 0.34
    assert a.db.load(p["id"]) == p
    v = a.operate("save", q)
    assert v["revision"] == 2 and a.db.load(p["id"])["audio_offset"] == 0.5
    v["locks"].append("audio")
    d["revision"] = a.db.save(v)["revision"]
    with pytest.raises(FilmError):
        a.operate("analyze_sound", d)
