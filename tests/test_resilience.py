"""Regression cases from the standalone window and two installed FFmpeg builds."""

from copy import deepcopy
from pathlib import Path
import pytest

from nano_film.common import FilmError, Home
from nano_film.project import ProjectStore, template, validate
from nano_film import media
from studio.service import Studio


@pytest.mark.parametrize("problem", ["not_a_list", "same_id"])
def test_ambiguous_takes_rejected(problem):
    p = template()
    take = dict(id="A", shot=deepcopy(p["shots"][0]), name="第一版")
    p["takes"]["S01"] = {} if problem == "not_a_list" else [take, deepcopy(take)]
    with pytest.raises(FilmError, match="候选版本"):
        validate(p)


def test_draft_retime_after_concurrent_modification(tmp_path):
    home = Home(tmp_path)
    studio = Studio(home)
    db = ProjectStore(home)
    p = template()
    p["comments"] = [dict(shot="S02", f=95, text="尾帧")]
    p["shots"][0]["locks"] = ["camera"]
    p = db.save(p)
    external = db.save(dict(p, name="从其他窗口保存"))
    d = dict(project=p["id"], revision=p["revision"], data=deepcopy(p))
    d["data"]["shots"][1]["az"] = 20
    edited = studio.operate("retimeDraft", dict(d, sid="S02", frames=48, method="stretch"))
    assert edited["comments"][0]["f"] == 47 and edited["shots"][1]["az"] == 20
    assert studio.operate("validateDraft", dict(d, data=edited)) == edited
    with pytest.raises(FilmError, match="草稿与项目不符"):
        studio.operate("validateDraft", dict(d, revision=external["revision"]))
    edited["shots"][0]["az"] = 12
    with pytest.raises(FilmError, match="已锁定"):
        studio.operate("validateDraft", dict(d, data=edited))
    assert db.load(p["id"]) == external


@pytest.mark.parametrize("sound", [False, True])
def test_concat_uses_only_relative_safe_names(tmp_path, monkeypatch, sound):
    home = Home(tmp_path / "100% 剪辑 [一] # '")
    p = template()
    monkeypatch.chdir(tmp_path)
    f = Path("t # 02.mp4")
    f.write_bytes(b"clip")
    monkeypatch.setattr(media, "source", lambda *args: Path("mix.wav") if sound else None)
    monkeypatch.setattr(home, "tool", lambda _: Path("ffmpeg.exe"))

    def probe(argv, *, check, cwd, timeout):
        assert "#" in str(cwd)
        assert argv[argv.index("-i") + 1] == "list.ffconcat"
        playlist = (cwd / "list.ffconcat").read_text("ascii")
        for n in range(len(p["shots"])):
            name = f"{n:04d}.mp4"
            assert "file " + name in playlist and (cwd / name).read_bytes() == b"clip"
        if sound:
            assert Path("mix.wav").absolute() in argv
        assert argv[-1].is_absolute()
        argv[-1].write_bytes(b"test")

    monkeypatch.setattr(media, "run", probe)
    assert media.join(home, p, [f] * len(p["shots"]), "movie.mp4") == "movie.mp4"
    assert Path("movie.mp4").read_bytes() == b"test"
