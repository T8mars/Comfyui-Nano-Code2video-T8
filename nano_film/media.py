"""Frame-accurate editorial tools. No shell filters or paths from project text."""

from __future__ import annotations

from fractions import Fraction
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image, ImageDraw, ImageFont, ImageOps
from .common import (
    run,
    lock,
    uid,
    digest,
    write_json,
    read_json,
    file_sha,
    NO_WINDOW,
    FilmError,
    subprocess_env,
)
from .project import total, timeline, require, source_range
from .audio import source


def font(size, bold=False, custom=""):
    for path in (
        custom,
        "msyhbd.ttc" if bold else "msyh.ttc",
        "DejaVuSans.ttf",
        "/System/Library/Fonts/PingFang.ttc",
        "arial.ttf",
    ):
        if path:
            try:
                return ImageFont.truetype(path, max(7, int(size)))
            except OSError:
                continue
    return ImageFont.load_default()


def text_fit(draw, txt, px, max_w, bold, custom=""):
    f = font(px, bold, custom)
    width = draw.textlength(txt, font=f)
    if width > max_w:
        f = font(px * max_w / width, bold, custom)
    return f


def title_card(s, w, h, theme, custom=""):
    im = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(im)
    pos = s["title_pos"]
    x, y = {"left": (0.22, 0.48), "right": (0.775, 0.48), "center": (0.5, 0.48), "bottom": (0.5, 0.84)}[pos]
    max_width = w * (0.375 if pos in ("left", "right") else 0.84)
    x, y = round(x * w), round(y * h)
    scale = min(w / 1.4, h)
    color = "#fff6f0" if theme in ("ink", "iris") else "#482e3c"
    for value, offset, ratio, bold in [(s["title"], 0, 0.115, True), (s["subtitle"], 0.096, 0.028, False)]:
        if not value:
            continue
        txt = value.replace("\r", " ").replace("\n", " ")
        f = text_fit(d, txt, scale * ratio, max_width, bold, custom)
        d.text((x, y + int(scale * offset)), txt, font=f, anchor="mm", fill=color)
    return im


def board(images, labels, dest, cols=3, cell=416):
    require(images and len(images) == len(labels), "分镜数量有误")
    with Image.open(images[0]) as im:
        ratio = im.height / im.width
    cols = min(cols, len(images))
    if ratio > 1:
        cell = min(cell, 265)
    thumb_h = min(round(cell * ratio), 470)
    gap = 12
    rows = math.ceil(len(images) / cols)
    require(rows * (thumb_h + gap + 34) * cols * (cell + gap) < 100000000, "分镜板太大，请分段导出")
    canvas = Image.new("RGB", (cols * (cell + gap) + gap, rows * (thumb_h + 34 + gap) + gap), "#fff9fb")
    draw = ImageDraw.Draw(canvas)
    for i, (path, label) in enumerate(zip(images, labels)):
        x, y = gap + (i % cols) * (cell + gap), gap + (i // cols) * (thumb_h + 34 + gap)
        with Image.open(path) as im:
            tile = ImageOps.pad(
                im.convert("RGB"), (cell, thumb_h), method=Image.Resampling.LANCZOS, color="#241f27"
            )
            canvas.paste(tile, (x, y))
        draw.text(
            (x + 3, y + thumb_h + 7), label, font=text_fit(draw, label, 15, cell - 8, True), fill="#5e4254"
        )
    canvas.save(dest, quality=94)
    return str(dest)


def probe(home, path, check=None):
    # Asking for 'side_data' directly includes *every* packet and frame in some
    # ffprobe builds. The stream list works across both old and new section names.
    raw = run(
        [
            home.tool("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "stream=index,codec_type,codec_name,width,height,duration,nb_frames,avg_frame_rate,r_frame_rate,sample_rate,channels:stream_disposition=attached_pic:stream_side_data_list:stream_tags=rotate:format=duration",
            "-of",
            "json=compact=1",
            path,
        ],
        check=check,
        timeout=90,
    )
    try:
        info = json.loads(raw)
    except ValueError:
        raise FilmError("无法解析媒体信息，请检查源文件和 ffprobe 路径") from None
    streams = info.get("streams", [])
    video = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        {},
    )
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})

    def number(v, default=0):
        try:
            value = float(v)
            if math.isfinite(value):
                return value
        except (ValueError, TypeError, OverflowError):
            pass
        return default

    fps = 0.0
    for name in ("avg_frame_rate", "r_frame_rate"):
        try:
            parsed = float(Fraction(video.get(name, "0/1")))
            if 0 < parsed < 100000:
                fps = parsed
                break
        except (ValueError, ZeroDivisionError, TypeError, OverflowError):
            pass
    rotation = number(
        next(
            (r["rotation"] for r in video.get("side_data_list", []) if "rotation" in r),
            video.get("tags", {}).get("rotate"),
        )
    )
    w, h = video.get("width", 0), video.get("height", 0)
    if abs(rotation) % 180 == 90:
        w, h = h, w
    return dict(
        width=w,
        height=h,
        fps=fps,
        frames=int(number(video.get("nb_frames"))),
        duration=number(video.get("duration"), number(info.get("format", {}).get("duration"))),
        format=video.get("codec_name", ""),
        audio=audio.get("codec_name", ""),
        audio_duration=number(audio.get("duration")),
        sample_rate=int(number(audio.get("sample_rate"))),
    )


