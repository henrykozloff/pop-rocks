"""What surrounds a site, in meters from its center, for the blueprint: the wires, the substations,
the roads and rail, and the ground itself. x runs east and z runs south, the way three.js draws."""

from __future__ import annotations

import math

import numpy as np

from poprocks.atlas import Atlas

M_PER_DEG, M_PER_MI = 111_320.0, 1609.34
HALF = 5000  # how far out the wires are drawn


class Local:
    """Turns degrees into meters around one spot."""

    def __init__(self, lon: float, lat: float):
        self.lon, self.lat, self.mx = lon, lat, M_PER_DEG * math.cos(math.radians(lat))

    def xz(self, lon, lat) -> list[int]:
        return [round((lon - self.lon) * self.mx), round((self.lat - lat) * M_PER_DEG)]

    def back(self, x: float, z: float) -> tuple[float, float]:
        return self.lon + x / self.mx, self.lat - z / M_PER_DEG

    def path(self, pts: np.ndarray) -> np.ndarray:
        return np.column_stack([(pts[:, 0] - self.lon) * self.mx, (self.lat - pts[:, 1]) * M_PER_DEG])


def clip(path: np.ndarray, half: float) -> list[list[list[int]]]:
    """The pieces of a path inside the square, cut cleanly at its edge."""
    pieces, now = [], []
    for a, b in zip(path[:-1], path[1:]):
        t0, t1, d = 0.0, 1.0, b - a
        for p, q in ((-d[0], a[0] + half), (d[0], half - a[0]), (-d[1], a[1] + half), (d[1], half - a[1])):
            if p == 0:
                if q < 0:
                    t0, t1 = 1.0, 0.0
            elif p < 0:
                t0 = max(t0, q / p)
            else:
                t1 = min(t1, q / p)
        if t0 >= t1:
            continue
        start, end = (a + d * t0).round().astype(int).tolist(), (a + d * t1).round().astype(int).tolist()
        if now and now[-1] == start:
            now.append(end)
        else:
            if len(now) > 1:
                pieces.append(now)
            now = [start, end]
    return pieces + ([now] if len(now) > 1 else [])


def around(atlas: Atlas, lon: float, lat: float) -> dict:
    at = Local(lon, lat)
    dx, dy = HALF / at.mx, HALF / M_PER_DEG
    box = (lon - dx, lat - dy, lon + dx, lat + dy)
    pieces = lambda lines, i: clip(at.path(lines.parts[i]), HALF)
    lines = [
        {"kv": float(atlas.line_kv[i]), "path": p}
        for i in atlas.lines.within(*box)
        if atlas.line_on[i]
        for p in pieces(atlas.lines, i)
    ]
    near = np.nonzero((np.abs(atlas.sub_xy[:, 0] - lon) < dx) & (np.abs(atlas.sub_xy[:, 1] - lat) < dy))[0]
    subs = [
        {"at": at.xz(*atlas.sub_xy[i]), "kv": max(float(atlas.sub_kv[i]), 0), "name": atlas.sub_name[i]} for i in near
    ]
    return {
        "half": HALF,
        "lines": lines,
        "subs": subs,
        "highways": [p for i in atlas.highways.within(*box) for p in pieces(atlas.highways, i)],
        "rail": [p for i in atlas.rail.within(*box) for p in pieces(atlas.rail, i)],
    }
