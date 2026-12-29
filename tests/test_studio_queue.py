"""Exercise queue admission and resume with an isolated CPU-only stand-in."""

from pathlib import Path
from threading import Event

import pytest

from nano_film.common import Cancelled, FilmError, Home, read_json, write_json
from nano_film.project import template
from nano_film.render import Renderer
from studio import service
from studio.dispatch import RenderQueue


@pytest.fixture
def studio(tmp_path):
    home = Home(tmp_path / "分镜 库", tmp_path / "工具")
    home.settings({"device": "CPU"})
    svc = service.Studio(home)
    project = svc.db.save(template())
    data = {"project": project["id"], "revision": 1, "mode": "boards", "quality": "draft", "ids": ["S01"]}
    return svc, data


@pytest.mark.parametrize("action", ["all", "cancel", "close", "fail"])
def test_queue_does_not_block_stop_or_leak_admissions(studio, monkeypatch, action):
    svc, data = studio
    waiting, ready = Event(), Event()
    seen, replies, terminal = [], [], []

    def slow_write(path, job):
        if job.get("state") == "queued" and not waiting.is_set():
            waiting.set()
            assert ready.wait(8)
            if action == "fail":
                raise OSError("disk full")
        write_json(path, job)

    def fake_render(home, project, **opts):
        assert home.config["device"] == "CPU"
        seen.append(opts["ids"][0])
        return {"job": "mock", "shots": []}

    def reply(rid, job=None, error=None):
        replies.append((rid, job and job["state"], error))

    def render(job):
        sid = job["options"]["ids"][0]
        assert any(r[0] == sid and r[1] == "queued" for r in replies)
        try:
            svc.produce(job, lambda _: None)
        except Cancelled:
            pass
        terminal.append((sid, job["state"]))

    monkeypatch.setattr(service, "write_json", slow_write)
    monkeypatch.setattr(service, "render_movie", fake_render)
    queue = RenderQueue(svc, reply, render)
    try:
        queue.submit("S01", data)
        assert waiting.wait(5)
        assert queue.pending
        with pytest.raises(FilmError):
            queue.submit("S01", data)
        queue.submit("S02", dict(data, ids=["S02"]))
        if action == "all":
            queue.stop_all()
        if action == "cancel":
            queue.cancel("S01")
        if action == "close":
            queue.close()
        else:
            queue.submit("S03", dict(data, ids=["S03"]))
    finally:
        ready.set()
    if action != "close":
        queue._accept.submit(lambda: None).result(6)
        queue._render.submit(lambda: None).result(6)
    queue.join()
    assert not queue.pending and not svc._leases and not svc._jobs
    assert seen == (["S02", "S03"] if action in ("cancel", "fail") else ["S03"] if action == "all" else [])
    assert [sid for sid, state in terminal if state == "done"] == seen
    assert [r[0] for r in replies] == (["S01", "S02"] if action == "close" else ["S01", "S02", "S03"])
    if action == "fail":
        assert isinstance(replies[0][2], OSError)
    else:
        assert terminal[0] == ("S01", "cancelled")
    assert all(x["state"] in ("done", "cancelled") for x in svc.job_list(data["project"]))
    with pytest.raises(Cancelled):
        queue.submit("later", data)


def test_acknowledgement_precedes_work_even_when_cancelled(studio):
    svc, data = studio
    called = []
    finished = Event()

    def reply(rid, job):
        assert job["state"] == "queued"
        queue.cancel(rid)
        called.append(rid)

    def render(job):
        assert called == ["submit"]
        with pytest.raises(Cancelled):
            svc.produce(job, lambda _: pytest.fail("a stopped job reached production"))
        assert job["state"] == "cancelled"
        finished.set()

    queue = RenderQueue(svc, reply, render)
    try:
        queue.submit("submit", data)
        assert finished.wait(5)
    finally:
        queue.join()


@pytest.mark.parametrize(
    "bad",
    [
        {"options": {"ids": "S01"}},
        {"options": {"ids": [7]}},
        {"results": {}},
        {"results": [{"id": "missing"}]},
        {"options": {"mode": "broken"}},
        {"created": {}},
        {"options": {"section": [2]}},
        {"options": {"ratios": "portrait"}},
        {"continued": ["bad"]},
    ],
)
def test_malformed_job_never_blocks_queue(studio, bad):
    svc, data = studio
    keep = svc.enqueue(data)
    svc.release(keep["id"])
    other = dict(keep, id="bad", state="failed")
    if "options" in bad:
        bad["options"] = dict(other["options"], **bad["options"])
    other.update(bad)
    write_json(svc.job_file("bad"), other)
    assert [j["id"] for j in svc.job_list(data["project"])] == [keep["id"]]
    assert svc.job_file("bad").exists()


