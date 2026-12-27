"""Read the exact uncompressed float scanline format produced by blender_scene."""

from __future__ import annotations

import struct
from pathlib import Path
import numpy as np
from PIL import Image
from .project import require


def _name(f):
    words = bytearray()
    for _ in range(256):
        c = f.read(1)
        if c == b"\0":
            return bytes(words).decode("ascii")
        if not c:
            break
        words.extend(c)
    raise ValueError("EXR header")


def read_exr(path, width, height):
    """Return just the channels needed for controls. No external EXR extension required."""
    with open(path, "rb") as f:
        magic, version = struct.unpack("<II", f.read(8))
        require(magic == 20000630 and not version & 0x1A00, "不支持的 EXR 类型")
        attrs = {}
        for _ in range(200):
            name = _name(f)
            if not name:
                break
            _name(f)
            (length,) = struct.unpack("<I", f.read(4))
            require(length < 8 << 20, "EXR 属性过大")
            attrs[name] = f.read(length)
        require(attrs["compression"] == b"\x00", "控制通道需要无压缩 EXR")
        require(struct.unpack("<4i", attrs["dataWindow"]) == (0, 0, width - 1, height - 1), "EXR 尺寸有误")
        from io import BytesIO

        spec = BytesIO(attrs["channels"])
        names = []
        while ch := _name(spec):
            pixel, _, sx, sy = struct.unpack("<i4sii", spec.read(16))
            require(pixel == 2 and sx == sy == 1, "控制通道不是全精度浮点")
            names.append(ch.partition(".")[2])
        require(len(names) < 64 and "Depth.Z" in names, "没有深度通道")
        offsets = struct.unpack(f"<{height}Q", f.read(height * 8))
        idx = {
            name: names.index(name) for name in ("Depth.Z", "Combined.A", "Normal.X", "Normal.Y", "Normal.Z")
        }
        idx.update({name: i for i, name in enumerate(names) if name.startswith("Vector.")})
        channels = {name: np.empty((height, width), np.float32) for name in idx}
        found = set()
        for offset in offsets:
            f.seek(offset)
            y, size = struct.unpack("<iI", f.read(8))
            require(0 <= y < height and y not in found and size == len(names) * width * 4, "EXR 扫描线有误")
            found.add(y)
            a = np.frombuffer(f.read(size), dtype="<f4").reshape(len(names), width)
            for k, index in idx.items():
                channels[k][y] = a[index]
    return channels


def convert_exr(path, w, h, near, far):
    src = Path(path)
    ch = read_exr(src, w, h)
    depth = ch["Depth.Z"]
    mask = np.clip(ch["Combined.A"], 0, 1)
    norm = np.stack([ch["Normal." + a] for a in "XYZ"], axis=-1)
    valid = (mask > 0.001) & np.isfinite(depth) & (depth > 0) & (depth < 1e6)
    gray = np.where(valid, np.clip((far - depth) / (far - near), 0, 1), 0)
    normal = np.where(valid[..., None], np.clip((norm + 1) * 0.5, 0, 1), 0)
    for name, a, scale in [("depth", gray, 65535), ("mask", mask, 255), ("normal", normal, 255)]:
        im = Image.fromarray(np.rint(a * scale).astype("uint16" if scale > 255 else "uint8"))
        im.save(src.with_suffix("." + name + ".png"))
    del gray, normal, norm
    # False colour is for review only. The original 32-bit values remain in the EXR.
    scale = max(1.0, w * 0.02)
    preview = Image.new("RGB", (w, h))
    peak = 0.0
    for y in range(0, h, 256):
        rows = slice(y, y + 256)
        flow = motion_fields(ch, rows)[1]
        dx, dy = flow[..., 0], flow[..., 1]
        speed = np.hypot(dx, dy)
        peak = max(peak, float(speed.max()))
        hue = np.mod(np.arctan2(-dy, dx) / (2 * np.pi), 1.0)
        hsv = np.empty((*dx.shape, 3), np.uint8)
        hsv[..., 0] = np.rint(hue * 255)
        hsv[..., 1] = 224
        hsv[..., 2] = np.rint(np.sqrt(np.clip(speed / scale, 0, 1)) * 255)
        tile = Image.frombytes("HSV", (w, len(hsv)), hsv.tobytes()).convert("RGB")
        preview.paste(tile, (0, y))
    preview.save(src.with_suffix(".motion.png"))
    return dict(
        foreground=round(float(valid.mean()), 5),
        near=near,
        far=far,
        motion_max_px=round(peak, 5),
        motion_scale_px=scale,
    )


def motion_fields(ch, rows=slice(None)):
    """Screen displacements at each current pixel, x right, y down, in pixels."""
    require(all("Vector." + a in ch for a in "XYZW"), "缺少四通道运动矢量，请重新渲染分层")
    x, y, z, w = (ch["Vector." + a][rows] for a in "XYZW")
    prev = np.stack([x, -y], axis=-1)
    nxt = np.stack([-z, w], axis=-1)
    mask = ch["Combined.A"][rows] > 0.001
    for flow in (prev, nxt):
        flow[~mask | ~np.isfinite(flow).all(axis=-1)] = 0.0
    return prev, nxt
