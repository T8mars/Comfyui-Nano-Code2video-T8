"""Read-only source catalog and portable, content-addressed project bundles."""

from __future__ import annotations
import json
import hashlib
import os
from pathlib import Path
import shutil
import struct
import tempfile
import zipfile
from .common import read_json, write_json, file_sha, uid, inside, lock, FilmError
from .project import ASSET_KINDS, validate, require


def without_png_file_stamp(data):
    """Drop the File text chunk in old Blender references, retaining encoded pixels."""
    require(data.startswith(b"\x89PNG\r\n\x1a\n"), "PNG 文件头无效")
    cursor = keep = 8
    out = None
    while cursor + 12 <= len(data):
        length, tag = struct.unpack_from(">I4s", data, cursor)
        end = cursor + 12 + length
        require(end <= len(data), "PNG 数据不完整")
        if (
            tag in (b"tEXt", b"iTXt", b"zTXt")
            and length >= 5
            and data[cursor + 8 : cursor + 13] == b"File\x00"
        ):
            if out is None:
                out = bytearray(data[:8])
            out.extend(memoryview(data)[keep:cursor])
            keep = end
        if tag == b"IEND":
            require(length == 0 and end == len(data), "PNG 文件结尾异常")
            if out is None:
                return data
            out.extend(memoryview(data)[keep:end])
            return bytes(out)
        cursor = end
    raise FilmError("PNG 数据不完整")


def glb_info(path):
    size = Path(path).stat().st_size
    with open(path, "rb") as fp:
        try:
            magic, version, length, n, t = struct.unpack("<4s4I", fp.read(20))
            require(
                magic == b"glTF" and version == 2 and length == size and t == 0x4E4F534A and 0 < n < 32 << 20,
                "仅支持自包含的 GLB 2.0",
            )
            meta = json.loads(fp.read(n).decode("utf-8"))
            require(meta.get("meshes"), "GLB 文件中没有网格")
            for asset in [*meta.get("images", []), *meta.get("buffers", [])]:
                uri = asset.get("uri", "")
                require(
                    not uri or uri.startswith(("data:image/", "data:application/octet-stream;base64,")),
                    "GLB 含有外部依赖，请先将资源打包到单个 GLB",
                )
            return {
                "meshes": len(meta.get("meshes", [])),
                "materials": len(meta.get("materials", [])),
                "images": len(meta.get("images", [])),
                "animations": len(meta.get("animations", [])),
            }
        except (struct.error, TypeError, AttributeError, UnicodeDecodeError, json.JSONDecodeError) as e:
            raise FilmError("无法解析 GLB 2.0") from e


def inspect_asset(path, kind=None):
    path = Path(path)
    ext = path.suffix[1:].lower()
    detected = next((k for k, v in ASSET_KINDS.items() if ext in v), "")
    require(detected and (not kind or kind == detected), "资源格式与用途不符")
    require(path.is_file() and 0 < path.stat().st_size <= 12 * (1 << 30), "资源为空或过大")
    if detected == "glb":
        glb_info(path)
    elif detected == "texture":
        from PIL import Image

        with Image.open(path) as im:
            im.verify()
    return detected, ext


