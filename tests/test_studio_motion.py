"""Non-rendering Studio camera checks, including clipped tracks and held tails."""
from math import dist

import pytest

from nano_film.common import Cancelled, FilmError
from nano_film.director import move_fields
from nano_film.project import camera_key, make_shot, template
from studio.motion import pose, preview


@pytest.mark.parametrize("move", ["dolly", "pull", "orbit", "zoom", "still"])
def test_motion_presets(move):
    shot = template()["shots"][0]
    shot.update(move_fields(shot, move))
    rows = preview(shot, 14)
    assert [row["frame"] for row in rows] == list(range(96))
    a, m, b = rows[0], rows[48], rows[-1]
    if move == "dolly":
        assert a["distance"] > m["distance"] > b["distance"]
    elif move == "pull":
        assert a["distance"] < m["distance"] < b["distance"]
    elif move == "orbit":
        assert a["az"] < m["az"] < b["az"]
        assert a["distance"] == pytest.approx(b["distance"])
    elif move == "zoom":
        assert a["lens"] < m["lens"] < b["lens"]
        assert a["position"] == b["position"]
    else:
        assert a["position"] == m["position"] == b["position"]
        assert a["lens"] == b["lens"]


@pytest.mark.parametrize("frames,hold", [(1, 0), (2, 1), (3, 1), (14399, 14396), (14400, 20)])
def test_motion_keeps_stills_keys_and_hold(frames, hold):
    s = make_shot(frames=frames, hold=hold)
    end = frames - hold - 1
    camera_key(s, end // 2, {"lens": 91})
    items = preview(s, frames // 3)
    rows = {r["frame"]: r for r in items}
    assert len(items) == len(rows) <= 190
    assert {0, end, frames - 1, frames // 2, end // 2, frames // 3} <= rows.keys()
    assert rows[end // 2]["lens"] == 91
    assert rows[frames - 1]["position"] == rows[end]["position"]
    assert rows[frames - 1]["lens"] == rows[end]["lens"]


@pytest.mark.parametrize("ease", ["linear", "smooth", "smoother", "ease_in", "ease_out"])
def test_motion_rail_and_target(ease):
    rail = [[-3, 1, 0], [1, 3, 1], [3, 0, 5], [-2, 9, 2]]
    s = make_shot(move="path", rail=rail, aim=[[1, 2, 0]], ease=ease, curve_end=.75, frames=100, hold=5)
    rows = preview(s, 8)
    assert rows[0]["position"] == rail[0]
    assert rows[-1]["position"] == rail[-1]
    assert all(r["target"] == [1, 2, 0] and r["az"] is None for r in rows)
    assert all(r["distance"] == pytest.approx(dist(r["target"], r["position"])) for r in rows)
    s.update(rail=rail[:2], aim=rail[2:], ease="linear", curve_end=1)
    assert pose(s, 47)["position"] == [-1, 2, .5]
    assert pose(s, 47)["target"] == [.5, 4.5, 3.5]


def test_motion_invalid_cursor_and_cancellation():
    s = make_shot()
    for frame in (-1, False, 1.25, s["frames"]):
        with pytest.raises(FilmError):
            preview(s, frame)

    def cancel():
        raise Cancelled("stop")

    with pytest.raises(Cancelled):
        preview(s, 0, cancel)
