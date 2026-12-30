"""Local input resolution, portable project bundles and ComfyUI download metadata."""

import importlib.util
import json
from pathlib import Path
import sys

import pytest

# Import this checkout as a custom node. The entry point must stay independent of torch and Studio.
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("_nano_upload_tests", ROOT / "__init__.py")
extension = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = extension
spec.loader.exec_module(extension)
from _nano_upload_tests import node_files as nf
from _nano_upload_tests.nano_film.assets import Catalog
from _nano_upload_tests.nano_film.common import FilmError, Home, file_sha
from _nano_upload_tests.nano_film.project import template


@pytest.fixture
def storage(tmp_path):
    base = tmp_path / "input"
    uploads = base / nf.UPLOAD_FOLDER
    uploads.mkdir(parents=True)
    h = Home(tmp_path / "work", base=tmp_path, extra_assets=[base])
    return h, nf.InputFiles(h, base), uploads


def test_browser_controls_in_package():
    script = ROOT / extension.WEB_DIRECTORY / "nano_upload.js"
    assert script.is_file()
    text = script.read_text("utf8")
    for name in ("T8NanoProject", "T8NanoImport", "T8NanoScene", "T8NanoExport"):
        assert name in text
    assert "/upload/image" in text and "api.fetchApi" in text and "overwrite" not in text


def test_uploaded_bundle_with_media(storage):
    h, picker, folder = storage
    p = template(name="我的上传工程", fps=30, width=720, height=1280)
    original = folder.parent / "reference.hdr"
    original.write_bytes(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 1 +X 1\n\x80\x80\x80\x81")
    src = Catalog(Home(h.root.parent / "sender"))
    p["scene"]["env"] = src.import_file(p, original, "env")
    dest = folder / "中文 工程 (1).nfilm"
    src.pack(p, dest)
    original.unlink()
    choice = "上传/" + dest.name
    assert picker.options(nf.PROJECT_FILES) == [choice]
    assert picker.check((choice, nf.PROJECT_FILES)) is True
    assert picker.fingerprint(choice, nf.PROJECT_FILES) == file_sha(dest)
    imported = picker.project(h, choice)
    assert imported["id"] != p["id"]
    for key in ("name", "fps", "width", "height", "shots", "assets", "scene"):
        assert imported[key] == p[key]
    asset = imported["scene"]["env"]
    assert file_sha(Catalog(h).resolve(imported, asset)) == p["assets"][asset]["sha"]


def test_json_upload_legacy_selections_and_flattened_host(storage):
    h, picker, folder = storage
    project = template(name="云端工程")
    path = folder / "TEST.JSON"
    path.write_text(json.dumps(project), "utf-8-sig")
    legacy = folder.parent / "old.json"
    legacy.write_bytes(path.read_bytes())
    assert picker.project(h, "上传/TEST.JSON")["name"] == "云端工程"
    assert picker.project(h, "1/old.json")["shots"] == project["shots"]
    assert picker.project(h, "input/old.json")["name"] == "云端工程"
    assert picker.project(h, "1/Nano-Code2video/TEST.JSON")["width"] == 1280
    assert picker.options(nf.PROJECT_FILES) == ["上传/TEST.JSON", "1/old.json"]
    before = picker.fingerprint("上传/TEST.JSON", nf.PROJECT_FILES)
    path.write_text(json.dumps(template(name="新内容")), "utf8")
    assert picker.fingerprint("上传/TEST.JSON", nf.PROJECT_FILES) != before
    path.unlink()
    assert "重新上传" in picker.check(("上传/TEST.JSON", nf.PROJECT_FILES))


@pytest.mark.parametrize("name", [
    "0/a.nfilm", "100/a.json", "1//outside.json", "1/../outside.json", "input/../outside.json",
    "input/C:/temp/a.nfilm", "1/./a.json", "上传/../a.json", "上传/a.json.exe", "上传/a.glb",
    "上传/a.hdr", "上传/\0.json", "上传/..\\a.nfilm", "other/invalid.json", "上传/", "",
])
def test_invalid_reference_is_never_read(storage, name):
    h, picker, folder = storage
    (folder.parent.parent / "outside.json").write_text("{}", "utf8")
    (folder.parent / "a.json").write_text("{}", "utf8")
    for n in ("a.json.exe", "a.glb", "a.hdr"):
        (folder / n).write_bytes(b"opaque")
    with pytest.raises(FilmError):
        picker.resolve(name, nf.PROJECT_FILES)
    assert picker.check((name, nf.PROJECT_FILES)) is not True


def test_limit_is_for_dropdown_only(storage, monkeypatch):
    _, picker, folder = storage
    monkeypatch.setattr(nf, "MAX_OPTIONS", 1)
    for i in range(3):
        (folder.parent / f"{i}.nfilm").write_bytes(b"old")
    (folder / "new.nfilm").write_bytes(b"new")
    assert picker.options(nf.PROJECT_FILES) == ["上传/new.nfilm"]
    assert picker.resolve("1/2.nfilm", nf.PROJECT_FILES).read_bytes() == b"old"
    (folder / "studio.GLB").write_bytes(b"model")
    (folder / "studio.EXR").write_bytes(b"light")
    assert picker.options(nf.GLB_FILES) == ["上传/studio.GLB"]
    assert picker.options(nf.LIGHTS) == ["上传/studio.EXR"]


@pytest.mark.parametrize(("name", "data"), [
    ("bad.nfilm", b"PK\x03\x04"), ("not-a-project.json", b'{"nodes":[]}'),
    ("empty.json", b""), ("incomplete.json", b'{"schema":1}'), ("truncated.json", b'{'),
])
def test_bad_upload_has_readable_error(storage, name, data):
    h, picker, folder = storage
    (folder / name).write_bytes(data)
    with pytest.raises(FilmError, match="工程|上传"):
        picker.project(h, "上传/" + name)


def test_too_large_json_is_rejected_before_read(storage, monkeypatch):
    _, picker, folder = storage
    monkeypatch.setattr(nf, "JSON_LIMIT", 9)
    (folder / "huge.json").write_bytes(b"0123456789")
    assert "超过" in picker.check(("上传/huge.json", nf.PROJECT_FILES))


def test_export_only_lists_files_under_host_output(tmp_path):
    out = tmp_path / "output"
    folder = out / "Nano-Code2video" / "新工程"
    folder.mkdir(parents=True)
    project = folder / "final.nfilm"
    project.write_bytes(b"project")
    assert nf.download_ui(project, out)["nano_files"] == [
        {"subfolder": "Nano-Code2video/新工程", "filename": "final.nfilm"}
    ]
    for n in ("S01.blend", "S02.glb", "material.json", "cache.log"):
        (folder / n).write_bytes(b"output")
    assert [v["filename"] for v in nf.download_ui(folder, out)["nano_files"]] == ["S01.blend", "S02.glb"]
    outside = tmp_path / "private.json"
    outside.write_bytes(b"private")
    assert "nano_files" not in nf.download_ui(outside, out)
    assert "nano_files" not in nf.download_ui(folder / "missing.nfilm", out)
    assert "nano_files" not in nf.download_ui(folder / "cache.log", out)
