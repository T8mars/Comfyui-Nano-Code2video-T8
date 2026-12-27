"""The single production path used by the desktop, CLI, MCP and native nodes."""

from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import os
import math
import time
import shutil

from .common import write_json, read_json, uid, key, FilmError, digest
from .project import total, timeline, validate, require, shot, enum, changed, retime
from .render import Renderer, preview_indices, options, no_check, no_progress
from . import media
from .assets import Catalog


def select(p, ids):
    if not ids:
        return p
    require(len(set(ids)) == len(ids), "重复镜头")
    q = deepcopy(p)
    q["shots"] = [deepcopy(shot(p, sid)) for sid in ids]
    q["comments"] = [c for c in q["comments"] if c["shot"] in ids]
    q["takes"] = {k: v for k, v in q["takes"].items() if k in ids}
    return q


def resize(p, ratio):
    q = deepcopy(p)
    if ratio == "original":
        return q
    sizes = {
        "16:9": (1920, 1080),
        "9:16": (1080, 1920),
        "1:1": (1080, 1080),
        "4:5": (1080, 1350),
        "4:3": (1440, 1080),
    }
    enum(ratio, sizes, "比例")
    w, h = sizes[ratio]
    scale = max(64 / min(w, h), max(p["width"], p["height"]) / max(w, h))
    scale = min(scale, math.sqrt(33554432 / (w * h)))
    q["width"], q["height"] = round(w * scale / 2) * 2, round(h * scale / 2) * 2
    if q["width"] * q["height"] > 33554432:
        q["width"], q["height"] = math.floor(w * scale / 2) * 2, math.floor(h * scale / 2) * 2
    # Horizontal camera fit is fixed. Constrain title and subject offsets for portrait.
    if w < h:
        for s in q["shots"]:
            if s["title_pos"] in ("left", "right"):
                s["title_pos"] = "bottom"
                s["shift"] = 0
                s["shift_y"] = -0.11
    return validate(q)


def validate_request(
    home,
    p,
    mode="movie",
    quality="preview",
    ids=None,
    engine=None,
    device=None,
    samples=None,
    controls=False,
    frame=None,
    glb=False,
    section=None,
    keep_frames=False,
):
    """Reject bad ranges before queuing or creating any output directory."""
    validate(p)
    enum(mode, ("movie", "boards", "frame", "scene"), "任务")
    require(
        ids is None or isinstance(ids, (list, tuple)) and all(type(i) is str for i in ids), "镜头列表无效"
    )
    require(type(controls) is bool or controls == "all", "分层设置无效")
    require(type(glb) is bool and type(keep_frames) is bool, "导出开关格式无效")
    require(samples is None or type(samples) is int, "采样数必须是整数")
    q = select(p, ids)
    if mode == "frame":
        require(
            type(frame) is int and all(0 <= frame < s["frames"] for s in q["shots"]), "帧号不属于当前镜头"
        )
    if section is not None:
        require(
            isinstance(section, (list, tuple))
            and mode == "movie"
            and len(q["shots"]) == 1
            and len(section) == 2,
            "分段渲染需要单镜",
        )
        require(
            all(type(i) is int for i in section) and 0 <= section[0] < section[1] <= q["shots"][0]["frames"],
            "镜头帧区间无效",
        )
    return q, options(home, q, quality, engine, device, samples)