class Catalog:
    def __init__(self, home):
        self.home = home
        self.root = home.folder("catalog")
        self.map = self.root / "locations.json"

    def record(self, sha, path):
        self.record_many({sha: path})

    def record_many(self, entries):
        if not entries:
            return
        with lock(self.root / ".map.lock"):
            try:
                info = read_json(self.map, {})
                require(isinstance(info, dict), "素材索引损坏")
            except (ValueError, RecursionError):
                shutil.copyfile(self.map, self.root / ("locations-original-" + uid() + ".bak"))
                info = {}
            info.update({sha: str(Path(path).resolve()) for sha, path in entries.items()})
            write_json(self.map, info)

    def import_file(self, p, path, kind=None, copy=False):
        path = Path(path).resolve()
        kind, ext = inspect_asset(path, kind)
        sha = file_sha(path)
        aid = "A" + sha[:24]
        descriptor = dict(kind=kind, name=path.name, ext=ext, sha=sha)
        if aid in p["assets"]:
            require(
                p["assets"][aid]["sha"] == sha and p["assets"][aid]["kind"] == kind,
                "已登记的同一文件与本次素材类型不符，请检查文件后缀",
            )
        if copy:
            path = self.keep(path, sha, ext)
        self.record(sha, path)
        p["assets"].setdefault(aid, descriptor)
        return aid

    def keep(self, path, sha, ext):
        output = inside(self.root / "media", f"{sha}.{ext}")
        output.parent.mkdir(parents=True, exist_ok=True)
        if not output.exists() or file_sha(output) != sha:
            tmp = output.with_suffix("." + uid() + ".tmp")
            try:
                shutil.copyfile(path, tmp)
                require(file_sha(tmp) == sha, "资源复制失败")
                os.replace(tmp, output)
            finally:
                tmp.unlink(missing_ok=True)
        return output

    def scan(self, kind="models", max_count=10000, check=None):
        suffixes = (
            {".gguf", ".safetensors", ".ckpt", ".onnx", ".pt"}
            if kind == "models"
            else {"." + ext for exts in ASSET_KINDS.values() for ext in exts}
        )
        seen = set()
        for folder in self.home.roots(kind):
            if not folder.is_dir():
                continue
            for base, dirs, files in os.walk(folder, followlinks=False):
                if check:
                    check()
                dirs[:] = [
                    x
                    for x in dirs
                    if not x.startswith(".")
                    and not os.path.islink(Path(base) / x)
                    and not getattr(os.path, "isjunction", lambda x: False)(Path(base) / x)
                ]
                dirs.sort(key=str.casefold)
                for fn in sorted(files, key=str.casefold):
                    path = Path(base) / fn
                    ext = path.suffix.lower()
                    if ext not in suffixes or path.is_symlink() or not path.is_file():
                        continue
                    if check:
                        check()
                    try:
                        path = path.resolve()
                        size = path.stat().st_size
                    except (OSError, RuntimeError):
                        continue
                    if not path.is_relative_to(folder) or path in seen:
                        continue
                    seen.add(path)
                    supported = True
                    if kind == "models":
                        supported = ext == ".gguf" and "mmproj" not in fn.lower()
                        if supported:
                            try:
                                with path.open("rb") as fh:
                                    supported = fh.read(4) == b"GGUF"
                            except OSError:
                                supported = False
                    yield dict(
                        path=str(path),
                        name=fn,
                        size=size,
                        root=str(folder),
                        status=("可尝试加载 GGUF" if kind == "models" else "可导入")
                        if supported
                        else "已发现，尚不能加载",
                        compatible=supported,
                    )
                    if len(seen) >= max_count:
                        return

    def resolve(self, p, aid):
        data = p["assets"][aid]
        sha = data["sha"]
        try:
            locations = read_json(self.map, {})
            preferred = locations.get(sha, "") if isinstance(locations, dict) else ""
        except (ValueError, RecursionError):
            preferred = ""
        candidates = [preferred, self.root / "media" / f"{sha}.{data['ext']}"]
        for loc in candidates:
            try:
                if isinstance(loc, (str, Path)) and loc and Path(loc).is_file() and file_sha(loc) == sha:
                    return Path(loc).resolve()
            except (OSError, ValueError):
                continue
        for info in self.scan("assets"):
            if Path(info["path"]).suffix[1:].lower() != data["ext"]:
                continue
            try:
                match = file_sha(info["path"]) == sha
            except OSError:
                continue
            if match:
                self.record(sha, info["path"])
                return Path(info["path"])
        raise FilmError(f"找不到 {data['name']}，请重新定位素材库或原文件（{sha[:10]}）")

    def missing(self, p):
        result = []
        for aid in p["assets"]:
            try:
                self.resolve(p, aid)
            except (FilmError, OSError):
                result.append(aid)
        return result

    def pack(self, p, output):
        validate(p)
        output = Path(output)
        temp = output.with_name("." + uid() + ".part")
        output.parent.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(temp, "w", allowZip64=True) as z:
                z.writestr("project.json", json.dumps(p, ensure_ascii=False, indent=2))
                for aid, meta in p["assets"].items():
                    source = self.resolve(p, aid)
                    checksum = hashlib.sha256()
                    with (
                        source.open("rb") as stream,
                        z.open(f"media/{aid}.{meta['ext']}", "w", force_zip64=True) as dst,
                    ):
                        while block := stream.read(1 << 20):
                            checksum.update(block)
                            dst.write(block)
                    require(checksum.hexdigest() == meta["sha"], "打包期间源素材有变化，已放弃本次导出")
            os.replace(temp, output)
        finally:
            temp.unlink(missing_ok=True)
        return output

    def unpack(self, path):
        path = Path(path)
        if path.suffix.lower() == ".json":
            p = validate(read_json(path))
        else:
            with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory(dir=self.home.root) as temp:
                require("project.json" in z.namelist(), "缺少工程清单")
                require(
                    len(z.infolist()) <= 1001 and z.getinfo("project.json").file_size <= 8 << 20, "包清单过大"
                )
                p = validate(json.loads(z.read("project.json").decode("utf-8-sig")))
                expected = ["project.json"] + [f"media/{aid}.{v['ext']}" for aid, v in p["assets"].items()]
                require(sorted(z.namelist()) == sorted(expected), "工程包内容与清单不符")
                require(len(expected) == len({x.casefold() for x in expected}), "工程包中有同名素材")
                require(
                    sum(i.file_size for i in z.infolist()) < min(40 << 30, shutil.disk_usage(temp).free // 2),
                    "素材过大或剩余空间不足",
                )
                checked = []
                for aid, meta in p["assets"].items():
                    name = f"{aid}.{meta['ext']}"
                    file = inside(temp, name)
                    require(z.getinfo("media/" + name).file_size <= 12 << 30, "单个素材超过上限")
                    with z.open("media/" + name) as src, file.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                    inspect_asset(file, meta["kind"])
                    require(file_sha(file) == meta["sha"], "工程包素材损坏")
                    checked.append((file, meta))
                # A bad last item must not replace the project's previous asset mappings.
                entries = {meta["sha"]: self.keep(file, meta["sha"], meta["ext"]) for file, meta in checked}
                self.record_many(entries)
        p["id"] = uid()
        p["revision"] = 0
        return p
