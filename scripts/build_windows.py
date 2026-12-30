"""Build the public Studio application ZIP from this checkout on Windows x64."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(ROOT))
from studio import VERSION
from studio.updates import package


def launcher(path):
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([
        str(csc), "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/codepage:65001",
        "/win32icon:" + str(SCRIPTS / "brand.ico"), "/out:" + str(path),
        "/reference:System.IO.Compression.dll", "/reference:System.IO.Compression.FileSystem.dll",
        "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
        str(SCRIPTS / "Launcher.cs")
    ], check=True)


def entries(exe):
    files = {
        "Nano-Code2video Studio.exe": exe,
        "README.md": SCRIPTS / "README.windows.md",
        "启动工作台.cmd": SCRIPTS / "Launch.cmd",
        "一键启动.bat": SCRIPTS / "Launch.cmd",
        "终止工作台.cmd": SCRIPTS / "Stop.cmd",
        "修复环境.cmd": SCRIPTS / "Repair.cmd",
        "docs/repair.txt": SCRIPTS / "repair.txt",
        "docs/source/Launcher.cs": SCRIPTS / "Launcher.cs",
    }
    for name in ("Diagnose.cmd", "setup_runtime.py", "wheels.json"):
        files[name] = SCRIPTS / name
    for name in ("LICENSE", "THIRD_PARTY.md", "sample/AURA.nfilm", "docs/handbook.html", "docs/Studio.md",
                 "docs/Agents.md", "docs/ComfyUI.md", "docs/Cloud.md", "docs/Paths.md"):
        files[name] = ROOT / name
    for name in ("agent.py", "start.py"):
        files["app/" + name] = ROOT / name
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "nano_film", "studio", "example_workflows",
                                      "examples/api", "docs/showcase"], cwd=ROOT).decode("utf8").split("\0")
    for path in filter(None, tracked):
        if re.fullmatch(r"(?:nano_film|studio)/[\w.-]+\.(?:py|js|css|html|svg)|studio/media/[\w.-]+\.(?:webp|webm|json|jpg)", path):
            files["app/" + path] = ROOT / path
        elif re.fullmatch(r"(?:example_workflows|examples/api)/[\w.-]+\.json", path):
            files[path] = ROOT / path
        elif re.fullmatch(r"docs/showcase/[\w.-]+\.(?:gif|png|mp4|srt|nfilm)", path):
            files[path] = ROOT / path
    return files


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    name = package(VERSION)
    archive = output / (name + ".zip")
    with tempfile.TemporaryDirectory(dir=output) as stage:
        exe = Path(stage) / "Nano-Code2video Studio.exe"
        launcher(exe)
        files = entries(exe)
        assert {"app/studio/updates.py", "app/studio/startup.py", "app/studio/dispatch.py", "app/studio/jobs.py",
                "app/studio/motion.py", "app/studio/live_assets.py", "app/studio/live.js",
                "app/studio/live_scene.js", "app/studio/live_raster.js",
                "app/studio/media/aura.webm",
                "app/nano_film/production.py", "app/studio/index.html"} <= files.keys()
        manifest = []
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for rel, src in sorted(files.items()):
                if src.is_symlink() or not src.resolve().is_relative_to(ROOT) and src != exe:
                    raise ValueError(rel)
                data = src.read_bytes()
                if rel == "docs/handbook.html":
                    data = data.replace(b'"../studio/media/', b'"../app/studio/media/')
                ext = Path(rel).suffix.lower()
                if ext in (".cmd", ".bat"):
                    data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                if ext not in (".webp", ".webm", ".exe", ".nfilm", ".jpg", ".png", ".gif", ".mp4"):
                    if re.search(rb"(?i)\bsk-[a-z0-9_-]{16,}|[a-z]:[/\\](?:nanolize|nano-code2video(?:-t8)?|users|codex-record)[/\\]|x-amz-signature=.{10,}", data):
                        raise ValueError("Sensitive file: " + rel)
                manifest.append(hashlib.sha256(data).hexdigest() + "  " + rel + "\n")
                z.writestr(name + "/" + rel, data)
            z.writestr(name + "/SHA256SUMS.txt", "".join(manifest).encode("utf8"))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(checksum + "  " + archive.name + "\n", "ascii")
    print(archive, len(files) + 1, archive.stat().st_size, checksum)


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist")