def test_missing_job_during_scan(studio, monkeypatch):
    svc, data = studio
    keep = svc.enqueue(data)
    svc.release(keep["id"])
    moved = svc.job_file("moved")
    write_json(moved, dict(keep, id="moved"))
    original = Path.stat

    def stat(path, *args, **kwargs):
        if path == moved:
            raise FileNotFoundError("moved while scanning")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat)
    assert [j["id"] for j in svc.job_list(data["project"])] == [keep["id"]]


@pytest.fixture
def ratios(studio, monkeypatch):
    from PIL import Image

    svc, data = studio
    dimensions = []
    fail = [2]

    def standin(renderer, project, sid, params, indices, layers, **kwargs):
        assert params["device"] == "CPU"
        dimensions.append((params["w"], params["h"]))
        if len(dimensions) in fail:
            raise OSError("synthetic interruption")
        base = renderer.home.root / ("render" + str(len(dimensions)))
        base.mkdir()
        files = []
        for i in indices:
            path = base / f"{i:04}.png"
            Image.new("RGB", (32, 16), (13, i, 195)).save(path)
            files.append(str(path))
        blend = base / "test.blend"
        blend.write_bytes(b"mock")
        # Renderer's cache may contain an older GLB even without glb=True.
        cached = base / "subject.glb"
        cached.write_bytes(b"cached model")
        return {
            "id": sid,
            "indices": indices,
            "rgb": files,
            "blend": str(blend),
            "glb": str(cached),
            "passes": [],
            "rendered": len(indices),
            "reused": 0,
        }

    monkeypatch.setattr(Renderer, "render", standin)
    data.update(ratios=["original", "9:16", "1:1"])
    parent = svc.enqueue(data)
    with pytest.raises(OSError, match="synthetic"):
        svc.produce(parent, lambda _: None)
    assert len(parent["results"]) == 1
    return svc, parent, dimensions, fail


def test_retry_keeps_finished_ratios_across_multiple_interruptions(ratios):
    svc, parent, dimensions, fail = ratios
    fail.append(4)
    retry = svc.enqueue({"retry": parent["id"]})
    with pytest.raises(OSError, match="synthetic"):
        svc.produce(retry, lambda _: None)
    assert len(retry["results"]) == 2
    assert retry["results"][0] == parent["results"][0]
    assert dimensions[0] != dimensions[2]
    final = svc.enqueue({"retry": retry["id"]})
    report = svc.produce(final, lambda _: None)
    assert report["batch"] == {"count": 3, "retained": 2, "rendered": 3, "reused": 0}
    assert final["results"][:2] == retry["results"]
    assert len(set(final["results"])) == 3
    assert len(dimensions) == 5
    assert read_json(svc.job_file(final["id"]))["state"] == "done"
    assert len([r for r in svc.reports(final["project"]) if r["state"] == "done"]) == 3


def test_retry_omits_unrequested_cached_glb(ratios):
    svc, parent, _, _ = ratios
    for cached in svc.home.root.glob("render*/subject.glb"):
        cached.unlink()
    retry = svc.enqueue({"retry": parent["id"]})
    assert svc.produce(retry, lambda _: None)["batch"]["retained"] == 1


