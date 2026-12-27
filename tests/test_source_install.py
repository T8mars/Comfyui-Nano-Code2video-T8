"""Keep the two entry points isolated even in one source checkout."""

from nano_film.common import Home


def test_studio_and_node_source_settings_are_independent(tmp_path, monkeypatch):
    monkeypatch.delenv("NANOFILM_HOME", raising=False)
    (tmp_path / "nodes_t8.py").touch()
    assert Home(base=tmp_path).root == tmp_path / "Library"
    (tmp_path / "start.py").touch()
    studio = Home(base=tmp_path)
    node = Home(tmp_path / "Library", base=tmp_path)
    assert studio.root == tmp_path / "StudioLibrary"
    assert node.root == tmp_path / "Library"
    studio.settings_path.write_text('{"cloud_enabled":true}', encoding="utf-8")
    assert Home(base=tmp_path).config["cloud_enabled"] is True
    assert not Home(node.root, base=tmp_path).config.get("cloud_enabled")
    monkeypatch.setenv("NANOFILM_HOME", str(tmp_path / "custom"))
    assert Home(base=tmp_path).root == tmp_path / "custom"
    assert Home(node.root, base=tmp_path).root == node.root
