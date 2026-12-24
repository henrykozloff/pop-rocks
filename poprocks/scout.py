"""Ranks sites for one factory: can the grid feed it, is there room, who could work there, what will
power cost, can trucks and trains reach it, and does the place look like where factories already are."""

from __future__ import annotations

import math

from poprocks import power
from poprocks.atlas import miles_between
from poprocks.plants import acres_needed

WEIGHTS = {"power": 35, "land": 15, "people": 15, "price": 15, "freight": 10, "record": 10}
PART_NAMES = {
    "power": "Power",
    "land": "Land",
    "people": "Factory workers nearby",
    "price": "Power price",
    "freight": "Freight",
    "record": "Looks like factory land",
}
BIGGEST_SQUARE = 350  # acres. The land search stops measuring there, so a site that big may be bigger
ENOUGH = 0.95  # of the acres a plant wants is close enough to count as room for it
BROKEN = 0.15  # below this the land or the power fails, and nothing else makes up for it
PICKS = 24
SLOPE = {"Flat": 1, "Gentle slopes": 0.8, "Rolling": 0.4, "Steep": 0.1}


def ramp(value: float, best: float, worst: float) -> float:
    """1 at `best`, 0 at `worst`, a straight line between."""
    return max(0.0, min(1.0, (value - worst) / (best - worst)))


def score(site: dict, mw: float, sqft: float) -> dict:
    """0 to 100 in six parts, plus the power answer behind the biggest one."""
    grid = site["grid"]
    answer = power.answer(grid, mw)
    sub = power.source(grid, mw)
    parts = {
        "power": power_value(grid, mw, answer["level"], sub),
        "land": land_value(site, sqft),
        "people": ramp(math.log10(max(site["people"], 1)), math.log10(60_000), math.log10(3_000)),
        "price": ramp(site["cents"], 5, 16) if site["cents"] else 0.5,
        "freight": 0.6 * ramp(site["highway_mi"], 1, 25) + 0.4 * ramp(site["rail_mi"], 0.25, 10),
        "record": site["record"] / 100,
    }
    total = sum(WEIGHTS[k] * v for k, v in parts.items())
    if min(parts["power"], parts["land"]) < BROKEN:
        total /= 2
    return {
        "score": round(total),
        "answer": answer,
        "supply_mi": sub["mi"] if sub else None,
        "supply_kv": sub["kv"] if sub else None,
        "supply_tap": bool(sub and sub.get("tap")),
        "parts": [{"id": k, "name": PART_NAMES[k], "value": round(100 * v)} for k, v in parts.items()],
    }


def power_value(grid: dict, mw: float, level: str, sub: dict | None) -> float:
    close = ramp(sub["mi"], 0.5, 5) if sub else 0
    if level == "no":
        return 0
    if level == "maybe":
        return 0.3 + 0.15 * close
    # A second substation can keep the plant running when the first one trips
    twice, backup = power.answer(grid, 2 * mw)["level"] == "yes", power.backup(grid, mw)
    return 0.6 + 0.2 * close + 0.1 * twice + 0.1 * bool(backup)


def land_value(site: dict, sqft: float) -> float:
    if site.get("acres"):
        value = (
            0.45 * ramp(site["slope"], 0, 3)
            + 0.3 * ramp(site["industrial_mi"], 0.25, 5)
            + 0.25 * ramp(site["acres"] / acres_needed(sqft), 3, 0.8)
        )
        return value * (0.4 if site["flood"] else 1) * (0.6 if site["zoning"] else 1)
    # A spot nobody measured a clear square for: how open and flat the half mile around it is
    land = site["land"]
    return 0 if land["protected"] or land["water"] else land["open"] * SLOPE[land["steep"]]


def fits(site: dict, sqft: float) -> bool:
    """Has the room, or is as big as anything was measured, which is all anyone knows about it."""
    return site["acres"] >= min(ENOUGH * acres_needed(sqft), BIGGEST_SQUARE)


def rank(
    sites: list[dict],
    mw: float,
    sqft: float,
    states: list[str] | None = None,
    near: tuple[float, float] | None = None,
    reach_mi: float = 60,
    keep: int = PICKS,
) -> dict:
    """The best sites in the country, some states, or a circle around a town, spread out so the list isn't one county."""
    pool = [s for s in sites if not states or s["state"] in states]
    if near:
        pool = [s for s in pool if miles_between(near[0], near[1], s["lon"], s["lat"]) <= reach_mi]
    room = [s for s in pool if fits(s, sqft)]
    rated = [{**s, **score(s, mw, sqft)} for s in room]
    powered = [s for s in rated if s["answer"]["level"] != "no"]
    # Miles between two picks, and how many one state can have
    gap, per_state = (
        (6, keep) if near else (15, keep) if states and len(states) == 1 else (40, 5) if states else (70, 2)
    )
    picks, counts = [], {}
    for s in sorted(powered, key=lambda s: (-power.RANK[s["answer"]["level"]], -s["score"])):
        if counts.get(s["state"], 0) >= per_state or any(
            miles_between(p["lon"], p["lat"], s["lon"], s["lat"]) < gap for p in picks
        ):
            continue
        counts[s["state"]] = counts.get(s["state"], 0) + 1
        picks.append(s)
        if len(picks) == keep:
            break
    return {
        "checked": len(pool),
        "room": len(room),
        "powered": sum(s["answer"]["level"] == "yes" for s in rated),
        "picks": picks,
    }


def compass(lon1, lat1, lon2, lat2) -> str:
    east, north = (lon2 - lon1) * math.cos(math.radians(lat1)), lat2 - lat1
    return ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"][
        round(math.degrees(math.atan2(east, north)) / 45) % 8
    ]
