"""What the power plants around a site run on: gas, coal, water, the sun. From EPA's eGRID, by scripts/build_mix.py.

Power from every plant flows together on the way, so this is true of a whole part of the grid and never of one building."""

from __future__ import annotations

from functools import lru_cache

from poprocks.atlas import APP_DATA
from poprocks.rules import Areas

NAMES = {"coal": "Coal", "gas": "Natural gas", "nuclear": "Nuclear", "hydro": "Hydro", "wind": "Wind", "solar": "Solar"}
WORTH_A_ROW = 0.01  # less than this goes in with the rest


@lru_cache
def _parts() -> Areas:
    return Areas(APP_DATA / "mix.json")


def at(lon: float, lat: float) -> dict:
    """The part of the grid a spot is in, and what made its power that year, the biggest first."""
    parts = _parts()
    # The borders are a little rough along the water, so a spot off the edge belongs to the closest one
    _, place, made = (parts.at(lon, lat) or [parts.closest(lon, lat)])[0]
    rows = [{"name": NAMES[k], "share": v} for k, v in made.items() if v >= WORTH_A_ROW]
    rows.sort(key=lambda r: -r["share"])
    left = 1 - sum(r["share"] for r in rows)
    if left >= WORTH_A_ROW:
        rows.append({"name": "Oil, wood and the rest", "share": round(left, 3)})
    big = [f"{r['share']:.0%} {r['name'].lower()}" for r in rows[:2] if r["share"] > 0.05]
    return {"place": place, "year": parts.file["year"], "made": rows, "says": " and ".join(big)}