def render_movie(
    home,
    p,
    mode="movie",
    quality="preview",
    ids=None,
    engine=None,
    device=None,
    samples=None,
    controls=False,
    progress=no_progress,
    check=no_check,
    job_id=None,
    frame=None,
    glb=False,
    section=None,
    web=False,
    keep_frames=False,
):
    """mode = movie, boards, frame, or scene. Ranges use [start, end)."""
    q, params = validate_request(
        home, p, mode, quality, ids, engine, device, samples, controls, frame, glb, section, keep_frames
    )
    starts = {s["id"]: a for s, a, _ in timeline(p)}
    offsets = [starts[s["id"]] for s in q["shots"]]
    job_id = key(job_id or time.strftime("%Y%m%d-%H%M%S-") + uid()[:6])
    out = home.directory("exports") / key(p["id"]) / job_id
    out.mkdir(parents=True, exist_ok=False)
    if section:
        offsets[0] += section[0]
    manifest = dict(
        job=job_id,
        project=p["id"],
        revision=p["revision"],
        name=p["name"],
        mode=mode,
        quality=quality,
        params=params,
        shots=[],
        state="running",
        folder=str(out),
    )
    write_json(out / "source.json", p)
    catalog = Catalog(home)
    renderer = Renderer(home, progress, check)
    posters, labels, clips = [], [], []
    started = time.monotonic()

    def save():
        write_json(out / "render.local.json", manifest)

    save()
    try:
        for idx, s in enumerate(q["shots"]):
            check()
            sid = s["id"]
            progress(dict(stage="shot", shot=sid, number=idx + 1, count=len(q["shots"])))
            a, b = section or (0, s["frames"])
            indices = (
                list(range(a, b)) if mode == "movie" else ([] if mode == "scene" else preview_indices(s))
            )
            if mode == "frame":
                indices = [frame]
            layer_indices = (
                indices
                if controls == "all" or mode in ("boards", "frame") and controls
                else (sorted({a, a + (b - a) // 2, b - 1}) if controls else [])
            )
            replacement = (
                catalog.resolve(q, s["replacement"]) if s["replacement"] and mode == "movie" else None
            )
            info = renderer.render(q, sid, params, [] if replacement else indices, layer_indices, glb=glb)
            item = {k: v for k, v in info.items() if k not in ("rgb", "indices")}
            item["frames"] = [a, b]
            item["length"] = s["frames"]
            # The editable deliverable is detached from the render cache.
            blend = out / (sid + ".blend")
            shutil.copyfile(info["blend"], blend)
            item["blend"] = str(blend)
            if glb and info["glb"]:
                dst = out / (sid + ".glb")
                shutil.copyfile(info["glb"], dst)
                item["glb"] = str(dst)
            item["stills"] = []
            if mode in ("boards", "frame") or keep_frames or controls:
                for i, path in zip(info["indices"], info["rgb"]):
                    check()
                    if mode == "movie" and not keep_frames and i not in layer_indices:
                        continue
                    rel = out / sid / "rgb" / Path(path).name
                    rel.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, rel)
                    item["stills"].append(dict(frame=i, path=str(rel)))
                    if mode in ("boards", "frame"):
                        posters.append(str(rel))
                        labels.append(f"{sid}   {s['label'][:16]}   /   {i:04d}")
            if item["passes"]:
                for one in item["passes"]:
                    for k in ("depth", "normal", "mask", "motion", "raw"):
                        dest = out / sid / "passes" / Path(one[k]).name
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(one[k], dest)
                        one[k] = str(dest)
            if mode == "movie":
                progress(dict(stage="encode", shot=sid))
                clip = media.make_clip(
                    home,
                    q,
                    s,
                    params,
                    info if not replacement else None,
                    replacement,
                    check=check,
                    first=a,
                    last=b,
                )
                dest = out / (sid + ".mp4") if sid.casefold() != "film" else out / sid / "clip.mp4"
                dest.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(clip, dest)
                clips.append(dest)
                item["clip"] = str(dest)
                item["source"] = "replacement" if replacement else "local"
                if replacement:
                    item["source_range"] = {
                        k: s.get(k, 0) for k in ("source_in", "source_out", "fit", "replacement")
                    }
                if replacement and (keep_frames or layer_indices):
                    item["stills"] = media.extract_frames(
                        home, dest, out / sid / "rgb", a, indices if keep_frames else layer_indices, check
                    )
                if web:
                    item["proxy"] = media.proxy(home, dest, check)
            manifest["shots"].append(item)
            save()
        if posters:
            manifest["board"] = media.board(
                posters, labels, out / "board.jpg", cols=2 if len(posters) in (2, 4) else 3
            )
        if mode == "movie":
            progress(dict(stage="compose"))
            if section:
                q = deepcopy(q)
                q["shots"][0]["frames"] = section[1] - section[0]
            manifest["video"] = media.join(home, q, clips, out / "film.mp4", check, offsets)
            progress(dict(stage="review"))
            manifest["qc"] = media.review(home, manifest["video"], q, check)
            if web:
                manifest["proxy"] = media.proxy(home, manifest["video"], check)
            write_json(out / "quality.json", manifest["qc"])
            write_json(
                out / "timeline.json",
                [
                    dict(
                        shot=s["id"],
                        start=a,
                        end_exclusive=b,
                        source_start=offsets[i],
                        fps=q["fps"],
                        clip=clips[i].relative_to(out).as_posix(),
                        **(
                            {"source_range": manifest["shots"][i]["source_range"]}
                            if "source_range" in manifest["shots"][i]
                            else {}
                        ),
                    )
                    for i, (s, a, b) in enumerate(timeline(q))
                ],
            )
        manifest["state"] = "done"
        manifest["seconds"] = round(time.monotonic() - started, 3)
        manifest["rendered"] = sum(x["rendered"] for x in manifest["shots"])
        manifest["reused"] = sum(x["reused"] for x in manifest["shots"])
        manifest["missing"] = catalog.missing(p)
        save()
        progress(dict(stage="complete", job=job_id, rendered=manifest["rendered"], reused=manifest["reused"]))
        return manifest
    except BaseException:
        manifest["state"] = "interrupted"
        save()
        raise


def batch(home, p, ratios, **kwargs):
    require(1 <= len(ratios) <= 6, "请选择 1 到 6 个画幅")
    return [render_movie(home, resize(p, r), **kwargs) for r in ratios]
