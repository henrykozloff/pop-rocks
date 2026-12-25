"""A plant's energy over a typical day of each month, hour by hour: what it uses, what its roof
makes, what a battery moves, and what is left for the grid to bring.

The load is the plant at its peak (poprocks/plants.py), split by system. A service has to carry the busiest hour of any
day, so every hour is drawn as one, and only the building air moves, which works harder as it gets hot outside. A year's
electricity counts the quieter hours too: it is the peak divided by the kind's `swing`. Heating isn't counted, because
US plants mostly heat with gas. The sun and the air come from NASA POWER (poprocks/climate.py).
"""

from __future__ import annotations

import math

import numpy as np

from poprocks import service
from poprocks.plants import KINDS, MARGIN, SQM_PER_SQFT, STORAGE_WATTS, SYSTEMS, run_watts, tidy

# Roof solar, with the standard assumptions NREL's PVWatts uses for a flat commercial roof
ROOF_SHARE = 0.46  # of a big roof ends up under panels: 66% of it suits them, and they fill 70% of that (NREL, 2016)
PANEL = 0.2  # of the sunlight a panel turns into power
LOSSES = 0.83  # of that which reaches the building, after dust, wiring and the inverter
HEAT_LOSS = 0.004  # lost for every degree a panel runs past 25 C
PANEL_RISE = 0.03  # degrees a panel sits above the air for every watt a square meter of sun
# The battery
BATTERY_HOURS = 4  # it holds this many hours of the plant's running load
ROUND_TRIP = 0.88  # of what goes in that comes back out
COOL_FROM, COOL_FULL = 12, 37  # outside air in C: where cooling starts, and where it runs flat out
COOL_PULL = 0.8  # how much more the building air takes at its hardest than with no cooling at all
# What that makes it take over a year, for the average square foot of all the buildings in the app. The surveys the loads
# come from are national averages, so a hot place takes more than they say and a cold one less
USUAL_PULL = 1.169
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
    """MW by month, hour and system. The building air takes its share of the load over a year in the average climate."""
    share = KINDS[kind]["shares"]
    out = np.stack([np.full((12, 24), mw * share[s]) for s in SYSTEMS], -1)
    pull = 1 + COOL_PULL * np.clip((air - COOL_FROM) / (COOL_FULL - COOL_FROM), 0, 1)
    out[..., list(SYSTEMS).index("air")] = mw * share["air"] * pull / USUAL_PULL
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


def split(kind: str, mw: float, air: np.ndarray, sqft: float, named=False) -> tuple[np.ndarray, np.ndarray]:
    """MW by month and hour: what the building takes as plain storage, and what automating the whole floor adds.
    Any part of the floor that isn't automated goes on being a warehouse. A client who `named` the service they need has
    counted all of that in already, so 2,000 of their 4,000 amps is half."""
    load = loads(kind, mw, air).sum(-1)
    plain = np.minimum(0 if named else STORAGE_WATTS * sqft / 1e6, load)
    return plain, load - plain


def peak(kind: str, ask: float, air: np.ndarray) -> float:
    return float(loads(kind, ask / MARGIN, air).sum(-1).max())


def running(
    kind: str, sqft: float, sun: np.ndarray, air: np.ndarray, ask: float, cap: float, helped=False, named=False
) -> float:
    """The share of the floor a service can run, by itself or `helped` by roof solar and a battery."""
    plain, floor = split(kind, ask / MARGIN, air, sqft, named)
    if not helped:
        return service.share(plain, floor, np.zeros((12, 24)), cap, 0, 0, ROUND_TRIP)
    size = tidy(ask / MARGIN * BATTERY_HOURS)
    return service.share(plain, floor, solar_mw(sqft, sun, air), cap, size, size / BATTERY_HOURS, ROUND_TRIP)


def hardest(kind: str, air: np.ndarray) -> np.ndarray:
    """How far the hottest hour of the year goes over the load a plant is sized by, in every climate of `air`."""
    return np.array([loads(kind, 1, a.reshape(12, 24)).sum(-1).max() for a in air])


def shares(
    kind: str, sqft: np.ndarray, cell: np.ndarray, air: np.ndarray, cap: np.ndarray, wants: float | None = None
) -> np.ndarray:
    """`running` for every building in the country at once, with no help. `air` has one climate a row, 288 hours
    each, `cell` says which row each building is in, and `cap` is what its service carries. `wants` is what the client
    says the whole floor takes in its hottest hour, in MW, when they have said."""
    # Watts a square foot
    rate = wants * 1e6 / hardest(kind, air)[cell] / sqft if wants else run_watts(kind, sqft)
    year = np.array([loads(kind, 1, a.reshape(12, 24)).sum(-1).ravel() for a in air])
    # The tightest hour decides. For any amount of room it is one of the hottest, so the top few are enough to look at
    load = -np.sort(-year, axis=1)[:, :4][cell]
    plain = 0 if wants else np.minimum((STORAGE_WATTS / rate)[:, None], load)
    room = (cap * 1e6 / (sqft * rate))[:, None]
    # A client can want so little that plain storage takes as much
    more = np.maximum(load - plain, 1e-9)
    return np.clip(np.where(room >= load, 1, (room - plain) / more).min(1), 0, 1)


