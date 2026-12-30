"""Resolve ComfyUI input selections and expose only files under the host output tree."""

from __future__ import annotations

import os
from pathlib import Path
from zipfile import BadZipFile

from .nano_film.assets import Catalog
from .nano_film.common import FilmError, file_sha
from .nano_film.project import require


PROJECT_FILES = (".nfilm", ".json")
GLB_FILES = (".glb",)
LIGHTS = (".hdr", ".exr")
UPLOAD_FOLDER = "Nano-Code2video"
UPLOAD_LABEL = "上传/"
MAX_OPTIONS = 1500
JSON_LIMIT = 8 << 20


def _relative(path: Path, root: Path):
    try:
        resolved = path.resolve(strict=True)
        if resolved.is_relative_to(root) and resolved.is_file():
            return resolved
    except (OSError, ValueError, RuntimeError):
        pass
    return None


class InputFiles:
    """Keep the legacy one-based root numbers. Uploads have stable names across hosts."""

    def __init__(self, home, input_dir):
        self.input = Path(input_dir).resolve()
        self.roots = home.roots("assets")

    def options(self, extensions):
        # Prioritize the upload folder even if the host has thousands of unrelated inputs.
        names = []
        folder = self.input / UPLOAD_FOLDER
        try:
            if folder.is_dir() and folder.resolve().is_relative_to(self.input):
                for path in folder.iterdir():
                    if path.suffix.lower() in extensions and _relative(path, self.input):
                        names.append(UPLOAD_LABEL + path.name)
                        if len(names) >= MAX_OPTIONS:
                            return sorted(names, key=str.casefold)
        except (OSError, RuntimeError):
            # An unavailable input mount must not prevent opening the template node.
            pass
        uploaded_count = len(names)
        for index, root in enumerate(self.roots, 1):
            if len(names) >= MAX_OPTIONS:
                break
            if not root.is_dir():
                continue
            for parent, dirs, files in os.walk(root):
                if root == self.input and Path(parent) == root and UPLOAD_FOLDER in dirs:
                    dirs.remove(UPLOAD_FOLDER)
                for name in files:
                    if Path(name).suffix.lower() not in extensions:
                        continue
                    file = Path(parent) / name
                    if _relative(file, root):
                        names.append(f"{index}/{file.relative_to(root).as_posix()}")
                        if len(names) >= MAX_OPTIONS:
                            break
                if len(names) >= MAX_OPTIONS:
                    break
        return sorted(names[:uploaded_count], key=str.casefold) + sorted(names[uploaded_count:], key=str.casefold)

    def resolve(self, selection, extensions):
        require(isinstance(selection, str) and selection not in ("", "-"), "请先上传或选择文件")
        prefix, _, name = selection.partition("/")
        if prefix == UPLOAD_LABEL[:-1]:
            root, name = self.input, UPLOAD_FOLDER + "/" + name
        elif prefix == "input":
            # Some hosts flatten or reassign the requested upload subfolder.
            root = self.input
        elif prefix.isascii() and prefix.isdigit() and len(prefix) < 6 and 0 < int(prefix) <= len(self.roots):
            root = self.roots[int(prefix) - 1]
        else:
            raise FilmError("文件来源已失效，请重新上传或选择")
        require(
            not any(c in name for c in ("\\", ":", "\x00"))
            and all(p not in ("", ".", "..") for p in name.split("/"))
            and Path(name).suffix.lower() in extensions,
            "文件类型或名称无效，请重新上传 " + " / ".join(extensions),
        )
        path = _relative(root / name, root)
        require(path is not None and path.suffix.lower() in extensions, "文件不存在或已过期，请重新上传或选择")
        size = path.stat().st_size
        require(size > 0, "文件为空，请重新上传")
        if path.suffix.lower() == ".json":
            require(size <= JSON_LIMIT, "工程 JSON 超过 8 MB，请导出 .nfilm")
        return path

    def check(self, *entries):
        try:
            for selected, extensions in entries:
                if selected not in (None, "-"):
                    self.resolve(selected, extensions)
        except (FilmError, OSError, ValueError) as exc:
            return str(exc) if isinstance(exc, FilmError) else "无法读取文件，请重新上传"
        return True

    def fingerprint(self, source, extensions):
        if source in (None, "-"):
            return ""
        return file_sha(self.resolve(source, extensions))

    def project(self, home, source):
        path = self.resolve(source, PROJECT_FILES)
        try:
            return Catalog(home).unpack(path)
        except FilmError as exc:
            raise FilmError(f"无法打开工程。{exc}") from exc
        except (BadZipFile, KeyError, TypeError, ValueError, RuntimeError, OSError, EOFError) as exc:
            raise FilmError("工程文件无法读取，请上传 Nano-Code2video .nfilm 或工程 JSON，不能使用 ComfyUI 工作流 JSON") from exc


def download_ui(path, output_dir):
    """Let the browser use ComfyUI's own /view. Never serve arbitrary paths or create a new route."""
    original = Path(path)
    root = Path(output_dir).resolve()
    data = {"text": [str(original)]}
    if not original.resolve().is_relative_to(root):
        return data
    files = sorted(original.rglob("*")) if original.is_dir() else [original]
    visible = []
    for item in files:
        if item.suffix.lower() not in (".nfilm", ".json", ".srt", ".blend", ".glb"):
            continue
        if original.is_dir() and item.suffix.lower() not in (".blend", ".glb"):
            continue
        file = _relative(item, root)
        if file is None or file.suffix.lower() != item.suffix.lower():
            continue
        parent = file.parent.relative_to(root)
        visible.append(dict(filename=file.name, subfolder=parent.as_posix() if parent.parts else ""))
    if visible:
        data["nano_files"] = visible
    return data
