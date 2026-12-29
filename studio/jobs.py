"""Validate the local job log and retain complete outputs across repeated retries."""

from __future__ import annotations

from hashlib import sha256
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


def _output_files(doc, glb):
    if doc["mode"] == "movie":
        yield doc["video"]
        for name in ("timeline.json", "quality.json"):
            yield Path(doc["folder"]) / name
    elif doc["mode"] in ("boards", "frame"):
        yield doc["board"]
    for item in doc["shots"]:
        yield item["blend"]
        if glb:
            yield item["glb"]
        if doc["mode"] == "movie":
            yield item["clip"]
        for image in item["stills"]:
            yield image["path"]
        for layer in item["passes"]:
            for k in ("depth", "normal", "mask", "motion", "raw"):
                yield layer[k]


def _legacy_image(path):
    # Older job records have no stamp. Pillow verifies PNG chunks, but JPEG
    # verification alone accepts a truncated scan with no end marker.
    from PIL import Image

    try:
        with Image.open(path) as image:
            fmt = image.format
            image.verify()
        if fmt == "JPEG":
            with path.open("rb") as data:
                data.seek(-2, 2)
                require(data.read() == b"\xff\xd9", "分镜表不完整")
    except (SyntaxError, EOFError, Image.DecompressionBombError) as exc:
        raise ValueError("导出图片损坏") from exc


def output_stamp(doc, check, *, glb=False, root=None, legacy=False):
    """One small record per ratio. Do not reread gigabytes of movie frames."""
    folder = Path(doc["folder"])
    stamp = sha256()
    budget = 32 << 20
    for value in _output_files(doc, glb):
        check()
        rel = Path(value).relative_to(folder)
        # New results come directly from the producer. Recovered paths are
        # untrusted and must resolve inside their original export directory.
        path = inside(root, rel) if root is not None else Path(value)
        stat = path.stat()
        require(path.is_file() and stat.st_size > 0, "导出文件缺失")
        if legacy and path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            _legacy_image(path)
        stamp.update(rel.as_posix().encode("utf-8") + b"\0")
        stamp.update(f"{stat.st_size}:".encode())
        if stat.st_size <= min(budget, 4 << 20):
            with path.open("rb") as data:
                payload = data.read(stat.st_size + 1)
            require(len(payload) == stat.st_size, "导出文件正在改变")
            stamp.update(sha256(payload).digest())
            budget -= stat.st_size
        else:
            stamp.update(str(stat.st_mtime_ns).encode())
        stamp.update(b"\0")
    return stamp.hexdigest()


def reusable_result(home, project, opts, ident, check, expected=None):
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

        if mode == "movie":
            for filename in ("timeline.json", "quality.json"):
                read_json(inside(root, filename))
        for shot, item in zip(selection["shots"], doc["shots"]):
            start, end = opts.get("section") or (0, shot["frames"])
            if (
                item["id"] != shot["id"]
                or item["frames"] != [start, end]
                or item["length"] != shot["frames"]
            ):
                return None
            if opts.get("glb") and not item.get("glb"):
                return None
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
        stamp = output_stamp(doc, check, glb=opts.get("glb"), root=root, legacy=expected is None)
        if expected is not None and stamp != expected:
            return None
        return doc
    except Cancelled:
        raise
    except (ValueError, KeyError, OSError, TypeError, AttributeError, RecursionError):
        return None
