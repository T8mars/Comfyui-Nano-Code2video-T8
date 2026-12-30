"""CPU-only fault injection for the Windows bootstrap and Studio's application updates."""

from io import BytesIO
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import zipfile

import pytest

from studio import updates as u


def zipped(mapping):
    data = BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for key, value in mapping.items():
            z.writestr(key, value)
    return data.getvalue()


@pytest.fixture
def portable(tmp_path):
    root = tmp_path / "Studio 安装"
    (root / "app/studio").mkdir(parents=True)
    (root / "app/studio/updates.py").write_text("previous")
    (root / "Nano-Code2video Studio.exe").touch()
    (root / ".updates").mkdir()
    return root


def next_package(overrides=None):
    version = "99.1.2"
    members = {"start.py": "pass", "studio/main.py": "pass", "studio/updates.py": "pass",
               "studio/app.js": "", "studio/index.html": '<script src="app.js"></script>',
               "studio/__init__.py": f'VERSION = "{version}"', "nano_film/__init__.py": ""}
    members.update(overrides or {})
    data = zipped({f"{u.package(version)}/app/{key}": value for key, value in members.items()})
    asset = dict(version=version, size=len(data), sha="sha256:" + hashlib.sha256(data).hexdigest(),
                 url=u.RELEASES + f"/download/studio-v{version}/{u.package(version)}.zip")
    return data, asset


def test_manual_check_does_not_postpone_automatic_download(portable, monkeypatch):
    data, asset = next_package()
    monkeypatch.setattr(u, "latest", lambda: asset)
    monkeypatch.setattr(u, "_open", lambda url: BytesIO(data))
    assert u.request(portable, "check")["available"] == asset["version"]
    assert u.request(portable, "enable").get("available") == asset["version"]
    assert u.request(portable, "auto")["pending"] == asset["version"]
    assert u.apply_pending(portable)
    u.confirm_ready(portable)
    assert not u.status(portable).get("available")


@pytest.mark.parametrize("value", ["today", None, [], {}, 10**18])
def test_damaged_clock_field_cannot_block_future_updates(portable, value, monkeypatch):
    u._write(portable / ".updates/settings.json", dict(checked=value, auto=True))
    called = []
    def fake_latest():
        called.append(True)
        return dict(version=u.VERSION)
    monkeypatch.setattr(u, "latest", fake_latest)
    u.request(portable, "auto")
    assert called == [True]


@pytest.mark.parametrize("bad", [
    {"studio/main.py": "if True:"},
    {"studio/index.html": '<script src="missing.js"></script>'},
    {"studio/index.html": '<link rel="stylesheet" href="missing.css">'},
    {"studio/updates.py": "broken("},
])
def test_incomplete_application_cannot_replace_working_files(portable, bad):
    data, asset = next_package(bad)
    folder = portable / ".updates"
    u._write(folder / "pending.json", asset)
    (folder / "pending.zip").write_bytes(data)
    assert not u.apply_pending(portable)
    assert (portable / "app/studio/updates.py").read_text() == "previous"
    assert (folder / "rejected.json").is_file()


def test_restore_on_rename_failure(tmp_path, monkeypatch):
    app = tmp_path / "app"
    app.mkdir()
    (app / "keep").touch()
    work = tmp_path / "staged"
    work.mkdir()
    original = Path.rename
    def fail_new(self, target):
        if self == work:
            raise PermissionError("deliberately held file")
        return original(self, target)
    monkeypatch.setattr(Path, "rename", fail_new)
    with pytest.raises(PermissionError):
        u._swap(tmp_path, work, tmp_path / "backup")
    assert (app / "keep").exists()


@pytest.fixture
def setup(portable, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts/setup_runtime.py"
    spec = importlib.util.spec_from_file_location("maintenance_fixture", path)
    bootstrap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bootstrap)
    cache = portable / ".setup"
    cache.mkdir()
    monkeypatch.setattr(bootstrap, "ROOT", portable)
    monkeypatch.setattr(bootstrap, "CACHE", cache)
    tools = {"ffmpeg": ("bin/ffmpeg.exe", "archive", "", ["https://example.invalid/tools.zip"])}
    monkeypatch.setattr(bootstrap, "TOOLS", tools)
    (portable / "wheels.json").write_text(json.dumps([["https://example.invalid/site.whl", ""]]))
    (cache / bootstrap.PYTHON).write_bytes(zipped({f: "new" for f in bootstrap.RUNTIME_FILES
                                                   if "/" not in f and f != "python312._pth"}))
    (cache / "tools.zip").write_bytes(zipped({"archive/bin/ffmpeg.exe": "new", "archive/bin/ffprobe.exe": "new"}))
    (cache / "site.whl").write_bytes(zipped({f.removeprefix("Lib/site-packages/"): "new"
                                             for f in bootstrap.RUNTIME_FILES if f.startswith("Lib/")}))
    monkeypatch.setattr(bootstrap, "fetch", lambda urls, sha: cache / urls[0].split("/")[-1])
    return bootstrap


