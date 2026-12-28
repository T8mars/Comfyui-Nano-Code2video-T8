"""Camera presets use the same physical limits in the editor, prompt rules and node."""
import pytest

from nano_film.common import FilmError
from nano_film.director import camera_inputs, move_fields, suggest
from nano_film.project import make_shot, patch_sheet, template


@pytest.mark.parametrize("distance", [0.06, 0.2, 0.3, 0.5, 9.7])
def test_close_dolly_does_not_reverse(distance):
    s = make_shot(distance=distance)
    fields = move_fields(s, "dolly")
    assert 0.05 <= fields["end_distance"] < s["distance"]


@pytest.mark.parametrize("move,field,value", [
    ("dolly", "distance", 0.05), ("pull", "distance", 500), ("zoom", "lens", 400),
])
def test_limit_is_explicit(move, field, value):
    with pytest.raises(FilmError, match="起始"):
        move_fields(make_shot(**{field: value}), move)


@pytest.mark.parametrize("lens,expected", [(50, 67.5), (320, 400), (380, 400)])
def test_numeric_zoom_does_not_turn_into_a_fixed_lens(lens, expected):
    p = template()
    p["shots"][0].update(lens=400, end_lens=400)
    proposal = suggest(None, p, f"变焦 {lens}mm", ids=["S01"])
    change = proposal["changes"][0]["set"]
    assert (change["lens"], change["end_lens"]) == (lens, expected)
    assert p["shots"][0]["lens"] == 400


@pytest.mark.parametrize("lens,expected", [(50, 67.5), (320, 400), (380, 400)])
def test_camera_node_explicit_lens(lens, expected):
    p = template()
    p["shots"][0].update(lens=400, end_lens=400)
    change = camera_inputs(p["shots"][0], "zoom", 55, lens, "")
    result, _ = patch_sheet(p, [{"id": "S01", "set": change}])
    s = result["shots"][0]
    assert (s["lens"], s["end_lens"]) == (lens, expected)


def test_json_overrides_and_keep():
    s = make_shot(lens=400)
    assert camera_inputs(s, "keep", 0, 50, '{"end_lens":32}') == {"lens": 50, "end_lens": 32}
    assert camera_inputs(s, "zoom", 0, 0, '{"end_lens":80}')["end_lens"] == 80
    assert camera_inputs(s, "dolly", 0, 0, '{"distance":0.2}')["end_distance"] == pytest.approx(0.152)
    assert camera_inputs(s, "zoom", 0, 0, '{"lens":50}')["end_lens"] == 67.5
    assert camera_inputs(s, "keep", 0, 0, "") == {}


@pytest.mark.parametrize("fields", ['{"lens":"50"}', '{"distance":[]}', '[]', 'true', '{"az":null}'])
def test_bad_override_returns_a_readable_error(fields):
    with pytest.raises(FilmError):
        camera_inputs(make_shot(), "zoom", 0, 0, fields)


def test_locked_camera_remains_locked():
    p = template()
    p["shots"][0]["locks"] = ["camera"]
    change = camera_inputs(p["shots"][0], "zoom", 55, 85, "")
    with pytest.raises(FilmError, match="锁定"):
        patch_sheet(p, [{"id": "S01", "set": change}])
