"""Frame windows in projects, patches and historical revisions."""

from copy import deepcopy
import pytest
from nano_film.common import Home, FilmError
from nano_film.project import template, validate, protect, patch_sheet, source_range, conform_fps, retime
from nano_film.assets import Catalog
from nano_film.media import selected_time
from nano_film.render import render_key, options
from studio.service import compatible_report


@pytest.fixture
def project(tmp_path):
    h = Home(tmp_path / "data", base=tmp_path)
    p = template()
    for z in ("a", "b"):
        path = tmp_path / (z + ".mp4")
        path.write_bytes(b"\0\0\0\x20ftypisom" + z.encode() * 50)
        Catalog(h).import_file(p, path)
    p["shots"][1].update(replacement=next(iter(p["assets"])), source_in=0.25, source_out=1.125)
    return h, validate(p)


@pytest.mark.parametrize(
    "i,j",
    [
        (0, -1),
        (0.1234, 0.12),
        (-0.001, 0),
        (1, 1),
        (True, 0),
        (None, 1),
        ("0", 1),
        (0, False),
        (float("nan"), 0),
        (0, float("inf")),
        (86401, 0),
    ],
)
def test_reject_invalid_ranges(project, i, j):
    h, p = project
    with pytest.raises(FilmError):
        patch_sheet(p, [{"id": "S02", "set": dict(source_in=i, source_out=j)}])
    assert source_range(p["shots"][1]) == (0.25, 1.125)


def test_requires_video(project):
    h, p = project
    with pytest.raises(FilmError, match="替换视频"):
        patch_sheet(p, [{"id": "S01", "set": dict(source_in=0.1)}])


def test_range_change_costs_no_3d_render_and_lock_is_enforced(project):
    h, p = project
    params = options(h, p)
    old = p["shots"][1]
    op = [{"id": "S02", "set": {"source_out": 1.8}}]
    q, d = patch_sheet(p, op)
    assert d[0]["render_frames"] == 0
    assert render_key(p, old, params, "blender") == render_key(q, q["shots"][1], params, "blender")
    assert q["takes"]["S02"][-1]["shot"] == old
    assert not compatible_report(q)
    old["locks"] = ["source"]
    with pytest.raises(FilmError, match="锁定"):
        patch_sheet(p, op)


def test_source_seconds_survive_retime_and_reopen(project, tmp_path):
    h, p = project
    a = conform_fps(p, 60)
    retime(a["shots"][1], 100)
    pack = tmp_path / "入点 100%.nfilm"
    Catalog(h).pack(a, pack)
    verify = Catalog(Home(tmp_path / "other")).unpack(pack)
    assert source_range(verify["shots"][1]) == (0.25, 1.125)


def test_replacement_clears_old_ranges_on_change(project):
    h, p = project
    new = list(p["assets"])[1]
    for fields, expected in [
        (dict(replacement=""), (0, 0)),
        (dict(replacement=new), (0, 0)),
        (dict(replacement=new, source_in=0.4), (0.4, 0)),
        (dict(replacement=new, source_out=0.09), (0, 0.09)),
    ]:
        q, d = patch_sheet(p, [dict(id="S02", set=fields)])
        assert source_range(q["shots"][1]) == expected
        assert source_range(q["takes"]["S02"][-1]["shot"]) == (0.25, 1.125)
        assert set(d[0]["fields"]) == {"replacement", "source_in", "source_out"}


def test_source_extent_checks(project):
    h, p = project
    s = p["shots"][1]
    assert selected_time(s, dict(width=640, duration=1.12499)) == (0.25, 1.12499)
    for n in (1.1, 0.2, 0.25, 0, float("nan")):
        with pytest.raises(FilmError):
            selected_time(s, dict(width=640, duration=n))
    s["source_out"] = 0
    assert selected_time(s, dict(width=1920, duration=10)) == (0.25, 10)


@pytest.mark.parametrize("v", [-1, 26, True, None, "15", float("inf")])
def test_floor_range_invalid(project, v):
    _, p = project
    p["scene"]["glb_floor_percent"] = v
    with pytest.raises(FilmError):
        validate(p)


def test_floor_requires_model_and_respects_lock(project):
    h, p = project
    q = deepcopy(p)
    q["scene"]["glb_floor_percent"] = 5
    with pytest.raises(FilmError, match="GLB"):
        validate(q)
    p["locks"] = ["scene"]
    with pytest.raises(FilmError, match="锁定"):
        protect(p, q)
    assert not compatible_report(q)
    assert render_key(q, q["shots"][0], options(h, q), "v") != render_key(
        p, p["shots"][0], options(h, p), "v"
    )
