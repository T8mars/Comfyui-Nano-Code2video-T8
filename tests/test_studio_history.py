"""Keep readable history available even if a previous render manifest is broken."""
from pathlib import Path

import pytest

from nano_film.common import Home, read_json, write_json
from studio.service import Studio


@pytest.fixture
def history(tmp_path):
    svc = Studio(Home(tmp_path / "临时工程", tmp_path / "安装"))
    for job in ("keep", "damaged"):
        folder = svc.home.directory("exports") / "project" / job
        folder.mkdir(parents=True)
        image = folder / "still.png"
        image.touch()
        shot = dict(id="S01", frames=[0, 96], length=96, stills=[dict(frame=28, path=str(image))])
        write_json(folder / "render.local.json", dict(
            job=job, project="project", revision=1, state="done", mode="frame", folder=str(folder),
            params=dict(fps=24), shots=[shot]))
    assert len(svc.reports("project")) == 2
    return svc, folder / "render.local.json"


@pytest.mark.parametrize("change", [
    {"frames": None}, {"frames": "08"}, {"frames": [2]}, {"frames": [0, True]},
    {"frames": [0, 97]}, {"frames": [5, 4]}, {"length": "96"},
    {"meta": {"engine": None}}, {"meta": {"warnings": {"count": 1, "first": "text"}}},
    {"passes": [{"index": 96}]}, {"passes": [{"index": 42}, {"index": 0}]},
    {"stills": [{"frame": -1}]}, {"stills": [{"frame": None}]},
])
def test_invalid_shot_does_not_break_the_viewer(history, change):
    svc, broken = history
    doc = read_json(broken)
    doc["shots"][0].update(change)
    write_json(broken, doc)
    assert [r["job"] for r in svc.reports("project")] == ["keep"]
    assert broken.exists()


def test_missing_manifest_during_enumeration(history, monkeypatch):
    svc, broken = history
    original = Path.stat

    def stat(path, *args, **kwargs):
        if path == broken:
            raise FileNotFoundError("The export folder was just moved")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat)
    assert [r["job"] for r in svc.reports("project")] == ["keep"]


def test_partial_and_older_manifests_remain_readable(history):
    svc, path = history
    doc = read_json(path)
    shot = doc["shots"][0]
    del shot["length"]
    shot.update(frames=[25, 32], passes=[dict(index=28)], meta={"warnings": {"first": []}})
    write_json(path, doc)
    assert len(svc.reports("project")) == 2


@pytest.mark.parametrize("change", [
    {"state": None}, {"state": "unknown"}, {"params": {"w": "invalid"}}, {"missing": "bad"},
    {"qc": {"findings": "unreadable"}}, {"shots": []}, {"qc": {"streams": []}},
])
def test_malformed_details_do_not_break_results(history, change):
    svc, path = history
    write_json(path, dict(read_json(path), **change))
    assert [r["job"] for r in svc.reports("project")] == ["keep"]
    assert path.exists()
