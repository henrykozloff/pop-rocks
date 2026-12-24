"""Builds data/app/climate.json: the sun and the outside air for a typical day, by hour and month, and how much of
that sun is left on a dull day.

Source: NASA POWER on AWS (the project's own bucket), local solar time.
  sun   CERES SYN1deg, light on flat ground, watts a square meter, 1 degree cells
  dull  the same daily light, 2001 to September 2026. One day in ten is darker than this share of the month's average, in percent
  air   MERRA-2, temperature two meters up, Celsius, about half a degree, sampled at the same cells

Usage (from the repo root):  python scripts/build_climate.py
"""

from __future__ import annotations

import itertools
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from numcodecs import Blosc

OUT = Path(__file__).resolve().parents[1] / "data" / "app" / "climate.json"
BASE = "https://nasa-power.s3.us-west-2.amazonaws.com"
LATS, LONS = np.arange(24.5, 50), np.arange(-124.5, -66)
MONTHS = 12


def read(
    store: str, name: str, shape: tuple[int, int, int], chunk: tuple[int, int], y: np.ndarray, x: np.ndarray
) -> np.ndarray:
    """The months by lat by lon values of one array, downloading only the chunks the cells fall in."""
    out = np.zeros((MONTHS, len(y), len(x)), np.float32)
    for cy in np.unique(y // chunk[0]):
        for cx in np.unique(x // chunk[1]):
            raw = urllib.request.urlopen(f"{BASE}/{store}/{name}/0.{cy}.{cx}", timeout=60).read()
            a = np.frombuffer(Blosc().decode(raw), "<f4").reshape(shape[0], *chunk) / 100 + 1000
            iy, ix = np.nonzero(y // chunk[0] == cy)[0], np.nonzero(x // chunk[1] == cx)[0]
            out[np.ix_(range(MONTHS), iy, ix)] = a[:MONTHS][:, y[iy] % chunk[0]][:, :, x[ix] % chunk[1]]
    return out


def dull(y: np.ndarray, x: np.ndarray) -> np.ndarray:
    """For every month and cell, the daily light that nine days in ten beat, as a share of the average day's."""
    store, name = "syn1deg/temporal/power_syn1deg_daily_temporal_lst.zarr", "ALLSKY_SFC_SW_DWN"
    days, long, (cy, cx) = 10593, 4000, (10, 15)

    def piece(at: tuple[int, int, int]) -> tuple[tuple, np.ndarray]:
        raw = urllib.request.urlopen(f"{BASE}/{store}/{name}/{'.'.join(map(str, at))}", timeout=120).read()
        return at, np.frombuffer(Blosc().decode(raw), "<f4").reshape(long, cy, cx) / 100 + 1000

    light = np.full((days, len(y), len(x)), np.nan, np.float32)
    parts = itertools.product(range(-(-days // long)), np.unique(y // cy), np.unique(x // cx))
    with ThreadPoolExecutor(12) as pool:
        for (t, j, i), a in pool.map(piece, parts):
            iy, ix = np.nonzero(y // cy == j)[0], np.nonzero(x // cx == i)[0]
            some = a[: min(long, days - t * long)][:, y[iy] % cy][:, :, x[ix] % cx]
            light[np.ix_(range(t * long, t * long + len(some)), iy, ix)] = some
    light[(light < 0) | (light > 600)] = np.nan  # the days it has no reading for
    month = (np.datetime64("2000-12-31") + np.arange(days)).astype("datetime64[M]").astype(int) % 12
    by = [light[month == m] for m in range(MONTHS)]
    return np.stack([np.nanpercentile(a, 10, axis=0) / np.nanmean(a, axis=0) for a in by])


def main():
    sun_y, sun_x = np.round(LATS + 89.5).astype(int), np.round(LONS + 179.5).astype(int)
    air_y, air_x = np.round((LATS + 90) * 2).astype(int), np.round((LONS + 180) / 0.625).astype(int)
    sun_store = "syn1deg/temporal/power_syn1deg_climatology_temporal_lst.zarr"
    air_store = "merra2/temporal/power_merra2_climatology_temporal_lst.zarr"
    with ThreadPoolExecutor(12) as pool:
        sun = list(
            pool.map(
                lambda h: read(sun_store, f"ALLSKY_SFC_SW_DWN_{h:02d}", (13, 180, 360), (45, 45), sun_y, sun_x),
                range(24),
            )
        )
        air = list(
            pool.map(lambda h: read(air_store, f"T2M_{h:02d}", (13, 361, 576), (30, 30), air_y, air_x), range(24))
        )
    # hour, month, lat, lon  ->  lat, lon, month, hour
    sun, air = (np.nan_to_num(np.stack(a)).transpose(2, 3, 1, 0) for a in (sun, air))
    dark = np.nan_to_num(dull(sun_y, sun_x), nan=0.3).transpose(1, 2, 0)
    OUT.write_text(
        json.dumps(
            {
                "source": "NASA POWER climatology (CERES SYN1deg and MERRA-2)",
                "url": "https://power.larc.nasa.gov/",
                "lat0": 24.5,
                "lon0": -124.5,
                "rows": len(LATS),
                "cols": len(LONS),
                "sun": np.round(sun).astype(int).clip(0).ravel().tolist(),
                "dull": np.round(100 * dark).astype(int).clip(0, 100).ravel().tolist(),
                "air": np.round(air).astype(int).ravel().tolist(),
            },
            separators=(",", ":"),
        )
    )
    i, j = 33 - 24, 124 - 97
    print(
        f"{OUT.name} {OUT.stat().st_size / 1e6:.1f} MB. Near Dallas in July: noon sun {sun[i, j, 6, 12]:.0f} W/m2, 3 pm air {air[i, j, 6, 15]:.0f} C, daily {sun[i, j, 6].sum() / 1000:.1f} kWh/m2, dull days {dark[i, j].round(2)}"
    )


if __name__ == "__main__":
    main()
