"""Studio viewport conversions. All tests are local and leave source files untouched."""
from __future__ import annotations

import base64
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image
import pytest

from nano_film.common import Cancelled, FilmError, Home
from nano_film.project import template
from studio.service import Studio
from studio.live_assets import _GLB


def model(path, change=lambda d: None, *, embedded=False):
    # Two disjoint triangles at different heights. The GLB uses Y up, an
    # interleaved position buffer and a transformed child under a translated node.
    points = np.array([
        [-1, 0, 0, 99], [1, 0, 0, 99], [0, .03, 1, 99],
        [-.5, 1, 0, 99], [.5, 1, 0, 99], [0, 3, .25, 99],
    ], dtype="<f4")
    raw = points.tobytes() + np.arange(6, dtype="<u2").tobytes()
    d = dict(
        asset={"version": "2.0"}, scene=0, scenes=[{"nodes": [0]}],
        nodes=[dict(translation=[2, 1, 4], children=[1]), dict(mesh=0, scale=[1, 2, 1])],
        buffers=[dict(byteLength=len(raw))],
        bufferViews=[
            dict(buffer=0, byteLength=96, byteStride=16),
            dict(buffer=0, byteLength=12, byteOffset=96),
        ],
        accessors=[
            dict(bufferView=0, componentType=5126, count=6, type="VEC3"),
            dict(bufferView=1, componentType=5123, count=6, type="SCALAR"),
        ],
        meshes=[dict(primitives=[dict(attributes=dict(POSITION=0), indices=1)])],
    )
    if embedded:
        png = BytesIO()
        Image.new("RGB", (4, 2), (41, 129, 220)).save(png, "PNG")
        image = png.getvalue()
        uv = np.array([[0, 0], [255, 0], [0, 255]]*2, dtype=np.uint8)
        d["bufferViews"].extend([
            dict(buffer=0, byteOffset=len(raw), byteLength=12),
            dict(buffer=0, byteOffset=len(raw)+12, byteLength=len(image)),
        ])
        d["accessors"].append(dict(bufferView=2, componentType=5121, count=6, type="VEC2", normalized=True))
        raw += uv.tobytes() + image
        d["buffers"][0]["byteLength"] = len(raw)
        d["images"] = [dict(bufferView=3, mimeType="image/png")]
        d["textures"] = [dict(source=0)]
        d["materials"] = [dict(pbrMetallicRoughness=dict(baseColorTexture=dict(index=0), roughnessFactor=.35))]
        part = d["meshes"][0]["primitives"][0]
        part.update(material=0)
        part["attributes"]["TEXCOORD_0"] = 2
    change(d)
    meta = json.dumps(d).encode()
    meta += b" "*(-len(meta) % 4)
    raw += b"\0"*(-len(raw) % 4)
    path.write_bytes(
        struct.pack("<4s4I", b"glTF", 2, 28+len(meta)+len(raw), len(meta), 0x4E4F534A)
        + meta + struct.pack("<II", len(raw), 0x004E4942) + raw
    )
    return path


def vertices(r):
    return np.frombuffer(base64.b64decode(r["parts"][0]["v"]), "<f4").reshape(-1, 8)


@pytest.mark.parametrize("cutoff,faces", [(0, 2), (.5, 2), (5, 1), (25, 1)])
def test_static_glb_axes_bounds_floor_and_normals(tmp_path, cutoff, faces):
    path = model(tmp_path / "主体.glb")
    original = path.read_bytes()
    result = _GLB(path, lambda: None).proxy(cutoff)
    assert result["faces"] == faces
    v = vertices(result)
    assert len(v) == 3*faces
    assert v[:, 2].min() == pytest.approx(.14)
    assert v[:, 2].max() == pytest.approx(2.67)
    np.testing.assert_allclose(np.linalg.norm(v[:, 3:6], axis=1), 1, atol=1e-6)
    np.testing.assert_allclose(v[:, :2].min(axis=0), -v[:, :2].max(axis=0))
    assert v[0, 1] > v[2, 1]
    assert path.read_bytes() == original


def test_floor_preserves_connected_islands_across_seams(tmp_path):
    path = model(tmp_path / "seam.glb")
    data = bytearray(path.read_bytes())
    start = 28 + int.from_bytes(data[12:16], "little")
    data[start+48:start+60] = data[start:start+12]
    path.write_bytes(data)
    r = _GLB(path, lambda: None).proxy(20)
    assert r["faces"] == 2


