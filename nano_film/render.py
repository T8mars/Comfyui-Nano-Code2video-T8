"""Local render queue, per-shot disk cache and interruption-safe progress."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import time
from functools import lru_cache
from .common import (
    PACKAGE,
    FilmError,
    Cancelled,
    run,
    file_sha,
    lock,
    uid,
    read_json,
    write_json,
    digest,
    numeric,
)
from .project import CAMERA, LIGHT, OBJECT, validate, require, shot, enum
from .assets import Catalog

SCRIPT = PACKAGE / "blender_scene.py"


def preview_indices(s):
    n = s["frames"]
    return sorted({0, n // 2, n - 1})


def dimensions(p, quality):
    w, h = p["width"], p["height"]
    cap = {"draft": 640, "preview": 960, "final": 8192, "master": 8192}[quality]
    k = min(1.0, cap / max(w, h))
    return max(2, round(w * k / 2) * 2), max(2, round(h * k / 2) * 2)


def options(home, p, quality="preview", engine=None, device=None, samples=None):
    enum(quality, ("draft", "preview", "final", "master"), "质量")
    w, h = dimensions(p, quality)
    engine = engine or home.config.get("engine", "cycles")
    device = device or home.config.get("device", "AUTO")
    enum(engine, ("cycles", "eevee"), "渲染器")
    enum(device, ("CPU", "AUTO", "OPTIX", "CUDA", "HIP", "METAL"), "设备")
    samples = samples or dict(draft=3, preview=8, final=32, master=96)[quality]
    numeric(samples, 1, 1024, "采样数", True)
    return dict(w=w, h=h, engine=engine, device=device, samples=samples, fps=p["fps"])


def geometry_inputs(p, s):
    cfg = p["scene"]
    ids = {cfg["model"], cfg["texture"], cfg["env"]} | {a.get("model", "") for a in cfg["props"]}
    return {k: p["assets"][k]["sha"] for k in sorted(ids) if k}


def render_key(p, s, params, version):
    fields = {k: v for k, v in s.items() if k in CAMERA | LIGHT | OBJECT | {"frames", "id"}}
    return digest([version, params, p["scene"], geometry_inputs(p, s), fields])[:28]


@lru_cache(maxsize=16)
def _binary_sha(path, size, mtime_ns, inode):
    # Stat keys cache the digest within this process. Only the actual binary
    # digest enters the portable frame cache key, never a directory or a date.
    return file_sha(path)


def renderer_version(blender):
    binary = Path(blender).resolve()
    info = binary.stat()
    return [file_sha(SCRIPT), _binary_sha(binary, info.st_size, info.st_mtime_ns, info.st_ino)]


def png_ok(path, w, h):
    if not path.is_file():
        return False
    from PIL import Image

    try:
        with Image.open(path) as im:
            if im.size != (w, h) or im.format != "PNG":
                return False
            im.verify()
        return True
    except (OSError, ValueError, SyntaxError, EOFError):
        return False


def limits(s):
    import math

    if s["move"] == "path":
        distances = [math.dist(x, y) for x in s["rail"] for y in s["aim"]]
    else:
        distances = [s["distance"], s["end_distance"]] + [v["distance"] for v in s["keys"] if "distance" in v]
    return max(0.001, min(distances) - 2.5), max(distances) + 2.5


def no_check():
    return None


def no_progress(event):
    pass


class Renderer:
    def __init__(self, home, progress=no_progress, check=no_check):
        self.home = home
        self.progress = progress
        self.check = check
        self.catalog = Catalog(home)
        self.cache = home.directory("cache") / "shots"

    def render(self, p, sid, params, frames=None, controls=(), glb=False):
        validate(p)
        s = shot(p, sid)
        frames = sorted(set(range(s["frames"]) if frames is None else frames))
        controls = sorted(set(controls))
        for i in frames + controls:
            numeric(i, 0, s["frames"] - 1, "帧号", True)
        blender = self.home.tool("blender")
        version = renderer_version(blender)
        token = render_key(p, s, params, version)
        base = self.cache / token
        base.mkdir(parents=True, exist_ok=True)
        with lock(base / ".lock", timeout=7200, check=self.check):
            return self._render(p, s, params, frames, controls, glb, blender, base)

    def _render(self, p, s, params, frames, controls, glb, blender, base):
        sid = s["id"]
        self.check()
        start = time.monotonic()
        w, h = params["w"], params["h"]

        def rgb(i):
            return base / "frames" / f"{i:06d}.png"

        def raw(i):
            return base / "passes" / f"{i:06d}.exr"

        try:
            meta = read_json(base / "meta.json", {})
            require(
                isinstance(meta, dict) and isinstance(meta.get("pass_stats", {}), dict), "缓存清单格式有误"
            )
        except (ValueError, TypeError, RecursionError):
            meta = {}
        needed = []
        for i in frames:
            self.check()
            if not png_ok(rgb(i), w, h):
                needed.append(i)
        missing = []
        for i in controls:
            self.check()
            stats = meta.get("pass_stats", {}).get(str(i))
            if (
                not raw(i).is_file()
                or raw(i).stat().st_size < w * h * 48
                or not isinstance(stats, dict)
                or stats.get("sha") != file_sha(raw(i))
                or any(
                    not png_ok(raw(i).with_suffix(f".{k}.png"), w, h)
                    for k in ("depth", "mask", "normal", "motion")
                )
            ):
                missing.append(i)
        scene = base / "scene.blend"
        model = base / "subject.glb"
        saved = scene.is_file() and scene.stat().st_size > 256 and meta.get("scene_sha") == file_sha(scene)
        # Keep unrecognised hand-edits. A new generated scene is always a separate file.
        if scene.exists() and not saved:
            os.replace(scene, base / f"preserved-{uid()}.blend")
        make_glb = glb and (not model.is_file() or meta.get("glb_sha") != file_sha(model))
        if make_glb and model.exists():
            os.replace(model, base / f"preserved-{uid()}.glb")
        count = len(frames) + len(controls)
        done = count - len(needed) - len(missing)
        cached = done

        def report(event, **extra):
            self.progress(dict(stage=event, shot=sid, done=done, total=count, cached=cached, **extra))

        report("prepare")
        if needed or missing or not saved or make_glb:
            require(
                shutil.disk_usage(base).free > (len(needed) * 3 + len(missing) * 62) * w * h + (48 << 20),
                "缓存磁盘剩余空间不足，请更换目录或降低质量",
            )
            files = {aid: str(self.catalog.resolve(p, aid)) for aid in geometry_inputs(p, s)}
            (base / "passes").mkdir(exist_ok=True)
            request = {
                **params,
                "files": files,
                "scene": p["scene"],
                "shot": s,
                "dest": str(base),
                "frames": needed,
                "controls": missing,
                "save_blend": not saved,
                "glb": make_glb,
            }
            job = base / ("call-" + uid() + ".json")
            write_json(job, request)
            pending = set(missing)
            converted = 0

            def checkpoint(i):
                nonlocal converted
                from .passes import convert_exr

                if i not in pending:
                    return
                self.check()
                try:
                    val = convert_exr(raw(i), w, h, *limits(s))
                    val["sha"] = file_sha(raw(i))
                    meta.setdefault("pass_stats", {})[str(i)] = val
                except Exception:
                    raw(i).unlink(missing_ok=True)
                    raise
                pending.remove(i)
                converted += 1
                if converted <= 8 or converted % 16 == 0:
                    write_json(base / "meta.json", meta)

            def on_line(line):
                nonlocal done
                if not line.startswith("NF|"):
                    return
                ev = json.loads(line[3:])
                event = ev.pop("event")
                if event in ("frame", "control"):
                    done += 1
                    if event == "frame":
                        ev["image"] = str(rgb(ev["frame"]))
                    else:
                        checkpoint(ev["frame"])
                elif event in ("engine", "warnings"):
                    meta[event] = ev
                elif event == "saved":
                    meta["scene_sha"] = file_sha(scene)
                    write_json(base / "meta.json", meta)
                report(event, **ev)

            try:
                report("waiting")
                with lock(self.cache / ".render.lock", timeout=12 * 3600, check=self.check):
                    report("building")
                    run(
                        [
                            blender,
                            "-b",
                            "--factory-startup",
                            "--disable-autoexec",
                            "--python-exit-code",
                            "9",
                            "--python",
                            SCRIPT,
                            "--",
                            job,
                        ],
                        check=self.check,
                        cwd=base,
                        on_line=on_line,
                        timeout=24 * 3600,
                    )
            finally:
                job.unlink(missing_ok=True)
                if converted:
                    write_json(base / "meta.json", meta)
            for i in sorted(pending):
                checkpoint(i)
            require(
                scene.exists() and all(png_ok(rgb(i), w, h) for i in needed), "渲染结果不完整，可续渲缺失帧"
            )
            if make_glb:
                require(model.is_file(), "未收到 GLB 文件")
                meta["glb_sha"] = file_sha(model)
            meta.update(id=sid, params=params, cache_key=base.name, depth_range=limits(s))
            write_json(base / "meta.json", meta)
        result = dict(
            id=sid,
            cache_key=base.name,
            directory=str(base),
            blend=str(scene),
            rgb=[str(rgb(i)) for i in frames],
            indices=frames,
            passes=[
                {k: str(raw(i).with_suffix("." + k + ".png")) for k in ("depth", "mask", "normal", "motion")}
                | dict(index=i, raw=str(raw(i)))
                for i in controls
            ],
            glb=str(model) if model.is_file() else "",
            rendered=len(needed),
            reused=len(frames) - len(needed),
            controls_rendered=len(missing),
            controls_reused=len(controls) - len(missing),
            elapsed=round(time.monotonic() - start, 3),
            meta=meta,
        )
        report("ready", rendered=result["rendered"], elapsed=result["elapsed"])
        return result
