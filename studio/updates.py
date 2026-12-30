"""Studio's opt-in portable updater. Never installs Python, tools, weights or project files."""
from __future__ import annotations

import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import tempfile
import threading
import time
import urllib.request
import zipfile

from . import VERSION

REPO = "T8mars/Comfyui-Nano-Code2video-T8"
RELEASES = f"https://github.com/{REPO}/releases"
# The release feed follows the repository's identity even if its name changes.
REPO_ID = 1512768470
API = f"https://api.github.com/repositories/{REPO_ID}/releases?per_page=30"
LINKS = {
    "B站": "https://space.bilibili.com/385085361",
    "YouTube": "https://www.youtube.com/@T8star-Aix/",
    "API": "https://api.seedance.nz/sign-up?aff=5f4w",
    "免费画廊": "https://www.openzhenzhen.com",
    "在线 AI 应用": "https://www.runninghub.ai/zh-cn/user-center/1907375370302308353/userPost?inviteCode=rh-v1121",
    "ComfyUI 整合包": "https://pan.quark.cn/s/264edb7e36bd",
    "Hugging Face": "https://huggingface.co/t8star",
    "模型下载": "https://huggingface.co/t8star/Nano-Code2video-Comfy",
    "GitHub Releases": RELEASES,
}
MAX_BYTES = 96 * 1024 * 1024
_MUTEX = threading.Lock()


def version_key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", value):
        raise ValueError("版本号无效")
    return tuple(map(int, value.split(".")))


def package(version):
    product = "Nanolize" if version_key(version) <= (1, 3, 4) else "Nano-Code2video"
    return f"{product}-Studio-T8-v{version}-Windows-x64"


def _read(path):
    try:
        data = json.loads(path.read_text("utf8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path, data):
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), "utf8")
    tmp.replace(path)


def _preferences(path):
    raw = _read(path)
    checked = raw.get("checked")
    if type(checked) is not int or not 0 <= checked <= time.time():
        checked = 0
    available = raw.get("available")
    try:
        if version_key(available) <= version_key(VERSION):
            available = ""
    except ValueError:
        available = ""
    return dict(auto=raw.get("auto") is True, checked=checked, available=available,
                message=raw["message"] if isinstance(raw.get("message"), str) else "")


def status(base):
    folder = base / ".updates"
    portable = (base / "app/studio/updates.py").is_file() and any(
        (base / name).is_file() for name in ("Nano-Code2video Studio.exe", "Nanolize Studio.exe")
    )
    prefs = _preferences(folder / "settings.json") if portable else {}
    pending = _read(folder / "pending.json").get("version") if portable else None
    return dict(version=VERSION, portable=portable, auto=prefs.get("auto") is True,
                pending=pending, available="" if pending else prefs.get("available", ""),
                message=prefs.get("message", ""), checked=prefs.get("checked", 0),
                links=list(LINKS)[:-2])


