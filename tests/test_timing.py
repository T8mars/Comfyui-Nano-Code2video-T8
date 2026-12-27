"""Timeline drift, mixed revisions and recovered annotations."""

import json, io, zipfile, os, copy
from pathlib import Path
from copy import deepcopy
import pytest
from nano_film.project import (
    template,
    shot,
    validate,
    retime,
    conform_fps,
    patch_sheet,
    total,
    make_shot,
    curve_progress,
    protect,
    ProjectStore,
)
from nano_film.common import Home, FilmError, RevisionConflict, read_json, write_json, file_sha
from nano_film.director import move_fields
from nano_film import media, audio
from studio.service import Studio


def note_project():
    p = template()
    p["comments"] = [dict(shot="S02", f=95, text="尾音"), dict(shot="S03", f=8, text="补光")]
    p["takes"]["S02"] = [dict(id="B", name="备选", shot=deepcopy(shot(p, "S02")))]
    return p


@pytest.mark.parametrize("fps", [1, 12, 23, 25, 29, 30, 48, 50, 60, 120])
def test_conform_timing(fps):
    p = note_project()
    s = shot(p, "S02")
    s["keys"] = [{"f": 0, "lens": 50}, {"f": 95, "lens": 90}]
    q = conform_fps(p, fps)
    assert q["fps"] == fps and total(q) == 12 * fps
    assert q["takes"]["S02"][0]["shot"]["frames"] == fps * 4
    assert q["comments"][0]["f"] == fps * 4 - 1
    assert q["shots"][1]["keys"][-1]["f"] == 4 * fps - 1
    assert total(p) == 288 and p["comments"][0]["f"] == 95
    assert sorted(set(q["beats"])) == q["beats"]
    assert q["beats"][-1] < total(q)
    r = conform_fps(p, fps, "frames")
    assert total(r) == 288 and r["comments"] == p["comments"]
    assert r["takes"] == p["takes"] and r["fps"] == fps


def test_odd_cuts_do_not_drift():
    p = template()
    p["shots"] = [make_shot(f"X{i}", 7 + i % 3) for i in range(110)]
    q = conform_fps(p, 30)
    assert total(q) == round(total(p) * 30 / 24)
    for k in range(1, 111):
        a = sum(s["frames"] for s in p["shots"][:k])
        b = sum(s["frames"] for s in q["shots"][:k])
        assert b == round(a * 30 / 24)
    p["shots"][0]["frames"] = 1
    with pytest.raises(FilmError, match="X0"):
        conform_fps(p, 10)


@pytest.mark.parametrize("lock", ["sequence", "audio", "edit", "camera"])
def test_lock_guards_retiming(lock):
    p = template()
    if lock in ("sequence", "audio"):
        p["locks"] = [lock]
    else:
        shot(p, "S03")["locks"] = [lock]
    with pytest.raises(FilmError):
        conform_fps(p, 60)


def test_comments_follow_takes_and_beats():
    p = note_project()
    q, _ = patch_sheet(p, [{"id": "S02", "set": {"frames": 23}}])
    assert [c["f"] for c in q["comments"]] == [22, 8]
    audio.snap(p, 2)
    assert p["comments"][0]["f"] == 23
    assert p["comments"][1]["f"] < p["shots"][2]["frames"]


def test_merged_channels_and_title():
    s = make_shot(frames=48, title_from=2, title_to=48)
    s["keys"] = [dict(f=0, az=2), dict(f=1, lens=80), dict(f=47, az=100)]
    retime(s, 8)
    assert s["keys"][0] == dict(f=0, az=2, lens=80)
    assert s["title_to"] == 8
    retime(s, 1)
    assert s["title_to"] == 1 and s["title_from"] == 0 and s["keys"] == [dict(f=0, lens=80, az=2)]


@pytest.mark.parametrize("mode", ["linear", "ease_in", "ease_out", "smooth", "smoother"])
def test_speed_cropping_preserves_curve_samples(mode):
    ref = make_shot(frames=96, az=12, end_az=117, ease=mode, hold=7)

    def at(s, f):
        phase = s.get("curve_end", 1)
        active = s["frames"] - 1 - s["hold"]
        amount = (
            curve_progress(min(1, f / active) * phase, mode) / curve_progress(phase, mode) if active else 0.0
        )
        return s["az"] + (s["end_az"] - s["az"]) * amount

    s = deepcopy(ref)
    for n in (71, 47, 24, 4, 2, 1):
        retime(s, n, "speed")
        for i in range(n):
            assert at(s, i) == pytest.approx(at(ref, i))
    retime(s, 20, "speed")
    assert len({at(s, i) for i in range(20)}) == 1
    assert move_fields({**s, "curve_end": 0.2}, "orbit")["curve_end"] == 1.0


def test_fork_stale_draft_does_not_overwrite(tmp_path):
    home = Home(tmp_path)
    svc = Studio(home)
    p = svc.db.save(template())
    update = deepcopy(p)
    update["name"] = "A"
    update = svc.db.save(update)
    draft = deepcopy(p)
    draft["name"] = "B"
    with pytest.raises(RevisionConflict):
        svc.operate("save", {"data": draft})
    result = svc.operate("forkDraft", dict(project=p["id"], revision=1, data=draft))
    q = result["project"]
    assert q["id"] != p["id"] and q["revision"] == 1 and q["name"].startswith("B")
    assert svc.db.load(p["id"]) == update


def test_corrupt_cache_rejected_even_if_length_matches(tmp_path):
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"fake header and intact data")
    assert not media.cache_valid(path)
    media.mark_cache(path)
    assert media.cache_valid(path)
    path.write_bytes(path.read_bytes()[:-1] + b"z")
    assert not media.cache_valid(path)
    path.with_suffix(".ok.json").write_bytes(b"broken")
    assert not media.cache_valid(path)
