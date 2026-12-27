"""Reusable shot attributes, active-edit handoffs and frame-based title cues."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from .common import numeric, write_bytes, write_json
from .project import CAMERA, LIGHT, OBJECT, require, validate, shot, enum, timeline, retime, patch_sheet
from .assets import Catalog

MATCH_GROUPS = {
    "camera": CAMERA,
    "light": LIGHT,
    "object": OBJECT,
    "titles": {"title", "subtitle", "title_from", "title_to", "title_pos"},
}
MATCH_LABELS = {"camera": "相机", "light": "灯光", "object": "主体动作", "titles": "落版"}
DELIVERIES = ("nfilm", "active", "json", "srt")


def match_changes(p, source, targets, groups):
    """Prepare one atomic proposal. Target lengths, labels, sources and notes never change."""
    validate(p)
    require(isinstance(source, str), "请选择来源镜头")
    src = shot(p, source)
    require(
        isinstance(targets, list)
        and targets
        and len(targets) < len(p["shots"])
        and all(isinstance(s, str) and s for s in targets),
        "请指定目标镜头",
    )
    require(len(set(targets)) == len(targets) and source not in targets, "目标重复或包含来源镜头")
    require(
        isinstance(groups, list) and groups and all(isinstance(k, str) and k in MATCH_GROUPS for k in groups),
        "请选择要复用的参数组",
    )
    require(len(set(groups)) == len(groups), "复用参数组重复")
    fields = sorted(set().union(*(MATCH_GROUPS[k] for k in groups)))
    changes = []
    for sid in targets:
        dst = shot(p, sid)
        sample = deepcopy(src)
        retime(sample, dst["frames"])
        values = {}
        for k in fields:
            if k == "curve_end":
                if sample.get(k, 1) != dst.get(k, 1):
                    values[k] = sample.get(k, 1)
            elif dst[k] != sample[k]:
                values[k] = sample[k]
        for group in groups:
            lock = "edit" if group == "titles" else group
            require(
                lock not in dst["locks"] or not MATCH_GROUPS[group].intersection(values),
                f"{sid} 的{MATCH_LABELS[group]}已锁定，请取消勾选或先解锁",
            )
        if values:
            require(len(p["takes"].get(sid, [])) < 200, f"{sid} 的候选版本已满，请先整理候选")
            changes.append(dict(id=sid, set=values))
    require(changes, "所选参数已经一致，没有需要更新的镜头")
    return changes


def match_shots(p, source, targets, groups, *, apply=True):
    changes = match_changes(p, source, targets, groups)
    q, diff = patch_sheet(p, changes, p["revision"], name=f"复用 {source} 前", save_take=apply)
    return q if apply else p, diff


def active_copy(p):
    """Keep data for the current edit and 3D fallback. Do not alter the library or source media."""
    validate(p)
    q = deepcopy(p)
    q.update(comments=[], takes={})
    scene = q["scene"]
    ids = {scene["env"], scene["texture"]}
    if scene["preset"] == "glb":
        ids.add(scene["model"])
    else:
        scene["model"] = ""
    for prop in scene["props"]:
        if prop["shape"] == "glb":
            ids.add(prop["model"])
        else:
            prop.pop("model", None)
    if q["audio"] and q["audio"] != "builtin":
        ids.add(q["audio"])
    for s in q["shots"]:
        ids.add(s["replacement"])
        s["note"] = ""
    q["assets"] = {k: v for k, v in q["assets"].items() if k in ids}
    return validate(q)


def srt_clock(frame, fps):
    # Round absolute boundaries. Adjacent cues share exactly the same boundary.
    millis = (frame * 1000 + fps // 2) // fps
    seconds, ms = divmod(millis, 1000)
    minutes, ss = divmod(seconds, 60)
    hours, mm = divmod(minutes, 60)
    return f"{hours:02}:{mm:02}:{ss:02},{ms:03}"


def title_cues(p):
    validate(p)
    cues = []
    for s, start, _ in timeline(p):
        lines = [" ".join(s[k].splitlines()).strip() for k in ("title", "subtitle")]
        body = "\n".join(v for v in lines if v)
        if body:
            a = start + s["title_from"]
            b = start + (s["title_to"] or s["frames"])
            cues.append(dict(shot=s["id"], first=a, end=b, text=body))
    return cues


def subtitles(p):
    cues = title_cues(p)
    require(cues, "没有可导出的落版文字，请在剪辑面板填写主标题或副标题")
    captions = []
    for i, c in enumerate(cues, 1):
        start = srt_clock(c["first"], p["fps"])
        end = srt_clock(c["end"], p["fps"])
        captions.append(f"{i}\n{start} --> {end}\n{c['text']}\n")
    return "\n".join(captions).replace("\n", "\r\n")


def export_file(home, p, folder, stem, mode="nfilm"):
    from .common import key

    enum(mode, DELIVERIES, "交付格式")
    validate(p)
    name = key(stem)
    if mode == "active":
        name += "-active"
        p = active_copy(p)
    suffix = mode if mode in ("json", "srt") else "nfilm"
    dest = Path(folder) / (name + "." + suffix)
    if mode == "json":
        write_json(dest, p)
    elif mode == "srt":
        write_bytes(dest, subtitles(p).encode("utf-8-sig"))
    else:
        Catalog(home).pack(p, dest)
    return dest


def section_for(p, ids, mode, start=0, end=0):
    """Validate a single-shot half-open render range shared by the UI, tools and nodes."""
    numeric(start, 0, 14399, "起始帧", True)
    numeric(end, 0, 14400, "结束帧", True)
    if not (start or end):
        return None
    require(mode == "movie" and ids and len(ids) == 1, "分段渲染请指定一个影片镜头")
    length = shot(p, ids[0])["frames"]
    end = end or length
    require(0 <= start < end <= length, "起止帧超出当前镜头，结束帧不包含在区间内")
    return [start, end]