def test_texture_uv_and_pbr(tmp_path):
    path = model(tmp_path / "texture.glb", embedded=True)
    r = _GLB(path, lambda: None).proxy(0)
    assert r["parts"][0]["material"]["map"] == 0
    assert r["parts"][0]["material"]["rough"] == .35
    assert base64.b64decode(r["maps"][0]["data"]) == bytes([41, 129, 220])*8
    np.testing.assert_array_equal(vertices(r)[:3, 6:], [[0, 0], [1, 0], [0, 1]])


@pytest.mark.parametrize("change", [
    lambda d: d["accessors"][0].update(count=70_000_000),
    lambda d: d["accessors"][1].update(byteOffset=2),
    lambda d: d["bufferViews"][0].update(byteStride=8),
    lambda d: d["bufferViews"][0].update(byteOffset=-1),
    lambda d: d["nodes"][1].update(children=[0]),
    lambda d: d["nodes"][1].update(mesh=-1),
    lambda d: d["nodes"][1].update(translation=[1, 2, float("nan")]),
    lambda d: d.update(images=[{"uri": "outside.png"}]),
    lambda d: d["buffers"][0].update(uri="outside.bin"),
    lambda d: d.update(extensionsRequired=["KHR_draco_mesh_compression"]),
    lambda d: d["meshes"][0]["primitives"][0].update(mode=1),
])
def test_invalid_or_unavailable_models_do_not_read_dependencies(tmp_path, change):
    path = model(tmp_path / "bad.glb", change)
    with pytest.raises(FilmError):
        _GLB(path, lambda: None).proxy(0)


def test_catalog_only_and_revision_independent(tmp_path):
    desk = Studio(Home(tmp_path / "library", tmp_path))
    q = template()
    path = model(tmp_path / "model.glb")
    aid = desk.cat.import_file(q, path)
    project = desk.db.save(q)
    req = dict(project=project["id"], id=aid, sha=q["assets"][aid]["sha"])
    project["shots"][0]["az"] += 10
    saved = deepcopy(desk.db.save(project))
    assert desk.operate("live_asset", req)["faces"] == 2
    assert desk.db.load(saved["id"]) == saved
    for bad in (dict(id=str(path)), dict(sha="bogus"), dict(cutoff=-1), dict(cutoff=26)):
        with pytest.raises(FilmError):
            desk.operate("live_asset", {**req, **bad})
    def stop():
        raise Cancelled("stop")
    with pytest.raises(Cancelled):
        desk.operate("live_asset", req, stop)
    path.write_bytes(b"changed on disk")
    with pytest.raises(FilmError):
        desk.operate("live_asset", req)


def test_texture_is_small_and_read_only(tmp_path):
    desk = Studio(Home(tmp_path / "library", tmp_path))
    q = template()
    path = tmp_path / "background.png"
    Image.new("RGB", (1024, 768), (32, 64, 88)).save(path)
    before = path.read_bytes()
    aid = desk.cat.import_file(q, path)
    r = desk.operate("live_asset", dict(project=desk.db.save(q)["id"], id=aid, sha=q["assets"][aid]["sha"]))
    im = r["maps"][0]
    assert [im["w"], im["h"]] == [512, 384]
    assert len(base64.b64decode(im["data"])) == 512*384*3
    assert before == path.read_bytes()


def test_packaged_example_uses_actual_glb(tmp_path):
    repo = Path(__file__).resolve().parents[1]
    desk = Studio(Home(tmp_path / "library", repo))
    q = desk.operate("practice", {})["project"]
    aid = next(k for k, a in q["assets"].items() if a["kind"] == "glb")
    proxy = desk.operate("live_asset", dict(project=q["id"], id=aid, sha=q["assets"][aid]["sha"]))
    assert 0 < proxy["faces"] <= 165000
    for part in proxy["parts"]:
        v = np.frombuffer(base64.b64decode(part["v"]), "<f4").reshape(-1, 8)
        t = np.frombuffer(base64.b64decode(part["t"]), "<u4").reshape(-1, 3)
        assert np.isfinite(v).all()
        assert t.min() >= 0 and t.max() < len(v)
