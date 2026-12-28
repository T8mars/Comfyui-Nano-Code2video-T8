"""Private Windows installation bootstrap. All archives are pinned, including mirrors."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import traceback
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".setup"
PYTHON = "python-3.12.10-embed-amd64.zip"
BLENDER = "blender-4.5.14-windows-x64"
FFMPEG = "ffmpeg-9.1-essentials_build"
TOOLS = {
    "blender": ("blender.exe", BLENDER, "b9533d2397ac1984db4466fb23a7a4649391cca93f6e84209f9bcc60d071c8b9",
                [f"https://{host}/blender/release/Blender4.5/{BLENDER}.zip" for host in
                 ("mirrors.tuna.tsinghua.edu.cn", "mirrors.ocf.berkeley.edu", "ftp.halifax.rwth-aachen.de")]
                + [f"https://download.blender.org/release/Blender4.5/{BLENDER}.zip"]),
    "ffmpeg": ("bin/ffmpeg.exe", FFMPEG, "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
               [f"https://www.gyan.dev/ffmpeg/builds/packages/{FFMPEG}.zip",
                f"https://github.com/GyanD/codexffmpeg/releases/download/9.1/{FFMPEG}.zip"]),
    "llama": ("llama-completion.exe", "", "70a96c31253011ed1950834ecb530e59a69054539a57d09ac87f83ca1ceea9a4",
              ["https://github.com/ggml-org/llama.cpp/releases/download/b13721/llama-b13721-bin-win-cpu-x64.zip"])
}


def log(message):
    with (CACHE / "install.log").open("a", encoding="utf8") as output:
        print(message, file=output)
    if sys.stdout:
        print(message, flush=True)


def verified(file, sha):
    if not file.is_file():
        return False
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == sha


def fetch(urls, sha):
    name = urls[0].split("/")[-1]
    target = CACHE / name
    if verified(target, sha):
        log("已校验 " + name)
        return target
    for url in urls:
        try:
            log("下载 " + url)
            with urllib.request.urlopen(url, timeout=45) as response, target.open("wb") as out:
                if not response.url.startswith("https://"):
                    raise ValueError("需要 HTTPS 连接")
                total = int(response.headers.get("Content-Length", 0)) // 1048576
                count = 0
                while block := response.read(1024 * 1024):
                    out.write(block)
                    count += 1
                    if count % 10 == 0 and sys.stdout:
                        print(f"{name}  {count} / {total or '?'} MB", end="\r", flush=True)
            if verified(target, sha):
                log("校验成功 " + name)
                return target
            log("校验失败 " + name)
        except (OSError, ValueError) as exc:
            log(str(exc))
    raise RuntimeError(f"下载失败。可手动将 {name} 放入 .setup 目录再启动。")


def install():
    tools = ROOT / "tools"
    tools.mkdir(exist_ok=True)
    consumed = []
    for tool, (exe, prefix, sha, urls) in TOOLS.items():
        dest = tools / tool
        if (dest / exe).is_file():
            continue
        archive = fetch(urls, sha)
        log("正在安装 " + tool)
        with tempfile.TemporaryDirectory(dir=CACHE) as work, zipfile.ZipFile(archive) as z:
            source = Path(work) / "extracted"
            z.extractall(source)
            if not (source / prefix / exe).is_file():
                raise ValueError("缺少 " + exe)
            (source / prefix).rename(dest)
        archive.unlink(missing_ok=True)
    # Commit runtime last, so an interrupted first install always retries on next start.
    runtime = ROOT / "runtime"
    if not (runtime / "python.exe").exists():
        with tempfile.TemporaryDirectory(dir=CACHE) as work:
            stage = Path(work) / "runtime"
            with zipfile.ZipFile(CACHE / PYTHON) as z:
                z.extractall(stage)
            (stage / "python312._pth").write_text("python312.zip\n.\nLib\\site-packages\n..\\app\nimport site\n", "ascii")
            packages = stage / "Lib/site-packages"
            for url, sha in json.loads((ROOT / "wheels.json").read_text("utf8")):
                wheel = fetch([url], sha)
                with zipfile.ZipFile(wheel) as z:
                    z.extractall(packages)
                consumed.append(wheel)
            for name in ("PySide6/QtWebEngineProcess.exe", "shiboken6/__init__.py", "numpy/__init__.py", "PIL/Image.py"):
                if not (packages / name).is_file():
                    raise ValueError("缺少 " + name)
            stage.rename(runtime)
    for file in consumed + [CACHE / PYTHON]:
        file.unlink(missing_ok=True)
    log("安装完成。模型可按需另行下载。")


if __name__ == "__main__":
    try:
        install()
    except Exception:
        log(traceback.format_exc())
        sys.exit(1)
