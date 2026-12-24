"""Ranks sites for one factory: can the grid feed it, is there room, what will power cost, can trucks
and trains reach it, and does the place look like where factories already work."""
from __future__ import annotations

import math

from poprocks import power
from poprocks.atlas import miles_between
from poprocks.plants import acres_needed

WEIGHTS = {"power": 35, "land": 20, "price": 15, "freight": 15, "record": 15}
PART_NAMES = {"power": "Power", "land": "Land", "price": "Power price", "freight": "Freight", "record": "Track record"}


def ramp(value: float, best: float, worst: float) -> float:
    """1 at `best`, 0 at `worst`, a straight line between."""
    return max(0.0, min(1.0, (value - worst) / (best - worst)))


def score(site: dict, mw: float, sqft: float) -> dict:
    """0 to 100 in five parts, plus the power answer behind the biggest one."""
    grid = site["grid"]
    answer = power.answer(grid, mw)
    sub = power.supply(grid, mw)
    close = ramp(sub["mi"], 0.5, 5) if sub else 0
    # Room to grow: would the grid here still say yes to four times as much?
    grow = {"yes": 1, "maybe": 0.5, "no": 0}[power.answer(grid, 4 * mw)["level"]]
    parts = {
        "power": {"yes": 0.6 + 0.2 * close + 0.2 * grow, "maybe": 0.3 + 0.15 * close, "no": 0}[answer["level"]],
        "land": land_value(site, sqft),
        "price": ramp(site["cents"] or 10, 5, 16),
        "freight": 0.6 * ramp(site["highway_mi"], 1, 25) + 0.4 * ramp(site["rail_mi"], 0.25, 10),
        "record": site["record"] / 100,
    }
    total = sum(WEIGHTS[k] * v for k, v in parts.items())
    return {"score": round(total), "answer": answer, "supply_mi": sub["mi"] if sub else None, "supply_kv": sub["kv"] if sub else None,
            "parts": [{"id": k, "name": PART_NAMES[k], "value": round(100 * v)} for k, v in parts.items()]}


def land_value(site: dict, sqft: float) -> float:
    if site.get("acres"):
        return 0.45 * ramp(site["slope"], 0, 3) + 0.3 * ramp(site["industrial_mi"], 0.25, 5) + 0.25 * ramp(site["acres"] / acres_needed(sqft), 3, 0.8)
    # A spot nobody measured a clear square for: how open and flat the half mile around it is
    land = site["land"]
    return 0 if land["protected"] or land["water"] else land["open"] * {"Flat": 1, "Gentle slopes": 0.8, "Rolling": 0.4, "Steep": 0.1}[land["steep"]]


def fits(site: dict, sqft: float) -> bool:
    return site["acres"] >= 0.95 * acres_needed(sqft)


def rank(sites: list[dict], mw: float, sqft: float, state: str | None = None, near: tuple[float, float] | None = None,
         reach_mi: float = 60, keep: int = 24) -> dict:
    """The best sites in the country, a state, or a circle around a town, spread out so the list isn't one county."""
    pool = [s for s in sites if state is None or s["state"] == state]
    if near:
        pool = [s for s in pool if miles_between(near[0], near[1], s["lon"], s["lat"]) <= reach_mi]
    room = [s for s in pool if fits(s, sqft)]
    rated = [{**s, **score(s, mw, sqft)} for s in room]
    powered = [s for s in rated if s["answer"]["level"] != "no"]
    gap, per_state = (6, keep) if near else (15, keep) if state else (70, 2)
    picks, counts = [], {}
    for s in sorted(powered, key=lambda s: (-power.RANK[s["answer"]["level"]], -s["score"])):
        if counts.get(s["state"], 0) >= per_state or any(miles_between(p["lon"], p["lat"], s["lon"], s["lat"]) < gap for p in picks):
            continue
        counts[s["state"]] = counts.get(s["state"], 0) + 1
        picks.append(s)
        if len(picks) == keep:
            break
    picks.sort(key=lambda s: (-power.RANK[s["answer"]["level"]], -s["score"]))
    return {"checked": len(pool), "room": len(room), "powered": sum(s["answer"]["level"] == "yes" for s in rated), "picks": picks}


def compass(lon1, lat1, lon2, lat2) -> str:
    east, north = (lon2 - lon1) * math.cos(math.radians(lat1)), lat2 - lat1
    return ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"][round(math.degrees(math.atan2(east, north)) / 45) % 8]
