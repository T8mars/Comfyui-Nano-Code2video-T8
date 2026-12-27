"""Local music guide, waveform and beat suggestions at frame resolution."""

from __future__ import annotations

import math
import os
import wave
from pathlib import Path
import numpy as np
from .common import uid, run, digest, lock
from .project import total, require, retime
from .assets import Catalog


def soundbed(path, seconds=12, sr=48000):
    """An original 120 bpm stereo cue. Write in 12-second bars to bound peak memory."""
    rng = np.random.default_rng(20261226)

    def note(midi):
        return 440 * 2 ** ((midi - 69) / 12)

    with wave.open(str(path), "wb") as fp:
        fp.setnchannels(2)
        fp.setsampwidth(2)
        fp.setframerate(sr)
        for start in range(0, math.ceil(seconds), 12):
            n = round(min(12, seconds - start) * sr)
            x = np.zeros((n, 2))

            def sound(at, duration, pan, fn):
                a = round(at * sr)
                b = min(n, a + round(sr * duration))
                if a >= b:
                    return
                t = np.arange(b - a) / sr
                v = fn(t) * np.minimum(1, (b - a - np.arange(b - a)) / (sr * 0.03))
                x[a:b, 0] += v * math.sqrt(1 - pan)
                x[a:b, 1] += v * math.sqrt(1 + pan)

            for i, base in enumerate((41, 45, 38, 36, 41, 41)):
                notes = (
                    [60, 64, 65, 69],
                    [60, 64, 67, 71],
                    [57, 60, 64, 65],
                    [55, 60, 62, 67],
                    [57, 60, 64, 69],
                    [53, 60, 65, 69],
                )[i]
                for j, m in enumerate(notes):
                    w = 2 * math.pi * note(m)
                    sound(
                        i * 2 + j * 0.024,
                        3.0,
                        (-0.6 + j * 0.4),
                        lambda t: (
                            0.036
                            * (np.sin(w * t) + 0.5 * np.sin(w * 1.002 * t))
                            * (1 - np.exp(-t * 6))
                            * np.exp(-t * 0.95)
                        ),
                    )
                w = 2 * math.pi * note(base)
                sound(
                    i * 2,
                    1.9,
                    0,
                    lambda t: (
                        0.135
                        * (np.sin(w * t) + 0.36 * np.sin(2 * w * t))
                        * (1 - np.exp(-t * 25))
                        * np.exp(-t * 1.3)
                    ),
                )
            for i in range(22):
                amp = 0.27 if i % 4 == 0 else 0.17
                sound(
                    i * 0.5,
                    0.36,
                    0,
                    lambda t: (
                        amp * np.sin(2 * math.pi * (51 * t + 3.2 * (1 - np.exp(-t * 38)))) * np.exp(-t * 16)
                    ),
                )
                if i % 2:
                    sound(i * 0.5, 0.21, 0.16, lambda t: 0.041 * rng.normal(size=t.size) * np.exp(-t * 23))
                if 7 <= i <= 19:
                    sound(
                        i * 0.5 + 0.25,
                        0.14,
                        -0.29,
                        lambda t: 0.033 * np.diff(rng.normal(size=t.size + 1)) * np.exp(-t * 37),
                    )
            melody = [
                (0, 72),
                (0.75, 76),
                (1.5, 81),
                (2.75, 79),
                (3.25, 76),
                (4, 74),
                (4.75, 77),
                (5.25, 81),
                (5.75, 84),
                (6, 86),
                (6.5, 79),
                (7.25, 76),
                (8, 81),
                (8.75, 84),
                (9.5, 76),
                (10, 77),
            ]
            for i, (when, m) in enumerate(melody):
                w = 2 * math.pi * note(m)
                for delay, gain in [(0, 0.115), (0.375, 0.041), (0.75, 0.018)]:
                    sound(
                        when + delay,
                        1.9,
                        math.sin(i + delay * 6) * 0.48,
                        lambda t: (
                            gain
                            * (
                                np.sin(w * t + 0.25 * np.sin(2.005 * w * t) * np.exp(-t * 3))
                                + 0.17 * np.sin(w * 3.003 * t)
                            )
                            * np.exp(-t * 2.9)
                            * (1 - np.exp(-t * 280))
                        ),
                    )
            fade = np.clip((n - np.arange(n)) / (sr * 0.4), 0, 1)
            fp.writeframes((np.tanh(x * 1.8) * fade[:, None] * 31500).astype("<i2").tobytes())


