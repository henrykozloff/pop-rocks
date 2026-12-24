"""A plant's energy over a typical day of each month, hour by hour: what it uses, what its roof
makes, what a battery moves, and what is left for the grid to bring.

The load is the plant's running load (poprocks/plants.py), split by system. Everything runs flat out
around the clock except the building air, which works harder as it gets hot outside. Heating isn't
counted, because US plants mostly heat with gas. The sun and the air come from NASA POWER
(poprocks/climate.py).
"""

from __future__ import annotations

import math

import numpy as np

from poprocks.plants import KINDS, MARGIN, SQM_PER_SQFT, SYSTEMS, tidy

# Roof solar, with the standard assumptions NREL's PVWatts uses for a flat commercial roof
ROOF_SHARE = 0.6  # of the roof that panels can cover, after walkways, air handlers and skylights
PANEL = 0.2  # of the sunlight a panel turns into power
LOSSES = 0.83  # of that which reaches the building, after dust, wiring and the inverter
HEAT_LOSS = 0.004  # lost for every degree a panel runs past 25 C
PANEL_RISE = 0.03  # degrees a panel sits above the air for every watt a square meter of sun
# The battery
BATTERY_HOURS = 4  # it holds this many hours of the plant's running load
ROUND_TRIP = 0.88  # of what goes in that comes back out
COOL_FROM, COOL_FULL = 12, 37  # outside air in C: where cooling starts, and where it runs flat out
COOL_PULL = 0.8  # how much more the building air takes at its hardest than with no cooling at all
DAYS = np.array([31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def loads(kind: str, mw: float, air: np.ndarray) -> np.ndarray:
    """MW by month, hour and system. Over the year the building air averages its share of the load."""
    share = KINDS[kind]["shares"]
    out = np.stack([np.full((12, 24), mw * share[s]) for s in SYSTEMS], -1)
    pull = 1 + COOL_PULL * np.clip((air - COOL_FROM) / (COOL_FULL - COOL_FROM), 0, 1)
    out[..., list(SYSTEMS).index("air")] = mw * share["air"] * pull / float((pull.mean(1) * DAYS).sum() / DAYS.sum())
    return out


def solar_mw(sqft: float, sun: np.ndarray, air: np.ndarray) -> np.ndarray:
    hot = np.maximum(air + PANEL_RISE * sun - 25, 0)
    return sqft * SQM_PER_SQFT * ROOF_SHARE * sun * PANEL * LOSSES * (1 - HEAT_LOSS * hot) / 1e6


def battery(net: np.ndarray, size: float) -> np.ndarray:
    """What the battery gives each hour (below zero when it charges), one row a month. It cuts the tops
    off the day and fills the bottoms, so spare sun goes in first and the grid's peak comes out lowest."""
    power, keep = size / BATTERY_HOURS, math.sqrt(ROUND_TRIP)
    n = np.asarray(net, float)
    halfway = lambda lo, hi: (lo + hi) / 2
    low, high = n.mean(1, keepdims=True), n.max(1, keepdims=True)
    best = np.zeros_like(n)
    for _ in range(16):
        cap = halfway(low, high)
        out = np.clip(n - cap, 0, power)
        need = out.sum(1, keepdims=True) / ROUND_TRIP  # what has to go in for that to come out
        f_lo, f_hi = n.min(1, keepdims=True), cap  # the level the bottoms are filled to
        for _ in range(16):
            fill = halfway(f_lo, f_hi)
            enough = np.clip(fill - n, 0, power).sum(1, keepdims=True) >= need
            f_lo, f_hi = np.where(enough, f_lo, fill), np.where(enough, fill, f_hi)
        flow = out - np.clip(f_hi - n, 0, power)
        level = np.cumsum(np.where(flow > 0, -flow / keep, -flow * keep), axis=1)
        fits = (
            (np.ptp(level, axis=1, keepdims=True) <= size)
            & (np.abs(level[:, -1:]) < 0.002 * size)
            & (n - out <= cap + 1e-9).all(1, keepdims=True)
        )
        best, high, low = np.where(fits, flow, best), np.where(fits, cap, high), np.where(fits, low, cap)
    return best


def plan(kind: str, sqft: float, sun: np.ndarray, air: np.ndarray, cents: float | None, ask: float) -> dict:
    """The whole year for four versions of the site: with and without solar, with and without a battery.
    `ask` is the MW asked of the utility, which leaves the plant's running load some room."""
    mw = ask / MARGIN
    load = loads(kind, mw, air)
    total = load.sum(-1)
    roof = solar_mw(sqft, sun, air)
    size = tidy(mw * BATTERY_HOURS)
    year = lambda a: float((a.sum(1) * DAYS).sum())
    cases = {}
    for name, has_sun, has_battery in (("grid", 0, 0), ("solar", 1, 0), ("battery", 0, 1), ("both", 1, 1)):
        net = total - roof * has_sun
        flow = battery(net, size) if has_battery and size else np.zeros((12, 24))
        grid = net - flow
        bought, sold = year(np.maximum(grid, 0)), year(np.maximum(-grid, 0))
        cases[name] = {
            "grid": _round(grid),
            "battery": _round(flow),
            "peak_mw": tidy(grid.max()),
            "peak_month": MONTHS[int(grid.max(1).argmax())],
            "bought_mwh": round(bought),
            "sold_mwh": round(sold),
            "own_share": round(100 * (1 - bought / year(total))),
            "cost": round(bought * 1000 * cents / 100) if cents else None,
        }
    return {
        "mw": tidy(mw),
        "ask_mw": ask,
        "peak_mw": tidy(total.max()),
        "systems": list(SYSTEMS),
        "names": KINDS[kind]["systems"],
        "load": _round(load),
        "solar": _round(roof),
        "air": np.round(air).astype(int).tolist(),
        "solar_mwp": tidy(sqft * SQM_PER_SQFT * ROOF_SHARE * PANEL / 1000),
        "battery_mwh": size,
        "battery_mw": tidy(size / BATTERY_HOURS),
        "used_mwh": round(year(total)),
        "cases": cases,
    }


def _round(a: np.ndarray) -> list:
    return np.round(a, 3).tolist()
