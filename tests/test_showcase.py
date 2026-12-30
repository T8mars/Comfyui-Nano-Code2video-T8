"""Guard the importable graphs and examples used by both READMEs and the offline guide."""
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit
import zipfile

from PIL import Image
import pytest


ROOT = Path(__file__).resolve().parents[1]
SHOW = ROOT / "docs/showcase"
GRAPHS = {"01": "product", "02": "controls", "03": "replace", "14": "motion", "15": "views", "16": "handoff"}
RAW = "https://raw.githubusercontent.com/T8mars/Comfyui-Nano-Code2video-T8/main/"


@pytest.mark.parametrize("number,slug", GRAPHS.items())
def test_workflow_png_matches_json(number, slug):
    graph, = (ROOT / "example_workflows").glob(f"{number}_*.json")
    with Image.open(SHOW / f"comfy-{slug}.png") as image:
        assert image.format == "PNG"
        assert json.loads(image.info["workflow"]) == json.loads(graph.read_bytes())
        image.verify()


@pytest.mark.parametrize("name", ["README.md", "README.en.md"])
@pytest.mark.parametrize("directory", [ROOT, SHOW], ids=["home", "gallery"])
def test_guide_links_and_downloads(directory, name):
    doc = (directory / name).read_text("utf8")
    for slug in GRAPHS.values():
        assert f"{RAW}docs/showcase/comfy-{slug}.png" in doc
    for ref in re.findall(r'(?:\]\(|src="|href=")([^)"\s]+)', doc):
        if ref.startswith(RAW):
            target = ROOT / unquote(ref[len(RAW):])
        else:
            url = urlsplit(ref)
            if url.scheme or not url.path:
                continue
            target = directory / unquote(url.path)
        assert target.resolve().is_relative_to(ROOT) and target.exists(), ref


def test_demo_delivery():
    with zipfile.ZipFile(SHOW / "handoff.nfilm") as z:
        assert z.namelist() == ["project.json"]
        project = json.loads(z.read("project.json"))
    assert project["fps"] == 24
    assert [s["frames"] for s in project["shots"]] == [96, 48, 96]
    assert "00:00:06,500 --> 00:00:10,000" in (SHOW / "handoff.srt").read_text("utf8")
    for file in ("orbit-ab.gif", "studio-orbit.gif", "live-orbit.gif"):
        with Image.open(SHOW / file) as gif:
            assert gif.is_animated and gif.n_frames >= 10
    with Image.open(SHOW / "studio-live.png") as workspace:
        assert workspace.format == "PNG" and workspace.width >= 1280
        workspace.verify()
