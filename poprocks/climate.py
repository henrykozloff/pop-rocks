"""Sun and air temperature for a typical day of each month, from NASA POWER (scripts/build_climate.py).

NASA counts hours in even slices of the globe, 15 degrees each. People and utility bills go by the
clock on the wall, so `at` moves every month over to it, daylight saving included."""

from __future__ import annotations

import json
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
        c = json.loads(self.path.read_text())
        shape = (c["rows"], c["cols"], 12, 24)
        return {
            **c,
            "sun": np.asarray(c["sun"], float).reshape(shape),
            "air": np.asarray(c["air"], float).reshape(shape),
        }

    @cached_property
    def zones(self) -> dict:
        """Time zone by county (scripts/build_zones.py)."""
        z = json.loads((self.path.parent / "zones.json").read_text())
        return {key: z["zones"][i] for key, i in z["counties"].items()}

    def at(self, lon: float, lat: float, county: str | None = None) -> tuple[np.ndarray, np.ndarray]:
        """Sunlight on flat ground (W a square meter) and air temperature (C), 12 months by 24 hours of clock time."""
        g = self.grid
        r = int(np.clip(round(lat - g["lat0"]), 0, g["rows"] - 1))
        c = int(np.clip(round(lon - g["lon0"]), 0, g["cols"] - 1))
        slice_ = round((g["lon0"] + c) / 15)
        zone = self.zones.get(county or "")
        ahead = [
            round(datetime(2026, m, 15, 12, tzinfo=ZoneInfo(zone)).utcoffset().total_seconds() / 3600) - slice_
            if zone
            else 0
            for m in range(1, 13)
        ]
        turn = lambda a: np.stack([np.roll(day, n) for day, n in zip(a[r, c], ahead)])
        return turn(g["sun"]), turn(g["air"])
