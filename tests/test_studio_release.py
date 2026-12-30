"""Portable install / update and storyboard contracts, without Qt, Blender or network."""
from copy import deepcopy
import hashlib
import io
import json
import zipfile

import pytest

from studio import updates as u
from studio.service import Studio
from nano_film.common import Home
from nano_film.project import camera_values
from nano_film.production import validate_request
from nano_film.render import preview_indices, render_key


def test_renamed_installation_and_repository(installation):
    base, calls, release = installation
    assert u.API == "https://api.github.com/repositories/1512768470/releases?per_page=30"
    assert u.RELEASES == "https://github.com/T8mars/Comfyui-Nano-Code2video-T8/releases"
    assert u.LINKS["模型下载"] == "https://huggingface.co/t8star/Nano-Code2video-Comfy"
    assert u.package("1.3.4") == "Nanolize-Studio-T8-v1.3.4-Windows-x64"
    assert u.package("1.3.5") == "Nano-Code2video-Studio-T8-v1.3.5-Windows-x64"
    (base / "Nano-Code2video Studio.exe").rename(base / "Nanolize Studio.exe")
    assert u.status(base)["portable"]
    new = "https://github.com/T8mars/Another-Name/releases"
    release["html_url"] = f"{new}/tag/studio-v9.0.1"
    asset = release["assets"][0]
    asset["browser_download_url"] = f"{new}/download/studio-v9.0.1/" + asset["name"]
    assert u.latest()["url"] == asset["browser_download_url"]
    assert calls == [u.API]


@pytest.mark.parametrize("bad", [
    "https://github.com/another-owner/Another-Name/releases/tag/studio-v9.0.1",
    "https://github.com/T8mars/Another-Name/releases/tag/studio-v9.0.2",
    "https://github.com/T8mars/../releases/tag/studio-v9.0.1",
    "https://example.org/T8mars/Another-Name/releases/tag/studio-v9.0.1",
    "https://github.com/T8mars/Another-Name/releases/tag/studio-v9.0.1?extra",
])
def test_reject_conflicting_release_pages(installation, bad):
    base, calls, release = installation
    release["html_url"] = bad
    with pytest.raises(ValueError):
        u.request(base, "download")
    assert calls == [u.API]
    assert not (base / ".updates/pending.json").exists()


def test_shot_only_and_all_five_moves(tmp_path):
    desk = Studio(Home(tmp_path / "library", tmp_path / "app-root"))
    p = desk.boot()["project"]
    sid = p["shots"][1]["id"]
    ref = dict(project=p["id"], revision=p["revision"])
    first, middle, last, keys = [set() for _ in range(4)]
    for move in ("zoom", "dolly", "pull", "orbit", "still"):
        q = desk.operate("move", dict(**ref, sid=sid, move=move))
        assert q["shots"][0] == p["shots"][0]
        req = dict(mode="boards", ids=[sid], quality="draft", device="CPU")
        cut, params = validate_request(desk.home, q, **req)
        shot, = cut["shots"]
        assert shot["id"] == sid
        keys.add(render_key(cut, shot, params, "test"))
        for points, frame in zip((first, middle, last), preview_indices(shot), strict=True):
            points.add(tuple(camera_values(shot, frame)["values"].values()))
    assert [len(x) for x in (first, middle, last, keys)] == [1, 5, 5, 5]
    for ids in ([sid], None):
        job = desk.enqueue(dict(**ref, mode="boards", ids=ids, quality="draft"))
        assert job["options"]["ids"] == ids
        desk.release(job["id"])


def package_data(v="9.0.1", bad=""):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as out:
        for name in ("start.py", "studio/main.py", "studio/updates.py", "studio/app.js", "studio/index.html",
                     "studio/__init__.py", "nano_film/__init__.py", *([bad] if bad else [])):
            out.writestr(f"{u.package(v)}/app/{name}", f'VERSION = "{v}"')
        out.writestr(f"{u.package(v)}/Library/test.txt", "do not install")
    return buffer.getvalue()


@pytest.fixture
def installation(tmp_path, monkeypatch):
    base = tmp_path / "中文 安装"
    (base / "app/studio").mkdir(parents=True)
    (base / "app/studio/updates.py").write_text("previous")
    (base / "Nano-Code2video Studio.exe").touch()
    for directory in ("Library", "tools", "models", "runtime"):
        (base / directory).mkdir()
        (base / directory / "test.txt").write_text("preserve")
    body = package_data()
    version = "9.0.1"
    url = f"{u.RELEASES}/download/studio-v{version}/{u.package(version)}.zip"
    release = dict(tag_name="studio-v" + version, assets=[dict(name=url.split("/")[-1], browser_download_url=url,
                   size=len(body), digest="sha256:" + hashlib.sha256(body).hexdigest())])
    calls = []
    def get(target):
        calls.append(target)
        if target == u.API:
            return io.BytesIO(json.dumps([dict(tag_name="v10.1.0"), dict(tag_name="studio-v12.0.0", prerelease=True),
                                          release]).encode())
        assert target == url
        return io.BytesIO(body)
    monkeypatch.setattr(u, "_open", get)
    return base, calls, release


def test_automatic_update_and_recovery(installation):
    base, calls, _ = installation
    assert not u.request(base, "auto")["auto"] and not calls
    u.request(base, "enable")
    assert u.request(base, "auto")["pending"] == "9.0.1"
    assert u.apply_pending(base)
    assert "9.0.1" in (base / "app/studio/updates.py").read_text()
    assert u.apply_pending(base)  # previous startup never reported a painted editor
    assert (base / "app/studio/updates.py").read_text() == "previous"
    assert not u.status(base)["auto"]
    for directory in ("Library", "tools", "models", "runtime"):
        assert (base / directory / "test.txt").read_text() == "preserve"


def test_manual_update_cancel_and_confirm(installation):
    base, calls, _ = installation
    assert u.request(base, "check")["available"] == "9.0.1"
    assert calls == [u.API]
    u.request(base, "download")
    u.request(base, "cancel")
    assert not u.apply_pending(base)
    u.request(base, "download")
    assert u.apply_pending(base)
    u.confirm_ready(base)
    assert not u.apply_pending(base)
    assert "9.0.1" in (base / "app/studio/updates.py").read_text()


def test_fail_closed(installation):
    base, _, release = installation
    asset = release["assets"][0]
    official = deepcopy(asset)
    asset["browser_download_url"] = "https://example.org/file"
    with pytest.raises(ValueError):
        u.request(base, "download")
    asset.update(official, digest="sha256:" + "0" * 64)
    with pytest.raises(ValueError):
        u.request(base, "download")
    asset.update(official)
    u.request(base, "download")
    (base / ".updates/pending.zip").write_bytes(b"broken")
    assert not u.apply_pending(base)
    assert (base / "app/studio/updates.py").read_text() == "previous"
    with pytest.raises(ValueError):
        u.extract(io.BytesIO(package_data(bad="../Library/test.py")), "9.0.1", base / "work")
    assert not (base / "Library/test.py").exists()
