"""Finds buildings for a client's need: so many square feet of automation, in one part of the country.

Every building's own power is a guess from its size, so two buildings of one size start out even. What tells them
apart is the grid outside, which decides whether more could be brought in. The list puts buildings that likely run
the whole need first, then the stronger grid, then the least extra floor and the shortest way to a substation."""

from __future__ import annotations

import numpy as np

from poprocks import power
from poprocks.atlas import miles_between

PICKS = 24
LOOK_AT = 72  # buildings whose grid is worth reading
TIGHT, LOOSE = 0.95, 2.5  # how much smaller or bigger than the need a building can be
PER_TOWN = 2  # over a whole state, so the list isn't one industrial park
ENOUGH = 0.95  # a building that runs this much of the need runs it, on a guess this rough
MILE = 0.2  # a mile to the substation weighs as much as a fifth more floor than the client needs


def inside(b, states: tuple[str, ...] | None, near: tuple[float, float] | None, reach_mi: float) -> np.ndarray:
    """The ids of the buildings in some states, around a spot, or everywhere."""
    if near:
        ids = b.near(*near, reach_mi * 1609.34)
        return ids[miles_between(*near, b.lon[ids], b.lat[ids]) <= reach_mi]
    return np.nonzero(np.isin(b.state, states))[0] if states else np.arange(len(b))


def pick(b, ids: np.ndarray, runs: np.ndarray, need: float, mw: float, grid_at, wide: bool) -> dict:
    """The best of `ids` for `need` square feet. `runs` is the floor each one likely powers, in the same order."""
    size = b.sqft[ids]
    fits = (size >= TIGHT * need) & (size <= LOOSE * need)
    ids, size, runs = ids[fits], size[fits], np.minimum(runs[fits], need)
    does = runs >= ENOUGH * np.minimum(size, need)
    look, towns = [], {}
    for i in np.lexsort((np.abs(size - need), np.where(does, -np.inf, -runs))):
        if wide:
            town = (round(b.lon[ids[i]] * 6), round(b.lat[ids[i]] * 6))  # about ten miles across
            if towns.get(town, 0) >= PER_TOWN:
                continue
            towns[town] = towns.get(town, 0) + 1
        look.append(i)
        if len(look) == LOOK_AT:
            break

    rated = []
    for i in look:
        grid = grid_at(b.lon[ids[i]], b.lat[ids[i]])
        told, sub = power.answer(grid, mw), power.source(grid, mw)
        spare = grid["spare"]["mw"] if grid["spare"] else None
        way = 0 if spare and told["level"] == "yes" else sub["mi"] if sub else 20
        off = abs(size[i] / need - 1) + MILE * way - runs[i] / need
        rated.append(
            {
                "id": int(ids[i]),
                "runs": float(runs[i]),
                "all": bool(does[i]),
                "level": told["level"],
                "why": told["why"],
                "spare": spare,
                "supply_mi": sub["mi"] if sub else None,
                "supply_kv": sub["kv"] if sub else None,
                "supply_tap": bool(sub and sub.get("tap")),
                "order": (not does[i], -power.RANK[told["level"]], off),
            }
        )
    rated.sort(key=lambda r: r.pop("order"))
    return {"fit": int(fits.sum()), "does": int(does.sum()), "picks": rated[:PICKS]}
