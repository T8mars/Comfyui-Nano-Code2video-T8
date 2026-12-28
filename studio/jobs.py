"""Validate the local job log and retain complete outputs across repeated retries."""

from __future__ import annotations

from pathlib import Path

from nano_film.common import Cancelled, inside, key, read_json
from nano_film.production import validate_request
from nano_film.project import require
from nano_film.render import preview_indices

RATIOS = ("original", "16:9", "9:16", "1:1", "4:5", "4:3")


def check_report(doc):
    """Reject a damaged details panel without hiding other batches or removing files."""
    params = doc["params"]
    require(
        isinstance(params, dict)
        and all(type(params[k]) is int and params[k] > 0 for k in ("w", "h", "fps") if k in params),
        "批次画幅信息损坏",
    )
    require(
        doc["state"] in ("done", "running", "interrupted", "cancelled", "failed")
        and isinstance(doc["shots"], list)
        and (doc["shots"] or doc["state"] != "done")
        and type(doc["revision"]) is int
        and doc["mode"] in ("movie", "boards", "frame", "scene"),
        "批次信息损坏",
    )
    qc = doc.get("qc", {})
    require(
        isinstance(qc, dict)
        and isinstance(qc.get("streams", {}), dict)
        and isinstance(qc.get("findings", []), list),
        "质量检查信息损坏",
    )
    missing = doc.get("missing", [])
    require(isinstance(missing, list) and all(isinstance(x, str) for x in missing), "缺件列表损坏")


def check_record(job, pid, jid):
    """Only send records whose fields are usable by the queue and retry controls."""
    require(job["id"] == key(jid) and job["project"] == key(pid), "任务与工程不匹配")
    require(
        job["state"] in ("running", "queued", "done", "cancelled", "interrupted", "failed")
        and type(job["revision"]) is int
        and job["revision"] > 0
        and isinstance(job["created"], str),
        "任务记录损坏",
    )
    opts = job["options"]
    require(
        isinstance(opts, dict)
        and opts["project"] == pid
        and opts["revision"] == job["revision"]
        and opts.get("mode", "movie") in ("movie", "frame", "boards", "scene")
        and opts.get("quality", "preview") in ("draft", "preview", "final", "master"),
        "任务选项损坏",
    )
    ids = opts.get("ids")
    require(ids is None or isinstance(ids, list) and all(key(x) for x in ids), "任务镜头列表损坏")
    span = opts.get("section")
    require(
        span is None
        or isinstance(span, list)
        and len(span) == 2
        and all(type(i) is int for i in span)
        and 0 <= span[0] < span[1]
        and opts.get("mode", "movie") == "movie",
        "任务帧区间损坏",
    )
    ratios = opts.get("ratios", ["original"])
    require(
        isinstance(ratios, list)
        and 1 <= len(ratios) <= len(RATIOS)
        and all(x in RATIOS for x in ratios)
        and len(set(ratios)) == len(ratios),
        "任务画幅列表损坏",
    )
    results = job.get("results", [])
    require(
        isinstance(results, list) and len(results) <= len(ratios) and all(key(x) for x in results),
        "任务成果列表损坏",
    )
    previous = job.get("previous", {})
    retained = job.get("retained", [])
    require(isinstance(retained, list) and all(x in ratios for x in retained), "沿用画幅损坏")
    require(
        isinstance(previous, dict) and all(k in ratios and key(v) for k, v in previous.items()),
        "续渲记录损坏",
    )
    for name in ("continued", "resumed_from"):
        if name in job:
            key(job[name])


def previous_results(parent):
    # A second interruption can occur before we even reach a saved later ratio.
    return {
        **parent.get("previous", {}),
        **dict(zip(parent["options"].get("ratios", ["original"]), parent.get("results", []))),
    }


def reusable_result(home, project, opts, ident, check):
    """Return the full manifest only for this exact revision, framing and output set."""
    if not ident:
        return None
    try:
        root = inside(home.directory("exports"), key(project["id"]), key(ident))
        doc = read_json(root / "render.local.json", limit=64 << 20)
        check_report(doc)
        mode = opts.get("mode", "movie")
        if not (
            doc["job"] == ident
            and doc["project"] == project["id"]
            and doc["state"] == "done"
            and doc["revision"] == project["revision"]
            and doc["mode"] == mode
            and doc["quality"] == opts.get("quality", "preview")
            and read_json(root / "source.json") == project
        ):
            return None
        selection, params = validate_request(home, project, **opts)
        if params != doc["params"] or len(selection["shots"]) != len(doc["shots"]):
            return None

        def present(value):
            check()
            path = inside(root, Path(value).relative_to(doc["folder"]))
            require(path.is_file() and path.stat().st_size > 0, "导出文件缺失")

        if mode == "movie":
            present(doc["video"])
            for filename in ("timeline.json", "quality.json"):
                read_json(root / filename)
        elif mode in ("boards", "frame"):
            present(doc["board"])
        for shot, item in zip(selection["shots"], doc["shots"]):
            start, end = opts.get("section") or (0, shot["frames"])
            if (
                item["id"] != shot["id"]
                or item["frames"] != [start, end]
                or item["length"] != shot["frames"]
            ):
                return None
            present(item["blend"])
            if opts.get("glb"):
                present(item["glb"])
            if mode == "movie":
                present(item["clip"])
            frames = (
                list(range(start, end))
                if mode == "movie"
                else preview_indices(shot)
                if mode == "boards"
                else [opts["frame"]]
                if mode == "frame"
                else []
            )
            controls = opts.get("controls")
            layers = (
                frames
                if controls == "all" or controls and mode in ("boards", "frame")
                else sorted({start, start + (end - start) // 2, end - 1})
                if controls
                else []
            )
            stills = (
                frames
                if mode in ("boards", "frame") or opts.get("keep_frames")
                else (layers if mode == "movie" else [])
            )
            if [entry["frame"] for entry in item["stills"]] != stills or [
                entry["index"] for entry in item["passes"]
            ] != layers:
                return None
            for image in item["stills"]:
                present(image["path"])
            for layer in item["passes"]:
                for k in ("depth", "normal", "mask", "motion", "raw"):
                    present(layer[k])
        return doc
    except Cancelled:
        raise
    except (ValueError, KeyError, OSError, TypeError, AttributeError, RecursionError):
        return None
