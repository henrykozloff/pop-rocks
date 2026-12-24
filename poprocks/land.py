"""What the ground is like under any spot in the country, from half mile cells (scripts/build_land.py)."""

from __future__ import annotations

import math
from functools import cached_property
from pathlib import Path

import numpy as np

from poprocks.atlas import APP_DATA

STEEP = ("Flat", "Gentle slopes", "Rolling", "Steep")  # up to 2.5, 5 and 10 percent, then more


class Land:
    def __init__(self, path: Path = APP_DATA / "land.npz"):
        self.path = path

    @cached_property
    def file(self) -> dict:
        with np.load(self.path) as f:
            return {k: f[k] for k in f.files}

    def at(self, lon: float, lat: float, reach_mi: float = 0.6) -> dict:
        """The cells within about half a mile, read together."""
        f = self.file
        per, cells = int(f["per"]), f["cells"]
        r, c = int((float(f["north"]) - lat) * per), int((lon - float(f["west"])) * per)
        dr = max(1, round(reach_mi / 69 * per))
        dc = max(1, round(reach_mi / 69 * per / math.cos(math.radians(lat))))
        near = cells[max(r - dr, 0) : r + dr + 1, max(c - dc, 0) : c + dc + 1]
        blocked = (near >> 5) & 1
        open_share = np.where(blocked, 0, ((near & 7) + 0.5) / 8)
        return {
            "open": round(float(open_share.mean()), 2),
            "steep": STEEP[int(np.round(((near >> 3) & 3).mean()))],
            "protected": bool(blocked.mean() > 0.5),
            "water": bool(((near >> 6) & 1).mean() > 0.5),
        }