def passthrough(args, **kwargs):
    """FFmpeg 2021 uses -vsync 0. Recent binaries have removed that spelling."""
    try:
        return run(args, **kwargs)
    except FilmError as exc:
        if "Unrecognized option 'fps_mode'" not in str(exc):
            raise
    i = args.index("-fps_mode")
    return run([*args[:i], "-vsync", "0", *args[i + 2 :]], **kwargs)


def ff(home, args, out, check=None, cwd=None, timeout=3600):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.absolute().with_name(".stage-" + uid() + out.suffix)
    try:
        run(
            [
                home.tool("ffmpeg"),
                "-nostdin",
                "-y",
                "-hide_banner",
                "-v",
                "error",
                "-xerror",
                "-filter_threads",
                "4",
                "-filter_complex_threads",
                "4",
                *args,
                tmp,
            ],
            check=check,
            cwd=cwd,
            timeout=timeout,
        )
        require(tmp.is_file() and tmp.stat().st_size > 0, "媒体导出失败")
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
    return str(out)


def encode(w, h, fps, crf="15"):
    # Independent cuts of one, two and three frames cannot all use the same
    # B-frame reorder delay. Eliminate negative DTS at these joins.
    return [
        "-an",
        "-c:v",
        "libx264",
        "-threads",
        "8",
        "-preset",
        "veryfast",
        "-crf",
        crf,
        "-bf",
        "0",
        "-pix_fmt",
        "yuv420p",
        "-r",
        fps,
        "-video_track_timescale",
        fps * 1000,
        "-movie_timescale",
        fps * 1000,
        "-color_primaries",
        "bt709",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-movflags",
        "+faststart",
    ]


def cache_valid(path):
    # nb_frames survives many truncated MP4s because the moov atom comes first.
    try:
        stamp = read_json(path.with_suffix(".ok.json"), {}, limit=4096)
        return (
            isinstance(stamp, dict)
            and path.is_file()
            and stamp.get("bytes") == path.stat().st_size
            and stamp.get("sha") == file_sha(path)
        )
    except (ValueError, OSError):
        return False


def mark_cache(path):
    write_json(path.with_suffix(".ok.json"), dict(bytes=path.stat().st_size, sha=file_sha(path)))


def selected_time(s, video):
    """Return the source interval [in, out) on the decoded video clock."""
    a, b = source_range(s)
    duration = video["duration"]
    require(video["width"] > 0 and duration > 0 and math.isfinite(duration), "替换片段不是可读取的视频")
    require(a < duration, "视频入点已超过素材时长")
    require(b <= duration + 0.00051, "视频出点已超过素材时长")
    return a, min(b, duration) if b else duration


def replacement_filter(home, s, path, w, h, fps, last, check, folder):
    video = probe(home, path, check)
    a, b = selected_time(s, video)
    length = b - a
    speed = (s["frames"] / fps) / length if s["fit"] == "stretch" else 1.0
    if s["fit"] == "trim":
        require(length + 0.00051 >= last / fps, "片段过短，请选择定格补齐、循环或变速")
    # Trim before speed conversion. Relative timestamps support media with nonzero start PTS.
    trim = f"trim=start={a:.9f}:end={b:.9f}," if a or s.get("source_out") else ""
    resize = (
        f"scale=w='max(2,round(min({w},dar*{h})/2)*2)':h='max(2,round(min({h},{w}/dar)/2)*2)',"
        f"setsar=1,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
    )
    chain = (
        f"setpts=PTS-STARTPTS,{trim}settb=AVTB,setpts={speed:.12f}*(PTS-STARTPTS),"
        f"fps={fps}:eof_action=pass,{resize}"
    )
    if s["fit"] == "loop" and length < last / fps:
        # Loop the selected *video* only. Looping the original file also loops its
        # audio duration and can insert a gap or expose frames outside the cut.
        cycle = Path(folder) / "cycle.mp4"
        ff(
            home,
            [
                "-i",
                path,
                "-map",
                "0:V:0",
                "-vf",
                chain,
                "-frames:v",
                max(1, round(length * fps)),
                *encode(w, h, fps, "0"),
            ],
            cycle,
            check,
        )
        require(probe(home, cycle, check)["frames"] > 0, "所选素材区间没有可用画面，请调整入点和出点")
        return ["-stream_loop", "-1", "-i", cycle], f"settb=AVTB,setpts=PTS-STARTPTS,fps={fps}"
    return ["-i", path], chain