def _open(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Nano-Code2video-Studio/" + VERSION})
    response = urllib.request.urlopen(request, timeout=12)
    if not re.match(r"https://(?:api\.github\.com|github\.com|release-assets\.githubusercontent\.com|objects\.githubusercontent\.com)/", response.url):
        response.close()
        raise ValueError("更新地址不受信任")
    return response


def latest():
    with _open(API) as response:
        releases = json.loads(response.read(4 * 1024 * 1024))
    if not isinstance(releases, list):
        raise ValueError("GitHub 版本列表不可用")
    choices = {}
    for release in releases:
        if not isinstance(release, dict) or not isinstance(release.get("assets"), list):
            continue
        tag = release.get("tag_name", "")
        if (release.get("draft") or release.get("prerelease") or not isinstance(tag, str)
                or not re.fullmatch(r"studio-v[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", tag)):
            continue
        v = tag.removeprefix("studio-v")
        filename = package(v) + ".zip"
        # Only trust canonical release pages returned by the pinned feed. Check the
        # download against that exact owner, repository, tag and archive name.
        page = release.get("html_url", RELEASES + "/tag/" + tag)
        if not isinstance(page, str) or not re.fullmatch(
            r"https://github\.com/T8mars/[A-Za-z0-9][A-Za-z0-9._-]*/releases/tag/" + re.escape(tag), page
        ):
            continue
        url = page.removesuffix("/tag/" + tag) + "/download/" + tag + "/" + filename
        for asset in release["assets"]:
            if isinstance(asset, dict) and asset.get("name") == filename and asset.get("browser_download_url") == url:
                choices[v] = dict(version=v, url=url, sha=asset.get("digest") or "", size=asset.get("size"))
    if not choices:
        raise ValueError("暂未找到 Studio Windows 正式版")
    return choices[max(choices, key=version_key)]


def _verify(path, asset):
    if not 0 < asset["size"] <= MAX_BYTES or path.stat().st_size != asset["size"]:
        raise ValueError("更新包大小不符")
    with path.open("rb") as file:
        if "sha256:" + hashlib.file_digest(file, "sha256").hexdigest() != asset["sha"]:
            raise ValueError("更新包 SHA-256 不匹配")


class _PageFiles(HTMLParser):
    """Check the local entry page without loading it or executing any code."""

    def __init__(self, folder):
        super().__init__()
        self.folder = folder

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        name = None
        if tag == "script":
            name = attrs.get("src")
        if tag == "link" and attrs.get("rel") == "stylesheet":
            name = attrs.get("href")
        if name and not name.startswith("qrc:/"):
            source = name.split("?", 1)[0].split("#", 1)[0]
            if not re.fullmatch(r"[a-zA-Z0-9_./-]+", source) or ".." in source or source.startswith("/") or not (self.folder / source).is_file():
                raise ValueError("更新包缺少界面文件")


def extract(path, version, target):
    prefix = package(version) + "/app/"
    seen = set()
    size = 0
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            if not info.filename.startswith(prefix) or info.is_dir():
                continue
            name = info.filename[len(prefix):]
            size += info.file_size
            if (size > 2 * MAX_BYTES or name.lower() in seen or len(seen) >= 1024
                    or not re.fullmatch(r"(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_.-]+\.(?:py|js|css|html|json|webp|webm|svg|jpg|png)", name)
                    or name.startswith(".") or ".." in name):
                raise ValueError("更新包文件无效")
            seen.add(name.lower())
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out)
    if not {"start.py", "studio/main.py", "studio/updates.py", "studio/app.js", "studio/index.html",
            "studio/__init__.py", "nano_film/__init__.py"}.issubset(seen):
        raise ValueError("更新包文件不完整")
    if f'VERSION = "{version}"' not in (target / "studio/__init__.py").read_text("utf8"):
        raise ValueError("更新包版本不匹配")
    # Fail before moving the installed app, even if the incoming start.py cannot run.
    try:
        for source in target.rglob("*.py"):
            compile(source.read_bytes(), source.name, "exec", dont_inherit=True)
    except (SyntaxError, ValueError, OverflowError, RecursionError) as exc:
        raise ValueError("更新包代码无法在本机 Python 环境中运行") from exc
    page = _PageFiles(target / "studio")
    page.feed((target / "studio/index.html").read_text("utf8"))
    page.close()


