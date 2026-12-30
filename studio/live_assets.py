"""Bounded, read-only CPU proxies for the Studio viewport. Never used for export."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from io import BytesIO
import json
from pathlib import Path
import struct
import subprocess
import time

import numpy as np
from PIL import Image

from nano_film.common import FilmError, NO_WINDOW, numeric, subprocess_env
from nano_film.project import require


def _pack(array):
    return base64.b64encode(array.tobytes()).decode("ascii")


def _texture(source, size):
    with Image.open(source, formats=("JPEG", "PNG", "WEBP")) as im:
        require(im.width * im.height <= 48_000_000, "图片过大，实时预览暂不使用该贴图")
        im.thumbnail((size, size), Image.Resampling.LANCZOS)
        return dict(w=im.width, h=im.height, data=_pack(im.convert("RGB")))


def _environment(path, decoder, executable, check):
    # Decode only a single local image, with the configured software decoder.
    # Preserve scene-linear values for both the background and the reflections.
    require(decoder in ("hdr", "exr"), "环境光格式无效")
    w, h = 256, 128
    args = [
        executable, "-nostdin", "-loglevel", "error", "-hwaccel", "none", "-threads", "1",
        "-protocol_whitelist", "file", "-f", "image2", "-pattern_type", "none",
        "-c:v", decoder, "-max_pixels", "68000000", "-i", str(path), "-frames:v", "1",
        "-filter_threads", "1", "-vf", f"scale={w}:{h}:flags=area",
        "-pix_fmt", "gbrpf32le", "-f", "rawvideo", "pipe:1",
    ]
    with subprocess.Popen(
        args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env=subprocess_env(), creationflags=NO_WINDOW,
    ) as proc:
        until = time.monotonic() + 12
        try:
            while True:
                check()
                try:
                    raw, _ = proc.communicate(timeout=0.2)
                    break
                except subprocess.TimeoutExpired:
                    require(time.monotonic() < until, "读取环境光超时")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
        require(proc.returncode == 0 and len(raw) == w*h*12, "环境光无法解码，预览沿用布景色")
    data = np.frombuffer(raw, "<f4").reshape(3, h, w)[[2, 0, 1]].transpose(1, 2, 0)
    np.nan_to_num(data, copy=False, nan=0.0, posinf=100.0, neginf=0.0)
    np.clip(data, 0, 100, out=data)
    weights = np.sin(np.pi * (np.arange(h) + .5) / h)
    average = np.average(data.mean(axis=1), axis=0, weights=weights)
    return dict(environment=dict(w=w, h=h, data=_pack(data), average=average.tolist()))


_INVALID = "GLB 数据无效，实时预览使用占位"
_LARGE = "模型超出实时预览容量，使用占位"
_COMPONENTS = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_MAX_VERTICES = 1_500_000
_MAX_FACES = 2_000_000
_MAX_BYTES = 192 << 20


def _vector(v, n):
    require(isinstance(v, list) and len(v) == n and all(type(x) in (int, float) for x in v), _INVALID)
    a = np.asarray(v, dtype=np.float64)
    require(np.isfinite(a).all(), _INVALID)
    return a


def _uint(n):
    require(type(n) is int and 0 <= n <= 0xFFFFFFFF, _INVALID)
    return n


def _entry(items, index):
    require(isinstance(items, list) and _uint(index) < len(items), _INVALID)
    return items[index]


def _transform(node):
    if "matrix" in node:
        m = _vector(node["matrix"], 16).reshape(4, 4).T
        require(np.allclose(m[3], [0, 0, 0, 1]), _INVALID)
        return m
    q = _vector(node.get("rotation", [0, 0, 0, 1]), 4)
    norm = np.linalg.norm(q)
    require(.0001 < norm < 10000, _INVALID)
    x, y, z, w = q / norm
    m = np.eye(4)
    m[:3, :3] = [
        [1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
        [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
        [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)],
    ]
    m[:3, :3] *= _vector(node.get("scale", [1, 1, 1]), 3)
    m[:3, 3] = _vector(node.get("translation", [0, 0, 0]), 3)
    return m


@dataclass
class _Mesh:
    local: np.ndarray
    matrix: np.ndarray
    xyz: np.ndarray
    normals: np.ndarray
    uv: np.ndarray
    faces: np.ndarray
    material: dict

    def remove(self, keep):
        ids = np.flatnonzero(keep)
        self.local, self.xyz = self.local[ids], self.xyz[ids]
        self.normals, self.uv = self.normals[ids], self.uv[ids]
        self.faces = (np.cumsum(keep, dtype=np.int32)-1)[self.faces[keep[self.faces].all(axis=1)]]

    def bounds(self):
        # Match Blender's transformed object-space bounding box, including rotations.
        a, b = self.local.min(axis=0), self.local.max(axis=0)
        m = self.matrix
        center = m[:3, :3] @ ((a+b)*.5) + m[:3, 3]
        radius = np.abs(m[:3, :3]) @ ((b-a)*.5)
        return center-radius, center+radius


def _remove_floor(items, percent, check):
    """Weld coincident seam vertices for connectivity only. Never cut attached geometry."""
    lo = min(x.xyz[:, 2].min() for x in items)
    hi = max(x.xyz[:, 2].max() for x in items)
    if hi <= lo:
        return
    limit = lo + (hi-lo) * percent / 100
    below = [x.xyz[:, 2] < limit for x in items]
    points = np.concatenate([x.xyz[mask] for x, mask in zip(items, below)])
    if not len(points):
        return
    check()
    rounded = np.round(points / (hi-lo), 6)
    # Component 0 contains every vertex reaching the cut line.
    _, index = np.unique(rounded, axis=0, return_inverse=True)
    index = index.reshape(-1).astype(np.int32) + 1
    parent = np.arange(int(index.max())+1, dtype=np.int32)
    groups = []
    offset = 0
    for part, mask in zip(items, below):
        check()
        ids = np.zeros(len(mask), dtype=np.int32)
        n = int(mask.sum())
        ids[mask] = index[offset:offset+n]
        offset += n
        groups.append(ids)
    # Union by minimum root and path compression, also across submeshes.
    for _ in range(64):
        check()
        changed = False
        for part, ids in zip(items, groups):
            if not ids.any():
                continue
            abc = parent[ids[part.faces]]
            low = abc.min(axis=1)
            if (abc != low[:, None]).any():
                np.minimum.at(parent, abc, low[:, None])
                changed = True
        if not changed:
            break
        while not np.array_equal(parent, parent[parent]):
            parent = parent[parent]
    else:
        raise FilmError("底座连接关系过于复杂，请关闭底座清除")
    for part, ids in zip(items, groups):
        part.remove(parent[ids] == 0)
    items[:] = [x for x in items if len(x.faces)]
    require(items, "底座清除后没有可预览的网格")


def _simplify(v, faces, target):
    """Cluster within one primitive, retaining its materials and UV seams."""
    if len(faces) <= target:
        return v, faces
    xyz = v[:, :3]
    low = xyz.min(axis=0)
    side = max(1e-8, float((xyz.max(axis=0)-low).max()))
    cells = int(np.clip(np.sqrt(target)*.7, 4, 240))
    for _ in range(6):
        coord = np.floor((xyz-low) * (cells/side)).astype(np.int64)
        label = coord[:, 0] + (cells+1)*(coord[:, 1]+(cells+1)*coord[:, 2])
        if v[:, 6:].any():
            uv = np.clip(np.floor(v[:, 6:]*4), -127, 127).astype(np.int64)
            label = label*65536 + (uv[:, 0]+127)*256 + uv[:, 1]+127
        _, keep, remap = np.unique(label, return_index=True, return_inverse=True)
        new = remap.reshape(-1)[faces]
        a, b, c = new.T
        new = new[(a != b) & (b != c) & (a != c)]
        if len(new) and (len(new) <= target*1.3 or cells <= 2):
            return v[keep], new
        if not len(new):
            break
        cells = max(2, int(cells*min(.74, np.sqrt(target/len(new)))))
    return v, faces


class _GLB:
    def __init__(self, path, check):
        self.check = check
        self.parts, self.maps, self.sources = [], [], {}
        self.vertices = self.faces = 0
        self.note = set()
        length = path.stat().st_size
        require(28 <= length <= _MAX_BYTES, _LARGE)
        with path.open("rb") as fp:
            magic, version, size, n, tag = struct.unpack("<4s4I", fp.read(20))
            require(magic == b"glTF" and version == 2 and size == length and tag == 0x4E4F534A, _INVALID)
            require(0 < n < min(32 << 20, size-20), _INVALID)
            self.meta = json.loads(fp.read(n).decode("utf8"))
            require(self.meta["asset"]["version"] == "2.0", _INVALID)
            count, kind = struct.unpack("<II", fp.read(8))
            require(kind == 0x004E4942 and count+28+n == length, _INVALID)
            require(len(self.meta["buffers"]) == 1, _INVALID)
            buf = self.meta["buffers"][0]
            require(not buf.get("uri") and 0 <= count-_uint(buf["byteLength"]) <= 3, _INVALID)
            self.raw = memoryview(fp.read(buf["byteLength"]))
            require(len(self.raw) == buf["byteLength"], _INVALID)
        for img in self.meta.get("images", []):
            require(not img.get("uri") or img["uri"].startswith("data:image/"), _INVALID)
        if self.meta.get("animations") or self.meta.get("skins"):
            self.note.add("GLB 使用静态姿态")
        require(not set(self.meta.get("extensionsRequired", [])) & {
            "KHR_draco_mesh_compression", "EXT_meshopt_compression",
        }, "压缩 GLB 暂用占位，可换用未压缩的 GLB")
        self.visited = set()

    def _view(self, i):
        entry = _entry(self.meta["bufferViews"], i)
        a, n = _uint(entry.get("byteOffset", 0)), _uint(entry["byteLength"])
        require(entry.get("buffer", 0) == 0 and 0 < n <= len(self.raw)-a, _INVALID)
        return self.raw[a:a+n], entry

    def _read(self, i, width, count=None):
        a = _entry(self.meta["accessors"], i)
        require("sparse" not in a, "稀疏网格暂用占位")
        require(a["type"] == {1: "SCALAR", 2: "VEC2", 3: "VEC3"}[width], _INVALID)
        data, entry = self._view(a["bufferView"])
        offset, n = _uint(a.get("byteOffset", 0)), _uint(a["count"])
        require(count is None or count == n, _INVALID)
        require(0 < n <= (3*_MAX_FACES if width == 1 else _MAX_VERTICES), _LARGE)
        dtype = np.dtype(_COMPONENTS[_uint(a["componentType"])])
        row = dtype.itemsize*width
        step = _uint(entry.get("byteStride", row))
        require(row <= step <= 252 and offset+row+(n-1)*step <= len(data), _INVALID)
        v = np.ndarray((n, width), dtype, data, offset, (step, dtype.itemsize))
        if width == 1:
            require(dtype.kind == "u" and not a.get("normalized"), _INVALID)
            return v.reshape(-1)
        require(np.isfinite(v).all(), _INVALID)
        if dtype.kind != "f" and a.get("normalized"):
            return np.maximum(-1., v.astype(np.float32) / float(np.iinfo(dtype).max))
        return v

    def _map(self, ref):
        tex = _entry(self.meta["textures"], ref["index"])
        index = tex.get("extensions", {}).get("EXT_texture_webp", {}).get("source", tex.get("source"))
        image = _entry(self.meta["images"], index)
        if index not in self.sources:
            if len(self.maps) >= 8:
                self.note.add("部分贴图使用材质色")
                return -1
            if "bufferView" in image:
                data = self._view(image["bufferView"])[0]
            else:
                uri = image["uri"]
                require(uri.startswith("data:image/") and ";base64," in uri, _INVALID)
                data = base64.b64decode(uri.split(",", 1)[1], validate=True)
            require(len(data) <= 32 << 20, _LARGE)
            self.sources[index] = len(self.maps)
            self.maps.append(_texture(BytesIO(data), 256))
        return self.sources[index]

    def _material(self, primitive):
        m = _entry(self.meta["materials"], primitive["material"]) if "material" in primitive else {}
        pbr = m.get("pbrMetallicRoughness", {})
        base = _vector(pbr.get("baseColorFactor", [1, 1, 1, 1]), 4)
        rgb = np.clip(base[:3], 0, 1)
        emit = np.clip(_vector(m.get("emissiveFactor", [0, 0, 0]), 3), 0, 1)
        texture = -1
        if m.get("alphaMode", "OPAQUE") != "OPAQUE":
            self.note.add("透明材质按实色预览")
        if "baseColorTexture" in pbr and "TEXCOORD_0" in primitive["attributes"]:
            try:
                texture = self._map(pbr["baseColorTexture"])
            except (OSError, ValueError, KeyError, TypeError, Image.DecompressionBombError):
                self.note.add("部分贴图使用材质色")
        return dict(
            rgb=np.maximum(rgb, emit).tolist(), emit=float(emit.max()), map=texture,
            metal=numeric(pbr.get("metallicFactor", 1), 0, 1, "金属度"),
            rough=numeric(pbr.get("roughnessFactor", 1), 0, 1, "粗糙度"),
        )

    def _primitive(self, part, matrix):
        self.check()
        if part.get("mode", 4) != 4:
            self.note.add("仅预览三角面")
            return
        if part.get("targets"):
            self.note.add("GLB 使用静态姿态")
        attr = part["attributes"]
        v = self._read(attr["POSITION"], 3)
        self.vertices += len(v)
        require(self.vertices <= _MAX_VERTICES and len(self.parts) < 2048, _LARGE)
        ids = self._read(part["indices"], 1) if "indices" in part else np.arange(len(v))
        require(len(ids) % 3 == 0 and ids.max() < len(v), _INVALID)
        self.faces += len(ids)//3
        require(self.faces <= _MAX_FACES, _LARGE)
        faces = ids.astype(np.int32).reshape(-1, 3)
        xyz = v @ matrix[:3, :3].T + matrix[:3, 3]
        require(np.isfinite(xyz).all() and np.max(np.abs(xyz)) < 1e12, _INVALID)
        if "NORMAL" in attr:
            src = self._read(attr["NORMAL"], 3, len(v))
            normals = src @ np.linalg.pinv(matrix[:3, :3])
        else:
            normals = np.zeros_like(xyz)
            for offset in range(0, len(faces), 65536):
                self.check()
                piece = faces[offset:offset+65536]
                a, b, c = (xyz[x] for x in piece.T)
                n = np.cross(b-a, c-a)
                for idx in piece.T:
                    np.add.at(normals, idx, n)
        normals /= np.maximum(1e-12, np.linalg.norm(normals, axis=1, keepdims=True))
        uv = self._read(attr["TEXCOORD_0"], 2, len(v)) if "TEXCOORD_0" in attr else np.zeros((len(v), 2))
        self.parts.append(_Mesh(v, matrix, xyz, normals, uv, faces, self._material(part)))

    def _node(self, node, parent, depth=0):
        self.check()
        entry = _entry(self.meta["nodes"], node)
        require(node not in self.visited and depth <= 128 and len(self.visited) < 8192, _INVALID)
        self.visited.add(node)
        world = parent @ _transform(entry)
        require(np.isfinite(world).all(), _INVALID)
        if "mesh" in entry:
            for part in _entry(self.meta["meshes"], entry["mesh"])["primitives"]:
                self._primitive(part, world)
        for child in entry.get("children", []):
            self._node(child, world, depth+1)

    def proxy(self, percent):
        roots = _entry(self.meta["scenes"], self.meta.get("scene", 0))["nodes"]
        # GLB Y-up to the studio's Blender Z-up coordinates.
        axes = np.eye(4)
        axes[1:3, 1:3] = [[0, -1], [1, 0]]
        for node in roots:
            self._node(node, axes)
        require(self.parts, "当前 GLB 场景中没有可预览的三角面")
        if percent:
            require("GLB 使用静态姿态" not in self.note, "动态 GLB 请把底座清除设为 0")
            _remove_floor(self.parts, percent, self.check)
        bounds = [part.bounds() for part in self.parts]
        lo, hi = np.min([x for x, _ in bounds], axis=0), np.max([x for _, x in bounds], axis=0)
        center = (lo+hi)*.5
        center[2] = lo[2]
        scale = 2.53 / max(1e-5, (hi-lo).max())
        parts, faces, vertices = [], 0, 0
        ratio = min(1, 55000/self.faces)
        for mesh in self.parts:
            self.check()
            v = np.empty((len(mesh.xyz), 8), dtype="<f4")
            v[:, :3] = (mesh.xyz-center)*scale
            v[:, 2] += .14
            v[:, 3:6] = mesh.normals
            v[:, 6:] = mesh.uv
            require(np.isfinite(v).all(), _INVALID)
            # A thin headband spanning the whole image needs much more silhouette
            # detail than a row of tiny fasteners with the same triangle count.
            extent = float(np.ptp(v[:, :3], axis=0).max())
            fraction = ratio if ratio >= 1 else ratio * min(2.5, max(.22, extent/.92))
            if .36 <= ratio and extent >= .5:
                fraction = 1
            v, tri = _simplify(v, mesh.faces, max(160, int(len(mesh.faces)*fraction)))
            if len(tri) != len(mesh.faces):
                self.note.add("GLB 已简化")
            faces += len(tri)
            vertices += len(v)
            require(faces <= 165000 and vertices <= 175000, _LARGE)
            parts.append(dict(v=_pack(v), t=_pack(tri.astype("<u4")), material=mesh.material))
        return dict(parts=parts, maps=self.maps, faces=faces, note=" · ".join(sorted(self.note)))


def preview_asset(catalog, p, request, check):
    """Accept catalog IDs and content digests only. Never open a path from the page."""
    aid = request.get("id")
    require(isinstance(aid, str) and aid in p["assets"], "请先将该素材加入项目")
    info = p["assets"][aid]
    kind = info["kind"]
    require(kind in ("glb", "texture", "env") and info["sha"] == request.get("sha"), "预览素材不匹配")
    percent = numeric(request.get("cutoff", 0), 0, 25, "底座高度百分比")
    check()
    path = Path(catalog.resolve(p, aid))
    check()
    try:
        if kind == "glb":
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                return _GLB(path, check).proxy(percent)
        if kind == "texture":
            return dict(maps=[_texture(path, 512)])
        return _environment(path, info["ext"], catalog.home.tool("ffmpeg"), check)
    except FilmError:
        raise
    except (
        OSError, ValueError, TypeError, AttributeError, KeyError, IndexError, ArithmeticError,
        struct.error, RecursionError, np.linalg.LinAlgError, Image.DecompressionBombError,
    ) as e:
        raise FilmError(_INVALID if kind == "glb" else "无法读取图片，预览沿用场景颜色") from e