def strain(
    kind: str, sqft: np.ndarray, cell: np.ndarray, air: np.ndarray, cap: np.ndarray, wants: float | None = None
) -> np.ndarray:
    """What the whole floor would take in its hottest hour, as a share of what each building's service carries."""
    return (wants or sqft * run_watts(kind, sqft) / 1e6 * hardest(kind, air)[cell]) / cap


def plan(
    kind: str,
    sqft: float,
    sun: np.ndarray,
    air: np.ndarray,
    cents: float | None,
    ask: float,
    cap: float | None = None,
    dull: np.ndarray | None = None,
    big: float | None = None,
    hourly: bool = True,
    named: bool = False,
) -> dict:
    """The whole year for four versions of the site: with and without solar, with and without a battery.
    `ask` is the MW asked of the utility, which leaves the plant's running load some room. `cap` is the most
    the building's service can carry, if there is one. Then only as much of the floor runs as fits under it, and on
    a cloudy day too: `dull` is the share of a typical day's sun that is left on one, by month. `big` is what the
    service that runs the whole floor would carry, and gives the same four versions once more. A list of buildings
    only shows shares, so it leaves out the battery's hour by hour work with `hourly`. `named` is for a client who said
    themselves how much they need."""
    mw = ask / MARGIN
    load = loads(kind, mw, air)
    plain, floor = split(kind, mw, air, sqft, named)
    everything = plain + floor
    roof = solar_mw(sqft, sun, air)
    size = tidy(mw * BATTERY_HOURS)
    low = roof if dull is None else roof * np.asarray(dull)[:, None]
    fits = lambda sun, store, cap=cap: service.share(plain, floor, sun, cap, store, store / BATTERY_HOURS, ROUND_TRIP)
    if cap is not None:
        # The smallest battery that gets as far as the biggest one worth looking at
        far = fits(low, size)
        size = next(s for n in range(1, 11) if fits(low, s := tidy(size * n / 10)) >= far - 0.005 or n == 10)
    starved = cap is not None and float(plain.max()) > cap  # too small even for a plain warehouse
    year = lambda a: float((a.sum(1) * DAYS).sum())
    cases = {}
    help_ = (("grid", 0, 0), ("solar", 1, 0), ("battery", 0, 1), ("both", 1, 1))
    versions = [(name, *on, cap) for name, *on in help_]
    if cap is not None and fits(0 * roof, 0) >= service.ALL:  # it needs no bigger one
        big = None
    if big is not None:
        versions += [(f"big {name}", *on, big) for name, *on in help_]
    # The smallest service sold that runs the whole floor once the roof and the biggest battery worth it help
    lean, full = None, tidy(mw * BATTERY_HOURS)
    # Where the roof and battery can't do it all on the service it has, the smallest one they could
    if cap is not None and big is not None and fits(low, size) < service.ALL:
        more = [a for a in service.SIZES if service.mw_of(a) > cap]
        lean = next((a for a in more if fits(low, full, service.mw_of(a)) >= service.ALL), None)
    for name, has_sun, has_battery, cap_ in versions:
        run = 1.0
        if cap_ is not None:
            run = fits(low * has_sun, size * has_battery, cap_)
        total = plain + floor * run
        dim = starved and cap_ == cap and run == 0
        if dim:  # it can't draw more than the service and the roof bring, with nothing left to charge a battery
            total = np.minimum(total, cap_ + roof * has_sun)
        net = total - roof * has_sun
        flow = battery(net, size) if hourly and has_battery and size and not dim else np.zeros((12, 24))
        grid = net - flow
        if cap_ is not None:  # sun the service can't send back out goes to waste
            grid = np.maximum(grid, -cap_)
        # A year is made of ordinary hours. The roof and the battery meet those, not the peak
        usual = total / KINDS[kind]["swing"]
        left = usual - roof * has_sun - flow
        lost = np.maximum(-cap_ - left, 0) if cap_ is not None else np.zeros((12, 24))
        bought, sold, used = year(np.maximum(left, 0)), year(np.maximum(-left - lost, 0)), year(usual)
        cases[name] = {
            "share": run,
            "load": _round(total),
            "grid": _round(grid),
            "battery": _round(flow),
            "peak_mw": tidy(grid.max()),
            "peak_month": MONTHS[int(grid.max(1).argmax())],
            "bought_mwh": round(bought),
            "sold_mwh": round(sold),
            "wasted_mwh": round(year(lost)),
            "own_share": round(100 * (1 - bought / used)) if used else 0,
            "cost": round(bought * 1000 * cents / 100) if cents else None,
        }
    return {
        "mw": tidy(mw),
        "ask_mw": ask,
        "peak_mw": tidy(everything.max()),
        "need_mw": float(everything.max()),
        "cap_mw": cap,
        "big_mw": big,
        "lean_amps": lean,
        "starved": starved,
        "systems": list(SYSTEMS),
        "names": KINDS[kind]["systems"],
        "load": _round(load),
        "solar": _round(roof),
        "air": np.round(air).astype(int).tolist(),
        "solar_peak_mw": tidy(roof.max()),
        "solar_mwp": tidy(sqft * SQM_PER_SQFT * ROOF_SHARE * PANEL / 1000),
        "battery_mwh": size,
        "battery_mw": tidy(size / BATTERY_HOURS),
        "used_mwh": round(year(everything) / KINDS[kind]["swing"]),
        "cases": cases,
    }


def _round(a: np.ndarray) -> list:
    return np.round(a, 3).tolist()