def make_clip(home, p, s, params, render=None, replacement=None, check=None, first=0, last=None):
    w, h = params["w"], params["h"]
    fps = p["fps"]
    last = s["frames"] if last is None else last
    n = last - first
    require(0 <= first < last <= s["frames"], "帧区间有误")
    custom = home.config.get("font", "")
    title = {k: s[k] for k in ("title", "subtitle", "title_pos", "title_from", "title_to", "fit")}
    if replacement:
        title["range"] = source_range(s)
    source_id = render["cache_key"] if render else p["assets"][s["replacement"]]["sha"]
    font_id = file_sha(custom) if custom and Path(custom).is_file() and (s["title"] or s["subtitle"]) else ""
    cache_id = digest(
        ["clip-6", source_id, title, w, h, fps, first, last, s["frames"], font_id, p["scene"]["palette"]]
    )[:32]
    clip = home.directory("cache") / "clips" / (cache_id + ".mp4")
    with (
        lock(clip.with_suffix(".lock"), timeout=3600, check=check),
        tempfile.TemporaryDirectory(dir=clip.parent) as work,
    ):
        if check:
            check()
        if cache_valid(clip):
            return str(clip)
        cwd = None
        if replacement:
            inputs, base = replacement_filter(home, s, replacement, w, h, fps, last, check, work)
            base += (
                f",tpad=stop_mode=clone:stop_duration={s['frames'] / fps + 0.1},"
                f"trim=start_frame={first}:end_frame={last},setpts=PTS-STARTPTS"
            )
        else:
            # The image2 pattern parser treats even folder names as printf text.
            cwd = Path(render["directory"]) / "frames"
            inputs = [
                "-framerate",
                fps,
                "-start_number",
                first,
                "-start_number_range",
                1,
                "-t",
                f"{n / fps:.10f}",
                "-i",
                "%06d.png",
            ]
            base = f"trim=end_frame={n},setpts=PTS-STARTPTS"
        chain = ("[0:V:0]" if replacement else "[0:v]") + base + "[src];"
        top = "[src]"
        start = s["title_from"] - first
        end = (s["title_to"] or s["frames"]) - first
        if (s["title"] or s["subtitle"]) and end > 0 and start < n:
            card = Path(work) / "title.png"
            title_card(s, w, h, p["scene"]["palette"], custom).save(card)
            inputs += ["-i", card]
            chain += f"[src][1:v]overlay=format=rgb:enable='between(n,{max(0, start)},{end - 1})'[t];"
            top = "[t]"
        chain += top + "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[out]"
        ff(
            home,
            [*inputs, "-filter_complex", chain, "-map", "[out]", "-frames:v", n, *encode(w, h, fps)],
            clip,
            check,
            cwd=cwd,
        )
        require(probe(home, clip, check)["frames"] == n, "编码后帧数不匹配")
        mark_cache(clip)
        return str(clip)


def extract_frames(home, clip, folder, first, indices, check=None):
    """Export the conformed replacement, with the original in-shot frame numbers."""
    if not indices:
        return []
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    continuous = indices[0] == first and len(indices) == indices[-1] - first + 1
    filters = (
        []
        if continuous
        else ["-vf", "select='" + "+".join("eq(n," + str(i - first) + ")" for i in indices) + "'"]
    )
    passthrough(
        [
            home.tool("ffmpeg"),
            "-v",
            "error",
            "-xerror",
            "-nostdin",
            "-y",
            "-i",
            Path(clip).resolve(),
            "-map",
            "0:v:0",
            *filters,
            "-an",
            "-fps_mode",
            "passthrough",
            "-frames:v",
            len(indices),
            "-start_number",
            first,
            "%06d.png" if continuous else "preview-%06d.png",
        ],
        check=check,
        cwd=folder,
        timeout=3600,
    )
    out = []
    for pos, index in enumerate(indices):
        path = folder / f"{index:06d}.png"
        if not continuous:
            os.replace(folder / f"preview-{first + pos:06d}.png", path)
        require(path.is_file() and path.stat().st_size > 0, "未能解码替换片段的所有选定帧")
        out.append(dict(frame=index, path=str(path)))
    return out