def source(home, p, check=None):
    if not p["audio"]:
        return None
    if p["audio"] != "builtin":
        return Catalog(home).resolve(p, p["audio"])
    path = home.directory("cache") / "audio" / "cue-v2.wav"
    with lock(path.with_suffix(".lock"), check=check):
        if not path.exists():
            tmp = path.with_suffix("." + uid() + ".tmp")
            soundbed(tmp, 12)
            os.replace(tmp, path)
    return path


def analyze(home, p, check=None, bins=720):
    audio = source(home, p, check)
    if not audio:
        return dict(wave=[], beats=[], bpm=0)
    sr = 8000
    dest = home.directory("cache") / "audio" / (uid() + ".raw")
    dest.parent.mkdir(parents=True, exist_ok=True)
    duration = min(total(p) / p["fps"], 1800)
    off = p.get("audio_offset", 0.0)
    args = ["-stream_loop", "-1"] if p["audio"] == "builtin" else []
    try:
        run(
            [
                home.tool("ffmpeg"),
                "-nostdin",
                "-v",
                "error",
                "-y",
                *args,
                "-ss",
                str(max(0, -off)),
                "-i",
                audio,
                "-t",
                str(duration),
                "-vn",
                "-ac",
                "1",
                "-ar",
                sr,
                "-f",
                "s16le",
                dest,
            ],
            check=check,
        )
        a = np.fromfile(dest, dtype="<i2").astype(np.float32) / 32768.0
    finally:
        dest.unlink(missing_ok=True)
    if off > 0:
        a = np.pad(a, (round(min(off, duration) * sr), 0))
    require(type(bins) is int and 1 <= bins <= 100000, "波形采样数量无效")
    n = max(1, round(duration * sr))
    a = np.pad(a[:n], (0, max(0, n - len(a))))
    edges = np.arange(bins, dtype=np.int64) * n // bins
    trend = np.maximum.reduceat(np.abs(a), edges)
    peaks = np.round(trend / max(0.001, float(trend.max())), 3).tolist()
    if p["audio"] == "builtin":
        first = off + max(0, math.ceil(-off * 2)) / 2
        beats = {
            round((first + j / 2) * p["fps"])
            for j in range(max(0, math.ceil((duration - first) * 2)))
            if 0 <= round((first + j / 2) * p["fps"]) < total(p)
        }
        return dict(wave=peaks, beats=sorted(beats), bpm=120.0 if beats else 0.0)
    hop = 80
    if len(a) < hop * 55 or np.max(np.abs(a)) < 0.002:
        return dict(wave=peaks, beats=[], bpm=0)
    blocks = a[: len(a) // hop * hop].reshape(-1, hop)
    energy = np.sqrt(np.mean(blocks**2, axis=1))
    onset = np.maximum(0, np.diff(energy, prepend=0))
    onset = np.maximum(0, onset - np.mean(onset))
    if np.max(onset) < 0.001:
        return dict(wave=peaks, beats=[], bpm=0)
    # Autocorrelation between 66 and 190 bpm. A separate phase search aligns the downbeats.
    spec = np.fft.rfft(onset, n=2 * len(onset))
    ac = np.fft.irfft(spec * np.conjugate(spec))[: len(onset)]
    period = 32 + int(np.argmax(ac[32:92]))
    phase = int(np.argmax([np.sum(onset[j::period]) for j in range(period)]))
    beats = sorted(
        {
            round(i * p["fps"] * 0.01)
            for i in range(phase, len(onset), period)
            if round(i * p["fps"] * 0.01) < total(p)
        }
    )
    return dict(wave=peaks, beats=beats, bpm=round(6000 / period, 1))


def snap(p, every=4):
    require(type(every) is int and 1 <= every <= 32, "每镜拍数必须为 1 至 32 的整数")
    require(p["beats"], "请先标记节拍")
    points = [0] + [f for f in p["beats"] if f > 0]
    end = total(p)
    cuts = points[every::every][: len(p["shots"]) - 1]
    require(len(cuts) == len(p["shots"]) - 1 and (not cuts or cuts[-1] < end), "节拍不足，请减少每镜拍数")
    for s, start, stop in zip(p["shots"], [0] + cuts, cuts + [end]):
        retime(s, stop - start, comments=p["comments"])
    return p
