"""Data retention and malformed-file checks on isolated copies."""

import json
from copy import deepcopy
from pathlib import Path
import pytest
from nano_film.assets import Catalog
from nano_film.common import Home, FilmError, read_json, write_json
from nano_film.project import ProjectStore, template
from studio.service import Studio


def test_damaged_current_restore_latest_intact_copy(tmp_path):
    h = Home(tmp_path)
    app = Studio(h)
    initial = app.boot()
    assert initial["recoverable"] == []
    p = initial["project"]
    p["name"] = "昨天的版本"
    p = app.db.save(p)
    pid = p["id"]
    p["name"] = "今天的版本"
    p = app.db.save(p)
    folder = app.db.path(pid)
    assert app.db.recoverable() == []
    for entry in [folder / "project.json", folder / "history/v000003.json"]:
        entry.write_text('{"bad"', encoding="utf8")
    app = Studio(Home(tmp_path))
    boot = app.boot()
    assert len(boot["recoverable"]) == 1
    assert boot["recoverable"][0]["revision"] == 2
    repaired = app.operate("recover", dict(project=pid, revision=2))["project"]
    assert repaired["id"] != pid and repaired["revision"] == 1
    assert repaired["name"].startswith("昨天的版本")
    assert repaired["shots"] == p["shots"]
    assert (folder / "project.json").read_text("utf8") == '{"bad"'
    assert len(app.history(pid)) == 2


@pytest.mark.parametrize(
    "bad", ["{", "[]", '{"cloud_enabled":1}', '{"models":false}', '{"cloud_enabled":true,"cloud_budget":-50}']
)
def test_bad_config_starts_offline_until_save(tmp_path, bad):
    f = tmp_path / "settings.local.json"
    f.write_text(bad, encoding="utf8")
    h = Home(tmp_path)
    app = Studio(h)
    result = app.boot()
    assert result["config"]["warning"]
    assert not h.config.get("cloud_enabled")
    assert f.read_text("utf8") == bad
    h.settings({"models": [str(tmp_path)]})
    assert not Home(tmp_path).config_issue
    assert next(tmp_path.glob("settings-original-*.bak")).read_text("utf8") == bad
    assert not read_json(f).get("cloud_enabled")


def test_recover_managed_assets_without_index(tmp_path):
    h = Home(tmp_path)
    cat = Catalog(h)
    p = cat.unpack(Path(__file__).resolve().parents[1] / "sample/AURA.nfilm")
    assert len(p["assets"]) == 3
    cat.map.write_text("bad", encoding="utf8")
    assert not cat.missing(p)
    aid = next(iter(p["assets"]))
    cat.record(p["assets"][aid]["sha"], cat.resolve(p, aid))
    assert next(cat.root.glob("locations-original-*.bak")).read_text("utf8") == "bad"
    assert not cat.missing(p)


def test_wrong_history_id_never_loaded(tmp_path):
    db = ProjectStore(Home(tmp_path))
    p = db.save(template())
    write_json(db.path(p["id"]) / "history/v000099.json", p)
    with pytest.raises(FilmError):
        db.load(p["id"], 99)


def test_invalid_last_asset_never_rebinds_earlier_items(tmp_path):
    import zipfile
    from PIL import Image

    cat = Catalog(Home(tmp_path / "src"))
    p = template()
    for i in range(3):
        path = tmp_path / f"{i}.png"
        Image.new("RGB", (16, 16), (10, 2, i)).save(path)
        cat.import_file(p, path)
    pack = cat.pack(p, tmp_path / "valid.nfilm")
    dest = Catalog(Home(tmp_path / "dest"))
    dest.record("a" * 64, tmp_path / "sentinel.png")
    original = dest.map.read_bytes()
    bad = tmp_path / "bad.nfilm"
    with zipfile.ZipFile(pack) as z, zipfile.ZipFile(bad, "w") as out:
        for name in z.namelist():
            out.writestr(name, z.read(name if name != z.namelist()[-1] else z.namelist()[1]))
    with pytest.raises(FilmError, match="损坏"):
        dest.unpack(bad)
    assert dest.map.read_bytes() == original and not (dest.root / "media").exists()


def test_source_changes_during_pack_preserves_target(tmp_path, monkeypatch):
    from PIL import Image

    cat = Catalog(Home(tmp_path / "root"))
    path = tmp_path / "first.png"
    Image.new("RGB", (12, 12), "red").save(path)
    p = template()
    cat.import_file(p, path)
    target = cat.pack(p, tmp_path / "good.nfilm")
    before = target.read_bytes()
    resolve = cat.resolve

    def race(p, aid):
        source = resolve(p, aid)
        Image.new("RGB", (12, 12), "blue").save(source)
        return source

    monkeypatch.setattr(cat, "resolve", race)
    with pytest.raises(FilmError, match="有变化"):
        cat.pack(p, target)
    assert target.read_bytes() == before and not list(tmp_path.glob("*.part"))


def test_failed_storage_does_not_leave_logical_asset(tmp_path, monkeypatch):
    from PIL import Image

    cat = Catalog(Home(tmp_path / "root"))
    path = tmp_path / "first.png"
    Image.new("RGB", (12, 12), "red").save(path)
    p = template()

    def fail(*args):
        raise OSError("disk error")

    monkeypatch.setattr(cat, "record", fail)
    with pytest.raises(OSError):
        cat.import_file(p, path)
    assert not p["assets"]