def audio_filter(p, offset_frames=0):
    fps = p["fps"]
    duration = total(p) / fps
    start = offset_frames / fps - p.get("audio_offset", 0)
    return (
        f"atrim=start={max(0.0, start):.9f},asetpts=PTS-STARTPTS,"
        f"aresample=48000,adelay={round(min(duration, max(-start, 0)) * 48000)}S:all=1,volume={p['volume']},"
        f"apad,atrim=end_sample={round(duration * 48000)},afade=t=out:st={max(0.0, duration - 0.12)}:d=0.12"
    )


def audio_mix(home, p, check=None):
    import numpy as np

    samples = round(48000 * total(p) / p["fps"])
    require(samples <= 48000 * 1800, "单条 AUDIO 限制为 30 分钟")
    path = source(home, p, check)
    if not path:
        return np.zeros((2, samples), dtype=np.float32)
    tmp = home.directory("cache") / "audio" / (uid() + ".raw")
    try:
        loop = ["-stream_loop", "-1"] if p["audio"] == "builtin" else []
        ff(
            home,
            [*loop, "-i", path, "-vn", "-af", audio_filter(p), "-ar", "48000", "-ac", "2", "-f", "f32le"],
            tmp,
            check,
        )
        data = np.fromfile(tmp, dtype="<f4").reshape(-1, 2).T
        require(data.shape[1] == samples, "音轨长度异常")
        return np.ascontiguousarray(data)
    finally:
        tmp.unlink(missing_ok=True)


def edit_audio(p, offset_frames):
    """Use original score ranges when the render selection skips or reorders shots."""
    if not isinstance(offset_frames, (tuple, list)):
        return ["-map", "1:a:0", "-af", audio_filter(p, offset_frames)]
    fps = p["fps"]
    require(
        len(offset_frames) == len(p["shots"]) and all(type(i) is int and i >= 0 for i in offset_frames),
        "源时间码错误",
    )
    spans = []
    for start, (_, a, b) in zip(offset_frames, timeline(p)):
        if spans and start == spans[-1][0] + a - spans[-1][1]:
            spans[-1][2] = b
        else:
            spans.append([start, a, b])
    if len(spans) == 1:
        return ["-map", "1:a:0", "-af", audio_filter(p, spans[0][0])]
    pos = lambda frame: round(frame * 48000 / fps)
    offset = round(p.get("audio_offset", 0) * 48000)
    slices = []
    for i, (start, a, b) in enumerate(spans):
        anchor = pos(start) - offset
        length = pos(b) - pos(a)
        delay = min(length, max(0, -anchor))
        begin = max(0, anchor)
        slices.append(
            f"[in{i}]atrim=start_sample={begin}:end_sample={begin + length},asetpts=PTS-STARTPTS,"
            f"adelay={delay}S:all=1,apad=whole_len={length},atrim=end_sample={length},asetpts=N/SR/TB[seg{i}]"
        )
    cuts = len(spans)
    split = f"[1:a:0]aresample=48000,asplit={cuts}" + "".join(f"[in{i}]" for i in range(cuts))
    end = "".join(f"[seg{i}]" for i in range(cuts)) + f"concat=n={cuts}:v=0:a=1,volume={p['volume']},"
    end += f"afade=t=out:st={max(0.0, total(p) / fps - 0.12)}:d=0.12[mix]"
    return ["-filter_complex", ";".join([split, *slices, end]), "-map", "[mix]"]