@pytest.mark.parametrize("partial", ["empty_folder", "missing_probe", "missing_python", "missing_qt"])
def test_first_install_retries_incomplete_folders(setup, partial):
    base = setup.ROOT
    if partial == "empty_folder":
        (base / "tools/ffmpeg").mkdir(parents=True)
    elif partial == "missing_probe":
        (base / "tools/ffmpeg/bin").mkdir(parents=True)
        (base / "tools/ffmpeg/bin/ffmpeg.exe").write_text("old")
    else:
        (base / "runtime").mkdir()
        (base / "runtime/old-note.txt").write_text("keep")
        if partial == "missing_qt":
            (base / "runtime/python.exe").write_text("old")
    setup.install()
    assert (base / "tools/ffmpeg/bin/ffprobe.exe").read_text() == "new"
    assert (base / "runtime/Lib/site-packages/PySide6/QtWebEngineProcess.exe").is_file()
    assert (base / "runtime/python.exe").read_text() == "new"
    if partial.startswith("missing_") and partial != "missing_probe":
        notes = [f.read_text() for f in base.rglob("old-note.txt")]
        assert notes == ["keep"]


def test_bad_package_preserves_existing_runtime(setup):
    current = setup.ROOT / "runtime"
    current.mkdir()
    (current / "not-mine").write_text("keep")
    (setup.CACHE / "site.whl").write_bytes(zipped({"PIL/Image.py": "missing dependencies"}))
    with pytest.raises(ValueError):
        setup.install()
    assert (current / "not-mine").read_text() == "keep"
    assert not (current / "python.exe").exists()


def test_bootstrap_and_launcher_check_the_same_files():
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    launcher = (scripts / "Launcher.cs").read_text("utf8")
    spec = importlib.util.spec_from_file_location("checks", scripts / "setup_runtime.py")
    bootstrap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bootstrap)
    runtime = launcher.split("bool RuntimeReady()", 1)[1].split("}", 1)[0]
    tools = launcher.split("bool ToolsReady()", 1)[1].split("}", 1)[0]
    assert set(re.findall(r'"([^"]+)"', runtime)) == {"runtime", *bootstrap.RUNTIME_FILES}
    expected = {f"tools/{name}/{file}" for name, (exe, *_) in bootstrap.TOOLS.items()
                for file in (exe, *bootstrap.TOOL_DEPENDENCIES[name])}
    assert set(re.findall(r'"([^"]+)"', tools)) == expected


def test_windows_scripts_are_safe_under_legacy_console_encodings():
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    for name in ("Launch.cmd", "Stop.cmd", "Diagnose.cmd", "Repair.cmd"):
        assert (scripts / name).read_bytes().isascii()
    repair = (scripts / "Repair.cmd").read_text("ascii")
    assert "choice.exe" in repair and "--install-only" in repair
    assert "请先退出工作台" in (scripts / "repair.txt").read_text("utf8")
    assert "docs/repair.txt" in (scripts / "build_windows.py").read_text("utf8")


@pytest.mark.parametrize("missing", [
    "PySide6/plugins/platforms/qwindows.dll", "PySide6/Qt6WebEngineCore.dll",
    "PySide6/resources/icudtl.dat", "shiboken6/Shiboken.pyd",
])
def test_repair_partially_present_runtime_and_truncated_tool(setup, missing):
    base = setup.ROOT
    for name in setup.RUNTIME_FILES:
        path = base / "runtime" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if name != "Lib/site-packages/" + missing:
            path.write_text("old")
    tools = base / "tools/ffmpeg/bin"
    tools.mkdir(parents=True)
    (tools / "ffmpeg.exe").write_text("old")
    (tools / "ffprobe.exe").touch()
    setup.install()
    assert (base / "runtime/Lib/site-packages" / missing).read_text() == "new"
    assert (tools / "ffprobe.exe").read_text() == "new"


def test_removing_pinned_model_directory_cannot_silently_break_inference(tmp_path):
    from nano_film.common import Home, FilmError
    from nano_film.director import model_path
    from studio.service import Studio
    desk = Studio(Home(tmp_path / "library", tmp_path / "app"))
    folder = tmp_path / "external"
    folder.mkdir()
    model = folder / "编辑用.gguf"
    model.write_bytes(b"GGUF-local-test")
    desk.allow(folder)
    data = {"models": [str(folder)], "local_gguf": str(model)}
    desk.configure({"values": data})
    before = desk.home.settings_path.read_bytes()
    with pytest.raises(FilmError, match="已移除固定 GGUF 所在目录"):
        desk.configure({"values": {**data, "models": []}})
    assert before == desk.home.settings_path.read_bytes()
    assert model_path(desk.home) == model
    desk.configure({"values": {"models": [], "local_gguf": ""}})
    assert not desk.home.config.get("local_gguf_id")
    assert model.is_file()
