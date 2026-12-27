"""The 3D reference project stays portable, detached and inside write scopes."""

from copy import deepcopy
import pytest
from nano_film.project import template, four_views, validate
from nano_film.common import Home, FilmError
from nano_film.agent import Tools


@pytest.mark.parametrize(
    "order,angles",
    [
        ("tripo", {"Front": 0, "Left": -90, "Back": 180, "Right": 90}),
        ("hunyuan", {"Front": 0, "Left": -90, "Right": 90, "Back": 180}),
    ],
)
def test_names_order_and_clean_fork(order, angles):
    p = template()
    for i, (aid, kind, ext) in enumerate(
        [
            ("main", "glb", "glb"),
            ("side", "glb", "glb"),
            ("cloth", "texture", "png"),
            ("dome", "env", "hdr"),
            ("voice", "audio", "wav"),
            ("unused", "texture", "png"),
        ]
    ):
        p["assets"][aid] = dict(kind=kind, ext=ext, name=aid + "." + ext, sha=str(i) * 64)
    prop = dict(
        shape="glb", model="side", location=[0, 1, 0], rotation=[0, 0, 0], size=[1, 1, 1], color="#ffaaee"
    )
    p.update(audio="voice")
    p["scene"].update(
        texture="cloth", env="dome", model="main", preset="glb", glb_floor_percent=8, props=[prop]
    )
    old = deepcopy(validate(p))
    q = four_views(p, order, 1536, 10, 2)
    assert q["id"] != p["id"] and q["revision"] == 0 and q["name"].endswith("四向参考")
    assert list(angles) == [s["id"] for s in q["shots"]]
    assert q["width"] == q["height"] == 1536 and q["scene"]["glb_floor_percent"] == 8
    assert not q["scene"]["env"] and not q["scene"]["show_stage"]
    assert all(not q[k] for k in ("comments", "audio", "beats", "locks", "takes"))
    assert set(q["assets"]) == {"main", "side", "cloth"}
    for s in q["shots"]:
        assert s["frames"] == 1 and s["az"] == s["end_az"] == angles[s["id"]]
        assert s["target"] == s["end_target"] == 2 and s["distance"] == s["end_distance"] == 10
    q["scene"]["props"][0]["location"][0] = 2
    q["assets"]["side"]["name"] = "other.glb"
    assert p == old


@pytest.mark.parametrize(
    "args",
    [
        dict(order="unknown"),
        dict(size=257),
        dict(size=254),
        dict(size=4098),
        dict(size=True),
        dict(size="1024"),
        dict(distance=0),
        dict(distance=float("inf")),
        dict(target=float("nan")),
        dict(target=-101),
    ],
)
def test_invalid_camera_study(args):
    with pytest.raises(FilmError):
        four_views(template(), **args)


def test_views_require_current_revision_and_library_write_rights(tmp_path):
    h = Home(tmp_path / "library", base=tmp_path)
    t = Tools(h, write=True)
    p = t.call("create_project", {"name": "旧工程"})
    req = dict(project=p["id"], revision=p["revision"])
    for client in [Tools(h), Tools(h, only=p["id"], write=True)]:
        assert "create_views" not in client.exposed()
        with pytest.raises(FilmError):
            client.call("create_views", req)
    for patch in [
        dict(revision=0),
        dict(size=False),
        dict(size=8192),
        dict(order="x"),
        dict(file="arbitrary"),
    ]:
        with pytest.raises(FilmError):
            t.call("create_views", {**req, **patch})
    assert len(t.projects.list()) == 1
    q = t.call("create_views", req)
    assert q["revision"] == 1 and q["id"] != p["id"] and len(t.projects.list()) == 2
    assert t.projects.load(p["id"]) == p
