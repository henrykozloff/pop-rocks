"""Sun and air temperature for a typical day of each month, from NASA POWER (scripts/build_climate.py)."""
from __future__ import annotations

import json
from functools import cached_property
from pathlib import Path

import numpy as np

from poprocks.atlas import APP_DATA

SOURCE = {"name": "NASA POWER hourly climatology", "short": "NASA POWER", "url": "https://power.larc.nasa.gov/"}


class Climate:
    def __init__(self, path: Path = APP_DATA / "climate.json"):
        self.path = path

    @cached_property
    def grid(self) -> dict:
        c = json.loads(self.path.read_text())
        shape = (c["rows"], c["cols"], 12, 24)
        return {**c, "sun": np.asarray(c["sun"], float).reshape(shape), "air": np.asarray(c["air"], float).reshape(shape)}

    def at(self, lon: float, lat: float) -> tuple[np.ndarray, np.ndarray]:
        """Sunlight on flat ground (W a square meter) and air temperature (C), 12 months by 24 local hours."""
        g = self.grid
        r = int(np.clip(round(lat - g["lat0"]), 0, g["rows"] - 1))
        c = int(np.clip(round(lon - g["lon0"]), 0, g["cols"] - 1))
        return g["sun"][r, c], g["air"][r, c]
