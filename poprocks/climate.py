"""Sun and air temperature for a typical day of each month, from NASA POWER (scripts/build_climate.py).

NASA counts hours in even slices of the globe, 15 degrees each. People and utility bills go by the
clock on the wall, so `at` moves every month over to it, daylight saving included."""

from __future__ import annotations

import json
import math
from datetime import datetime
from functools import cached_property
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from poprocks.atlas import APP_DATA


class Climate:
    def __init__(self, path: Path = APP_DATA / "climate.json"):
        self.path = path

    @cached_property
    def grid(self) -> dict:
        c = json.loads(self.path.read_bytes())
        shape = (c["rows"], c["cols"], 12, 24)
        return {
            **c,
            "sun": np.asarray(c["sun"], float).reshape(shape),
            "air": np.asarray(c["air"], float).reshape(shape),
            "dull": np.asarray(c["dull"], float).reshape(shape[:3]) / 100,
        }

    @cached_property
    def zones(self) -> dict:
        """Time zone by county (scripts/build_zones.py)."""
        z = json.loads((self.path.parent / "zones.json").read_bytes())
        return {key: z["zones"][i] for key, i in z["counties"].items()}

    def _cell(self, lon: float, lat: float) -> tuple[int, int]:
        g = self.grid
        row, col = round(lat - g["lat0"]), round(lon - g["lon0"])
        return int(np.clip(row, 0, g["rows"] - 1)), int(np.clip(col, 0, g["cols"] - 1))

    def dull(self, lon: float, lat: float) -> np.ndarray:
        """How much of a typical day's sun is left on a dull one, by month. One day in ten is darker still."""
        return self.grid["dull"][self._cell(lon, lat)]

    def at(self, lon: float, lat: float, county: str | None = None) -> tuple[np.ndarray, np.ndarray]:
        """Sunlight on flat ground (W a square meter) and air temperature (C), 12 months by 24 hours of clock time."""
        g, (r, c) = self.grid, self._cell(lon, lat)
        slice_ = math.floor((g["lon0"] + c) / 15 + 0.5)  # round() sends a tie to the even hour, which NASA doesn't
        zone = self.zones.get(county or "")
        ahead = [
            round(datetime(2026, m, 15, 12, tzinfo=ZoneInfo(zone)).utcoffset().total_seconds() / 3600) - slice_
            if zone
            else 0
            for m in range(1, 13)
        ]
        turn = lambda a: np.stack([np.roll(day, n) for day, n in zip(a[r, c], ahead)])
        return turn(g["sun"]), turn(g["air"])
