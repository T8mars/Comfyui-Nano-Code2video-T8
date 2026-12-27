"""Only standard-library code in the workspace, CLI and configuration layer."""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

PACKAGE = Path(__file__).resolve().parent
BASE = PACKAGE.parent
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")
RESERVED = re.compile(r"(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])$")


class FilmError(ValueError):
    pass


class Cancelled(FilmError):
    pass


class RevisionConflict(FilmError):
    """The caller may still recover a complete local draft as a separate copy."""


def uid():
    return uuid.uuid4().hex[:14]


def key(name):
    if type(name) is not str or not ID_RE.fullmatch(name) or RESERVED.fullmatch(name):
        raise FilmError("无效的项目、镜头或资源标识")
    return name


def inside(root, *parts):
    root = Path(root).resolve()
    p = root.joinpath(*parts).resolve()
    if not p.is_relative_to(root):
        raise FilmError("路径超出授权目录")
    return p


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


def file_sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _during_replace(operation):
    # Readers and the atomic writer can each hit a transient Windows sharing
    # violation. Only retry that filesystem operation, never the underlying job.
    for attempt in range(9):
        try:
            return operation()
        except PermissionError:
            if os.name != "nt" or attempt == 8:
                raise
            time.sleep(min(0.003 * 2**attempt, 0.16))


def read_json(path, default=None, limit=16 << 20):
    p = Path(path)

    def snapshot():
        # Bound and read the same open file, even if a newer version arrives.
        with p.open("rb") as f:
            size = os.fstat(f.fileno()).st_size
            if size > limit:
                raise FilmError("清单过大")
            return f.read(size)

    try:
        data = _during_replace(snapshot)
    except FileNotFoundError:
        if default is not None:
            return default
        raise
    return json.loads(data.decode("utf-8-sig"))


