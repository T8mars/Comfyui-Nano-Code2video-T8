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
    (base / "Nanolize Studio.exe").touch()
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
