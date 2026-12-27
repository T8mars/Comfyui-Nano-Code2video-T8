"""Uploaded PNG copies must not expose Blender's File text stamp."""

from io import BytesIO
import pytest
from PIL import Image, PngImagePlugin
from nano_film.common import FilmError
from nano_film.assets import without_png_file_stamp
from nano_film.cloud import HTTP


def png(stamp=True, compressed=False, international=False):
    m = PngImagePlugin.PngInfo()
    m.add_text("Copyright", "Test Artist")
    if stamp:
        fn = m.add_itxt if international else m.add_text
        fn("File", r"F:\private\cache\scene.blend", zip=compressed)
        m.add_text("File", r"D:\work\test.blend")
    m.add_text("Camera", "Camera 02")
    f = BytesIO()
    im = Image.new("RGBA", (20, 14), (252, 148, 190, 177))
    im.save(f, format="PNG", pnginfo=m)
    return f.getvalue()


@pytest.mark.parametrize(
    "compressed,international", [(False, False), (True, False), (False, True), (True, True)]
)
def test_remove_filename_chunk_only(compressed, international):
    src = png(True, compressed, international)
    dst = without_png_file_stamp(src)
    assert dst == png(False)
    assert without_png_file_stamp(dst) is dst
    with Image.open(BytesIO(src)) as a, Image.open(BytesIO(dst)) as b:
        assert a.tobytes() == b.tobytes()
        assert "File" in a.info and "File" not in b.info
        assert b.info["Camera"] == "Camera 02" and b.info["Copyright"] == "Test Artist"


@pytest.mark.parametrize("suffix", [".png", ".PNG", ".jpg"])
def test_http_upload_excludes_project_path(tmp_path, monkeypatch, suffix):
    source = tmp_path / ("asset" + suffix)
    raw = png()
    source.write_bytes(raw)
    http = HTTP("test")
    calls = []

    def capture(path, blob, timeout):
        calls.append(blob)
        return {"data": {"url": "https://example.invalid/test"}}

    monkeypatch.setattr(http, "call", capture)
    assert http.upload(source) == "https://example.invalid/test"
    assert calls == [(suffix[1:].lower(), png(False))]
    assert source.read_bytes() == raw


@pytest.mark.parametrize("raw", [b"bad", png()[:-2], png() + b"x", png()[:35]])
def test_truncated_reference_never_transmitted(tmp_path, monkeypatch, raw):
    source = tmp_path / "shot.png"
    source.write_bytes(raw)
    http = HTTP("test")
    monkeypatch.setattr(http, "call", lambda *a, **kw: pytest.fail("transmitted a damaged file"))
    with pytest.raises(FilmError, match="PNG"):
        http.upload(source)


@pytest.mark.parametrize("body", [{"data": None}, {"data": []}, {"url": 1}, {"data": {"url": None}}])
def test_malformed_upload_response_has_user_message(tmp_path, monkeypatch, body):
    source = tmp_path / "shot.png"
    source.write_bytes(png())
    http = HTTP("test")
    monkeypatch.setattr(http, "call", lambda *a, **kw: body)
    with pytest.raises(FilmError, match="HTTPS"):
        http.upload(source)