@pytest.mark.parametrize(
    "missing", [
        "board", "image", "source", "wrong_source", "params", "state", "zero", "blend",
        "short_image", "damaged_board", "wrong_bytes", "swapped", "edited_blend",
    ]
)
def test_retry_rebuilds_missing_or_wrong_exports(ratios, missing):
    svc, parent, dimensions, _ = ratios
    root = svc.home.directory("exports") / parent["project"] / parent["results"][0]
    report = read_json(root / "render.local.json")
    shot = report["shots"][0]
    if missing == "source":
        (root / "source.json").unlink()
    elif missing == "wrong_source":
        source = read_json(root / "source.json")
        source["name"] = "different"
        write_json(root / "source.json", source)
    elif missing == "params":
        report["params"]["w"] += 2
        write_json(root / "render.local.json", report)
    elif missing == "state":
        report["state"] = "interrupted"
        write_json(root / "render.local.json", report)
    elif missing == "board":
        Path(report["board"]).unlink()
    elif missing == "zero":
        Path(shot["stills"][0]["path"]).write_bytes(b"")
    elif missing == "short_image":
        file = Path(shot["stills"][0]["path"])
        file.write_bytes(file.read_bytes()[:35])
    elif missing == "damaged_board":
        file = Path(report["board"])
        file.write_bytes(file.read_bytes()[:-20])
    elif missing == "wrong_bytes":
        file = Path(shot["stills"][0]["path"])
        rgb = bytearray(file.read_bytes())
        rgb[len(rgb) // 2] ^= 1
        file.write_bytes(rgb)
    elif missing == "swapped":
        Path(shot["stills"][0]["path"]).write_bytes(Path(shot["stills"][1]["path"]).read_bytes())
    elif missing == "edited_blend":
        Path(shot["blend"]).write_bytes(b"manual edit")
    elif missing == "blend":
        Path(shot["blend"]).unlink()
    else:
        Path(shot["stills"][0]["path"]).unlink()
    retry = svc.enqueue({"retry": parent["id"]})
    svc.produce(retry, lambda _: None)
    assert dimensions[0] == dimensions[2]
    assert len(dimensions) == 5 and parent["results"][0] not in retry["results"]
    if missing == "edited_blend":
        assert Path(shot["blend"]).read_bytes() == b"manual edit"


@pytest.mark.parametrize("damage", ["none", "image", "board"])
def test_old_retry_without_file_stamps(ratios, damage):
    svc, parent, dimensions, _ = ratios
    parent.pop("stamps", None)
    write_json(svc.job_file(parent["id"]), parent)
    root = svc.home.directory("exports") / parent["project"] / parent["results"][0]
    report = read_json(root / "render.local.json")
    if damage != "none":
        file = Path(report["board"] if damage == "board" else report["shots"][0]["stills"][0]["path"])
        file.write_bytes(file.read_bytes()[:-20])
    retry = svc.enqueue({"retry": parent["id"]})
    result = svc.produce(retry, lambda _: None)
    assert result["batch"]["retained"] == (1 if damage == "none" else 0)
    assert len(dimensions) == (4 if damage == "none" else 5)


def test_retry_parent_write_failure_does_not_offer_two_retries(studio, monkeypatch):
    svc, data = studio
    parent = svc.enqueue(data)
    svc.stop()
    with pytest.raises(Cancelled):
        svc.produce(parent, lambda _: None)

    def fail_on_link(path, job):
        if job["id"] == parent["id"] and "continued" in job:
            raise OSError("disk full")
        write_json(path, job)

    monkeypatch.setattr(service, "write_json", fail_on_link)
    with pytest.raises(OSError, match="disk full"):
        svc.enqueue({"retry": parent["id"]})
    assert not svc._jobs and not svc._leases
    assert [j["id"] for j in svc.job_list(data["project"])] == [parent["id"]]
    assert "continued" not in read_json(svc.job_file(parent["id"]))


def test_resume_after_cancel_during_reuse_validation(ratios):
    svc, parent, dimensions, _ = ratios
    retry = svc.enqueue({"retry": parent["id"]})
    with pytest.raises(Cancelled):
        svc.produce(retry, lambda _: svc.stop(retry["id"]))
    assert not retry["results"] and len(dimensions) == 2
    next_job = svc.enqueue({"retry": retry["id"]})
    report = svc.produce(next_job, lambda _: None)
    assert next_job["results"][0] == parent["results"][0]
    assert report["batch"]["retained"] == 1


def test_direct_result_link_is_project_scoped(ratios):
    svc, parent, _, _ = ratios
    ident = parent["results"][0]
    data = {"job": ident, "project": parent["project"]}
    assert svc.operate("report", data)["job"] == ident
    for invalid in ({"project": "other"}, {"job": "missing"}, {"job": "../outside"}):
        with pytest.raises(FilmError):
            svc.operate("report", dict(data, **invalid))


def test_reopen_interrupted_job_and_damaged_project(studio):
    svc, data = studio
    job = svc.enqueue(data)
    svc.release(job["id"])
    head = svc.db.path(data["project"]) / "project.json"
    head.write_text("{", "utf8")
    reopening = service.Studio(svc.home)
    boot = reopening.boot()
    assert boot["project"]["id"] != data["project"]
    (rescue,) = boot["recoverable"]
    recovered = reopening.operate("recover", {"project": rescue["id"], "revision": rescue["revision"]})
    assert recovered["project"]["shots"] == svc.db.load(data["project"], 1)["shots"]
    assert head.read_text("utf8") == "{"
    (interrupted,) = reopening.job_list(data["project"])
    assert interrupted["state"] == "interrupted"
    new = reopening.enqueue({"retry": interrupted["id"]})
    reopening.stop()
    with pytest.raises(Cancelled):
        reopening.produce(new, lambda _: None)
    assert not reopening._jobs and not reopening._leases
