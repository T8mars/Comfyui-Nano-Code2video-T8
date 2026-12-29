"""Read-only camera samples for Studio. No renderer, GL context or model needed."""
from __future__ import annotations

from math import cos, dist, radians, sin

from nano_film.common import numeric
from nano_film.project import camera_values, curve_progress


def _on_rail(points, u):
    """Match Blender's clamped Catmull-Rom path, including one-point targets."""
    end = len(points) - 1
    if not end:
        return points[0]
    if end == 1:
        return [left + (right - left) * u for left, right in zip(*points)]
    i = min(int(u * end), end - 1)
    t = u * end - i
    window = [points[max(0, min(j, end))] for j in range(i - 1, i + 3)]
    return [
        0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2
               + (-a + 3 * b - 3 * c + d) * t**3)
        for a, b, c, d in zip(*window)
    ]


def pose(shot, frame):
    sample = camera_values(shot, frame)
    vals = sample["values"]
    if shot["move"] == "path":
        phase = shot.get("curve_end", 1.0)
        t = sample["frame"] / sample["end"] if sample["end"] else 0.0
        u = curve_progress(t * phase, shot["ease"]) / curve_progress(phase, shot["ease"])
        position = _on_rail(shot["rail"], u)
        target = _on_rail(shot["aim"], u)
    else:
        a, e = radians(vals["az"]), radians(vals["elevation"])
        d = vals["distance"]
        target = [0.0, 0.0, vals["target"]]
        position = [d * sin(a) * cos(e), -d * cos(a) * cos(e), d * sin(e) + target[2]]
    return dict(frame=frame, position=position, target=target, distance=dist(position, target),
                lens=vals["lens"], roll=vals["roll"], focus=vals["focus"],
                az=vals.get("az"), elevation=vals.get("elevation"))


def preview(shot, cursor, check=lambda: None):
    """Always include board, cursor, key and hold frames, even on 14,400-frame shots."""
    last = shot["frames"] - 1
    numeric(cursor, 0, last, "镜头帧", True)
    end = last - shot["hold"]
    frames = {0, shot["frames"] // 2, last, cursor, end}
    frames.update(min(k["f"], end) for k in shot["keys"])
    count = min(120, last)
    if count:
        frames.update(round(i * last / count) for i in range(count + 1))
    if end and end != last:
        # Long holds must not crowd out the short part where the camera moves.
        frames.update(round(i * end / min(60, end)) for i in range(min(60, end) + 1))
    samples = []
    for frame in sorted(frames):
        check()
        samples.append(pose(shot, frame))
    return samples