def join(home, p, clips, out, check=None, offset_frames=0):
    """Trim or pad only the audio, preserve the original video packets."""
    fps = p["fps"]
    require(len(clips) == len(p["shots"]), "片段数与镜头表不符")
    cache = home.directory("cache") / "mux"
    cache.mkdir(parents=True, exist_ok=True)
    audio = source(home, p, check)
    with tempfile.TemporaryDirectory(dir=cache) as td:
        td = Path(td)
        # Fixed relative filenames keep concat instructions free of local paths.
        names = []
        previous = 0
        for i, (_, start, end) in enumerate(timeline(p)):
            path = clips[i]
            name = f"{i:04d}.mp4"
            try:
                os.link(path, td / name)
            except OSError:
                shutil.copyfile(path, td / name)
            names.append("file " + name)
            # Round absolute edit points (not each duration) to avoid drift
            # through long strings of cuts at 23, 24, 29, 30, 60 or 120 fps.
            next_us = round(end * 1_000_000 / fps)
            names.append(f"duration {(next_us - previous) / 1_000_000:.6f}")
            previous = next_us
        (td / "list.ffconcat").write_text(
            "ffconcat version 1.0\n" + "\n".join(names) + "\n", encoding="ascii"
        )
        # ffconcat resolves paths as URLs. A '#' in an absolute playlist
        # path truncates its parent. Give it only safe names inside td.
        args = ["-f", "concat", "-safe", "1", "-i", "list.ffconcat"]
        if audio:
            if p["audio"] == "builtin":
                args += ["-stream_loop", "-1"]
            args += ["-i", Path(audio).absolute()]
            args += [
                "-map",
                "0:v:0",
                *edit_audio(p, offset_frames),
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ac",
                "2",
                "-ar",
                "48000",
            ]
        else:
            args += ["-map", "0:v:0", "-an"]
        args += [
            "-c:v",
            "copy",
            "-video_track_timescale",
            fps * 1000,
            "-movie_timescale",
            fps * 1000,
            "-movflags",
            "+faststart",
            "-map_metadata",
            "-1",
        ]
        ff(home, args, out, check, cwd=td)
    return str(out)


def proxy(home, path, check=None, width=960):
    path = Path(path)
    dest = home.directory("cache") / "proxies" / (digest(["proxy-3", file_sha(path), width])[:28] + ".webm")
    with lock(dest.with_suffix(".lock"), timeout=3600, check=check):
        if not cache_valid(dest):
            ff(
                home,
                [
                    "-i",
                    path,
                    "-map",
                    "0:V:0",
                    "-map",
                    "0:a:0?",
                    "-vf",
                    f"scale='max(2,floor(min({int(width)},iw)/2)*2)':-2",
                    "-c:v",
                    "libvpx",
                    "-threads",
                    "6",
                    "-deadline",
                    "realtime",
                    "-cpu-used",
                    "5",
                    "-b:v",
                    "2500k",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "libopus",
                    "-b:a",
                    "128k",
                ],
                dest,
                check,
            )
            mark_cache(dest)
    return str(dest)


def review(home, path, p, check=None):
    import numpy as np

    info = probe(home, path, check)
    folder = home.directory("cache") / "qc"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / (uid() + ".gray")
    problems = []
    try:
        passthrough(
            [
                home.tool("ffmpeg"),
                "-v",
                "error",
                "-xerror",
                "-nostdin",
                "-i",
                path,
                "-map",
                "0:v:0",
                "-an",
                "-vf",
                "scale=64:36:flags=area,format=gray",
                "-fps_mode",
                "passthrough",
                "-f",
                "rawvideo",
                tmp,
            ],
            check=check,
            timeout=3600,
        )
        frames = tmp.stat().st_size // (64 * 36)
        info["decoded"] = frames
        require(frames == total(p) and abs(info["fps"] - p["fps"]) < 0.001, "导出后帧数或帧率不符")
        if p.get("audio"):
            require(
                info["audio"] and abs(info["audio_duration"] - frames / p["fps"]) <= 1 / p["fps"] + 0.001,
                "音画长度不匹配",
            )
        with tmp.open("rb") as stream:
            for s, start, end in timeline(p):
                gray = np.frombuffer(stream.read((end - start) * 64 * 36), np.uint8).reshape(-1, 64 * 36)
                f = gray.astype("int16")
                dark = np.where((f.mean(axis=1) < 5) & (f.max(axis=1) < 30))[0]
                if dark.size:
                    problems.append(
                        dict(
                            shot=s["id"],
                            frame=int(dark[0]),
                            global_frame=start + int(dark[0]),
                            type="疑似黑帧",
                            count=len(dark),
                        )
                    )
                if s.get("intentional_hold") or s.get("move") == "still":
                    continue
                diff = np.abs(np.diff(f, axis=0)).mean(axis=1)
                streak = 0
                for j, x in enumerate(diff[: max(0, len(diff) - s["hold"])]):
                    streak = streak + 1 if x < 0.12 else 0
                    if streak >= max(4, round(p["fps"] * 0.75)):
                        problems.append(
                            dict(
                                shot=s["id"],
                                type="疑似意外静止",
                                frame=j + 1 - streak,
                                global_frame=start + j + 1 - streak,
                            )
                        )
                        break
    finally:
        tmp.unlink(missing_ok=True)
    return dict(
        streams=info,
        findings=problems,
        visual_review="需人工确认" if problems else "抽检无异常，建议人工复看",
    )
