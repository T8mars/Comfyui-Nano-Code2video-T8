from copy import deepcopy
import random
import pytest
from nano_film.project import camera_values, camera_key, make_shot, retime, template, validate
from nano_film.common import FilmError
from nano_film.production import resize


def test_camera_key_endpoints_and_hold():
    s = make_shot("S", 50, hold=9, ease="linear", az=10, end_az=50)
    assert camera_values(s, 21)["values"]["az"] == 31
    assert camera_values(s, 49)["frame"] == 40
    camera_key(s, 25, {"lens": 70, "az": 88})
    assert s["keys"] == [dict(f=0, lens=49, az=10), dict(f=25, lens=70, az=88), dict(f=40, lens=49, az=50)]
    assert camera_values(s, 10)["values"]["lens"] == pytest.approx(57.4)
    assert camera_values(s, 49)["values"]["az"] == 50
    camera_key(s, 25, {"az": 30})
    assert s["keys"][1] == dict(f=25, lens=70, az=30)
    camera_key(s, 25)
    assert camera_values(s, 10)["values"]["lens"] == 49


@pytest.mark.parametrize("mode", ["still", "orbit", "dolly", "zoom", "path"])
def test_camera_sample_partial_key(mode):
    s = make_shot("S", 96, move=mode, az=90, end_az=-60, roll=5, end_roll=75)
    if mode == "path":
        s["rail"] = [[0, 0, 0], [1, 0, 0]]
        s["aim"] = [[0, 0, 1], [1, 0, 1]]
        with pytest.raises(FilmError):
            camera_key(s, 12, {"az": 5})
    before = camera_values(s, 35)["values"]
    camera_key(s, 42, {"lens": 86})
    after = camera_values(s, 35)["values"]
    assert after["lens"] > before["lens"]
    assert after["roll"] == before["roll"]
    if mode == "still":
        assert after["roll"] == 5
    if mode == "path":
        assert sorted(after) == ["focus", "lens", "roll"]
    s["locks"] = ["camera"]
    with pytest.raises(FilmError):
        camera_key(s, 42, None)
    assert camera_values(s, 42)["values"]["lens"] == 86


def test_camera_speed_trim_samples_match():
    s = make_shot("S", 107, ease="smoother", lens=30, end_lens=100)
    q = deepcopy(s)
    retime(q, 46, "speed")
    for i in range(46):
        assert camera_values(s, i)["values"] == pytest.approx(camera_values(q, i)["values"])


@pytest.mark.parametrize("scale", [(64, 64), (8192, 4096), (64, 8192), (8192, 64), (1698, 640)])
def test_ratios_always_validate_at_extremes(scale):
    p = template(width=scale[0], height=scale[1])
    for label in ["16:9", "9:16", "1:1", "4:5", "4:3"]:
        q = resize(p, label)
        w, h = map(int, label.split(":"))
        assert validate(q)
        assert q["width"] / q["height"] == pytest.approx(w / h, rel=0.02)
    assert (p["width"], p["height"]) == scale