def request(base, action, check=lambda: None):
    if not status(base)["portable"]:
        raise ValueError("源码版请在 GitHub 下载 Windows 包或使用 Git 更新")
    if not _MUTEX.acquire(blocking=False):
        raise ValueError("正在检查或下载更新")
    folder = base / ".updates"
    settings = folder / "settings.json"
    try:
        prefs = _preferences(settings)
        if action in ("enable", "disable"):
            prefs["auto"] = action == "enable"
            _write(settings, prefs)
            return status(base)
        if action == "cancel":
            (folder / "pending.json").unlink(missing_ok=True)
            (folder / "pending.zip").unlink(missing_ok=True)
            prefs.update(auto=False, available="", message="已取消待安装版本，并关闭自动更新")
            _write(settings, prefs)
            return status(base)
        if action not in ("check", "download", "auto"):
            raise ValueError("未知的更新指令")
        checked_today = prefs["checked"] and time.localtime(prefs["checked"])[:3] == time.localtime()[:3]
        if action == "auto" and (not prefs["auto"] or checked_today and not prefs["available"]):
            return status(base)
        if (folder / "pending.json").is_file():
            return status(base)
        asset = latest()
        check()
        v = asset["version"]
        newer = version_key(v) > version_key(VERSION)
        if newer and action != "check":
            if (not isinstance(asset.get("sha"), str) or not re.fullmatch("sha256:[0-9a-f]{64}", asset["sha"])
                    or type(asset.get("size")) is not int or not 0 < asset["size"] <= MAX_BYTES):
                raise ValueError("GitHub 未提供有效的 SHA-256 或大小，请手动检查发行页")
            folder.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(dir=folder) as stage:
                file = Path(stage) / "download.zip"
                with _open(asset["url"]) as response, file.open("wb") as out:
                    while chunk := response.read(256 * 1024):
                        check()
                        if out.tell() + len(chunk) > asset["size"]:
                            raise ValueError("更新包超出预期大小")
                        out.write(chunk)
                _verify(file, asset)
                extract(file, v, Path(stage) / "app")
                check()
                file.replace(folder / "pending.zip")
                _write(folder / "pending.json", asset)
            message = f"v{v} 已校验，退出工作台后再次启动即可安装"
        else:
            message = f"可更新至 v{v}" if newer else "当前已是最新正式版"
        prefs.update(checked=int(time.time()), message=message, available=v if newer and action == "check" else "")
        _write(settings, prefs)
        return status(base)
    finally:
        _MUTEX.release()


def _swap(base, source, backup):
    app = base / "app"
    app.rename(backup)
    try:
        source.rename(app)
    except Exception:
        backup.rename(app)
        raise


def apply_pending(base):
    """Run under the launcher's per-directory mutex, before Qt or the project are opened."""
    folder = base / ".updates"
    pending = folder / "pending.json"
    trial = folder / "trial.json"
    if not (pending.exists() or trial.exists()):
        return False
    settings = folder / "settings.json"
    prefs = _preferences(settings)
    prefs["available"] = ""
    changed = False
    try:
        if trial.exists():
            name = _read(trial).get("backup", "")
            if not re.fullmatch(r"backup-[0-9]+", name):
                raise ValueError("无效备份")
            _swap(base, folder / name, folder / f"failed-{time.time_ns()}")
            changed = True
            trial.unlink()
            prefs.update(auto=False, message="上次启动未完成，已恢复上一版并关闭自动更新")
        else:
            asset = _read(pending)
            v = asset["version"]
            if version_key(v) <= version_key(VERSION):
                raise ValueError("已安装此版本或更新版本")
            file = folder / "pending.zip"
            _verify(file, asset)
            with tempfile.TemporaryDirectory(dir=folder) as stage:
                source = Path(stage) / "app"
                extract(file, v, source)
                backup = folder / f"backup-{time.time_ns()}"
                _swap(base, source, backup)
                changed = True
                try:
                    _write(trial, {"backup": backup.name})
                except OSError:
                    _swap(base, backup, source)
                    changed = False
                    raise
            prefs.update(message=f"已更新到 v{v}")
        pending.unlink(missing_ok=True)
        (folder / "pending.zip").unlink(missing_ok=True)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
        prefs.update(auto=False, message="安装更新遇到问题，已关闭自动更新。请检查发行页和目录权限。")
        if pending.is_file():
            try:
                pending.replace(folder / "rejected.json")
            except OSError:
                pass
    try:
        _write(settings, prefs)
    except OSError:
        pass
    return changed


def confirm_ready(base):
    try:
        (base / ".updates/trial.json").unlink(missing_ok=True)
    except OSError:
        pass