def write_bytes(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=p.parent, delete=False, prefix=".stage-", suffix=".tmp") as f:
            tmp = Path(f.name)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        # On Windows a brief overlapping status reader can deny FILE_SHARE_DELETE.
        # Keep the previous complete JSON visible until the rename succeeds.
        _during_replace(lambda: os.replace(tmp, p))
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def write_json(path, data):
    write_bytes(path, (json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode())


@contextlib.contextmanager
def lock(path, timeout=8, check=None):
    """An OS file lock is released even if a renderer crashes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as f:
        if not f.tell():
            f.write(b"\0")
            f.flush()
        f.seek(0)
        if os.name == "nt":
            import msvcrt

            def acquire():
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)

            def release():
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            def acquire():
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

            def release():
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)

        until = time.monotonic() + timeout
        while True:
            try:
                acquire()
                break
            except OSError:
                if check:
                    check()
                if time.monotonic() > until:
                    raise FilmError("任务正在执行，请稍后重试")
                time.sleep(0.12)
        try:
            yield
        finally:
            release()


def numeric(v, lo, hi, name, integer=False):
    types = (int,) if integer else (int, float)
    if type(v) not in types or not lo <= v <= hi or not math.isfinite(v):
        raise FilmError(f"{name} 应在 {lo} 到 {hi} 之间")
    return v


def clean_text(value, size=500, allow_empty=True):
    if not isinstance(value, str) or len(value) > size or "\0" in value:
        raise FilmError(f"文本有误，长度上限 {size}")
    if not value.strip() and not allow_empty:
        raise FilmError("名称不能为空")
    if re.search(
        r"(?i)(?:\bsk-[a-z0-9_-]{14,}|bearer +[a-z0-9._-]{12,}|https?://\S+[?&](signature|token|x-amz-signature)=)",
        value,
    ):
        raise FilmError("项目中不能包含密钥或带令牌的临时链接")
    return value


def safe_error(exc):
    s = str(exc)
    s = re.sub(r"(?i)(?:\bsk-[a-z0-9_-]{8,}|bearer +[a-z0-9._-]+|https?://\S+)", "[已隐藏]", s)
    return s[-1600:]


def subprocess_env():
    env = {
        k: v
        for k, v in os.environ.items()
        if not re.search(r"(?i)TOKEN|KEY|CREDENTIAL|SECRET|PASSWORD|^PYTHON|^BLENDER_|^QT_|^QML|^LLAMA_", k)
    }
    env.update(PYTHONUTF8="1", PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1")
    return env


def run(args, check=None, timeout=3600, cwd=None, on_line=None, allow_fail=False, stdout_only=False):
    """Keep tools outside the UI process. Do not inherit model credentials."""
    if check:
        check()
    start = time.monotonic()
    p = subprocess.Popen(
        [str(x) for x in args],
        cwd=cwd,
        env=subprocess_env(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL if stdout_only else subprocess.STDOUT,
        creationflags=NO_WINDOW,
    )
    from collections import deque
    from queue import Empty, Queue

    buf = deque(maxlen=4096 if stdout_only else 200)
    q = Queue()

    def drain():
        with p.stdout:
            for b in iter(p.stdout.readline, b""):
                q.put(b.decode("utf-8", errors="replace").rstrip())
        q.put(None)

    t = threading.Thread(target=drain, daemon=True)
    t.start()
    try:
        while True:
            if time.monotonic() - start > timeout:
                raise FilmError(f"{Path(args[0]).stem} 超过最长执行时间")
            if check:
                check()
            try:
                line = q.get(timeout=0.15)
            except Empty:
                continue
            if line is None:
                break
            buf.append(line)
            if on_line:
                on_line(line)
        p.wait(timeout=10)
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=15)
        t.join(2)
    output = "\n".join(buf)
    if p.returncode and not allow_fail:
        raise FilmError(f"{Path(args[0]).stem} 退出码 {p.returncode}\n{safe_error(output)}")
    return output


class Home:
    """Each installation resolves settings, executables and mutable data independently."""

    def __init__(self, root=None, base=None, extra_assets=(), extra_models=()):
        self.base = Path(base or (BASE.parent if BASE.name == "app" else BASE)).resolve()
        # A source checkout can also sit inside custom_nodes. Keep Studio's
        # projects and network settings separate from the node in that case.
        mixed_source = (self.base / "start.py").is_file() and (self.base / "nodes_t8.py").is_file()
        default_library = self.base / ("StudioLibrary" if mixed_source else "Library")
        self.root = Path(root or os.environ.get("NANOFILM_HOME") or default_library).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.settings_path = self.root / "settings.local.json"
        self.config_issue = ""
        try:
            self.config = read_json(self.settings_path, {})
            self._check_settings(self.config)
        except (ValueError, TypeError, RecursionError):
            # Keep the damaged settings file intact until an explicit save.
            self.config = {}
            self.config_issue = "本机设置无法读取，已用离线默认值启动。重新保存设置时会先备份原文件。"
        self.extra_assets = list(extra_assets)
        self.extra_models = list(extra_models)

    def folder(self, name):
        return inside(self.root, key(name))

    def directory(self, name):
        return Path(self.config.get(name) or self.folder(name)).resolve()

    def tool(self, name, required=True):
        rel = {
            "blender": "blender/blender",
            "ffmpeg": "ffmpeg/bin/ffmpeg",
            "ffprobe": "ffmpeg/bin/ffprobe",
            "llama": "llama/llama-completion",
        }[name]
        rel += ".exe" if os.name == "nt" else ""
        value = self.config.get(name)
        if name == "ffprobe" and not value and self.config.get("ffmpeg"):
            value = Path(self.config["ffmpeg"]).with_name(Path(rel).name)
        candidates = [Path(value)] if value else [self.base / "tools" / rel, self.base / ".build/tools" / rel]
        for p in candidates:
            if p.is_file():
                return str(p.resolve())
        if not value:
            found = shutil.which(Path(rel).name)
            if found:
                return found
        if required:
            raise FilmError(f"找不到 {name}，请设置工具路径")
        return ""

    def roots(self, kind):
        if kind not in ("models", "assets"):
            raise FilmError("未知资源类型")
        paths = [
            *self.config.get(kind, []),
            *(self.extra_models if kind == "models" else self.extra_assets),
            self.base / kind,
            self.root / kind,
        ]
        if (self.base / ".build" / kind).is_dir():
            paths.append(self.base / ".build" / kind)
        return list(dict.fromkeys(Path(x).resolve() for x in paths if x))

    @staticmethod
    def _check_settings(values):
        if not isinstance(values, dict):
            raise FilmError("设置格式错误")
        allowed = {
            "assets",
            "models",
            "blender",
            "ffmpeg",
            "ffprobe",
            "llama",
            "cache",
            "exports",
            "llm_model",
            "llm_url",
            "local_gguf",
            "local_gguf_id",
            "cloud_enabled",
            "cloud_budget",
            "cloud_total",
            "local_only",
            "device",
            "engine",
            "last_project",
            "agent_max_frames",
            "font",
            "lang",
        }
        if not set(values) <= allowed:
            raise FilmError("未知设置")
        for k, v in values.items():
            if k in ("assets", "models"):
                if not isinstance(v, list) or not all(
                    isinstance(x, str) and "\0" not in x and Path(x).is_absolute() for x in v
                ):
                    raise FilmError("请用绝对路径指定目录")
            elif k in ("cloud_enabled", "local_only"):
                if type(v) is not bool:
                    raise FilmError("开关格式有误")
            elif k in ("cloud_budget", "cloud_total", "agent_max_frames"):
                numeric(v, 1 if k == "agent_max_frames" else 0, 100000, k, k == "agent_max_frames")
                if k != "agent_max_frames" and v:
                    from decimal import Decimal

                    if v < 0.000001 or Decimal(str(v)).as_tuple().exponent < -14:
                        raise FilmError("媒体上限请填 0 或至少 0.000001 元，最多保留 14 位小数")
            else:
                clean_text(v, 2048)
                if k == "local_gguf_id" and v and not re.fullmatch(r"[0-9]{1,18}:[a-f0-9]{64}", v):
                    raise FilmError("模型指纹无效")
                if (
                    k in ("blender", "ffmpeg", "ffprobe", "llama", "cache", "exports", "font")
                    and v
                    and not Path(v).is_absolute()
                ):
                    raise FilmError("工具与素材请使用绝对路径")
                if (
                    k == "device"
                    and v not in ("CPU", "AUTO", "OPTIX", "CUDA", "HIP", "METAL")
                    or k == "engine"
                    and v not in ("cycles", "eevee")
                ):
                    raise FilmError("渲染器或设备无效")
                if k == "llm_url" and v:
                    from urllib.parse import urlsplit

                    try:
                        url = urlsplit(v)
                        port = url.port
                    except ValueError:
                        raise FilmError("兼容接口地址或端口无效") from None
                    if (
                        not url.hostname
                        or url.scheme not in ("http", "https")
                        or port == 0
                        or (port not in (None, 443) and url.hostname not in ("127.0.0.1", "localhost", "::1"))
                        or any(c in v for c in ("?", "#", "@", "\\", "\n", "\r", "\t", " "))
                        or url.scheme == "http"
                        and url.hostname not in ("127.0.0.1", "localhost", "::1")
                    ):
                        raise FilmError(
                            "兼容接口请使用 HTTPS 标准端口或本机回环地址。凭据需单独设置，网址中不能包含查询参数"
                        )

    def settings(self, values, *, expected=None):
        self._check_settings(values)
        with lock(self.root / ".settings.lock"):
            try:
                previous = read_json(self.settings_path, {})
                self._check_settings(previous)
            except (ValueError, TypeError, RecursionError):
                if set(values) == {"last_project"}:
                    self.config.update(values)
                    return self.config
                shutil.copyfile(self.settings_path, self.root / ("settings-original-" + uid() + ".bak"))
                previous = {}
            if expected is not None:
                actual = {k: v for k, v in previous.items() if k != "last_project"}
                if expected != digest(actual):
                    raise RevisionConflict("另一窗口已修改设置，请重新打开设置核对后再保存")
            config = {**previous, **values}
            if (
                "local_gguf" in values
                and values["local_gguf"] != previous.get("local_gguf")
                and "local_gguf_id" not in values
            ):
                config.pop("local_gguf_id", None)
            write_json(self.settings_path, config)
            self.config_issue = ""
            self.config = config
        return config
