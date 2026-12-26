"""Finds buildings for a client's need: so many square feet of automation, in one part of the country.

Every building's own power is a guess from its size, so two buildings of one size start out even. What tells them
apart is how much room that guess leaves, and the grid outside, which decides whether more could be brought in.

A client who takes part of a bigger building gets an even share of its service, the same as on the building's own
page. Some of those would still work if the landlord gave them more than that, so the list says which."""

from __future__ import annotations

import numpy as np

from poprocks import power, service
from poprocks.around import M_PER_MI
from poprocks.atlas import miles_between
from poprocks.plants import STORAGE_WATTS

PICKS = 24
LOOK_AT = 72  # buildings whose grid is worth reading
TIGHT, LOOSE = 0.95, 2.5  # how much smaller or bigger than the need a building can be
PER_TOWN = 2  # over a whole state, so the list isn't one industrial park
SNUG, SURE = 0.8, 0.9  # a floor that takes more than this much of a guessed service, or of a real one, only just fits
HAIR = 1.0001  # and exactly that much still has room
MILE = 0.2  # a mile to the substation weighs as much as a fifth more floor than the client needs
LOW = 6.1  # meters: a roof under 20 feet leaves no room for tall racks, or for ducts and lifts over machines
RUNS, JUST, LEASE, SOME = "runs", "just", "lease", "some"  # the four answers, best first


def inside(b, states: tuple[str, ...] | None, near: tuple[float, float] | None, reach_mi: float) -> np.ndarray:
    """The ids of the buildings worth suggesting in some states, around a spot, or everywhere."""
    if near:
        ids = b.near(*near, reach_mi * M_PER_MI)
        ids = ids[miles_between(*near, b.lon[ids], b.lat[ids]) <= reach_mi]
    else:
        ids = np.nonzero(np.isin(b.state, states))[0] if states else np.arange(len(b))
    return ids[b.offered[ids]]


def pick(b, ids: np.ndarray, share, strain, filed, firm, need: float, mw, carries, grid_at, wide: bool, wants=None):
    """The best of `ids` for `need` square feet, best first, and more of them than a list shows. `share` is how much of
    the client's floor each one likely runs, and `strain` how much of its part of the service that floor would take.
    `filed` says which ones go by a record instead of a guess, and `firm` where that names the amps. `mw` is what to ask
    the utility for there, and `carries` what the service has to carry. All of them are in the same order. `wants` is
    the MW of the service a client asked for, when they named one. That leaves them room already, so a firm one only has
    to match it."""
    size = b.sqft[ids]
    fits = (size >= TIGHT * need) & (size <= LOOSE * need)
    these = (ids, size, share, strain, filed, firm, mw, carries)
    ids, size, share, strain, filed, firm, mw, carries = (v[fits] for v in these)
    want = np.minimum(size, need)
    runs = share * want
    whole = share * size >= service.ALL * want  # what it would run on all of the building's power
    if wants:  # less what the others in it need to keep their lights on
        whole = wants / strain * size / want - STORAGE_WATTS * (size - want) / 1e6 >= wants
    all_ = share >= service.ALL
    roomy = strain <= np.where(firm, 2 if wants else SURE, SNUG) * HAIR
    says = np.select([all_ & roomy, all_, whole], [0, 1, 2], 3)
    # A plant with a company's name on it is likely in use, and a low roof or a shop floor is a poor fit for machines
    working, low, shop = b.factory[ids] & b.named[ids], b.height[ids] < LOW, b.shop[ids]
    # They come after the rest, though still ahead of any that fall short
    poor = working | low | shop
    group = np.where(says < 3, np.where(poor, 2.5 + 0.1 * says, says), 3 + 0.5 * poor)
    unsure = ~b.marked[ids]  # nothing on the map says it was built for industry
    look, towns = [], {}
    for i in np.lexsort((np.abs(size - need), unsure, np.where(says < 3, 0, -runs), group)):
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
        short = None if all_[i] else max(mw[i], carries[i]) - carries[i] / strain[i]  # the rest is there already
        told, sub = power.answer(grid, mw[i], short), power.source(grid, mw[i])
        spare = grid["spare"]["mw"] if grid["spare"] else None
        way = 0 if spare and told["level"] == "yes" else sub["mi"] if sub else 20
        off = abs(size[i] / need - 1) + MILE * way - runs[i] / need
        rated.append(
            {
                "id": int(ids[i]),
                "sqft": int(size[i]),
                "runs": float(runs[i]),
                "says": (RUNS, JUST, LEASE, SOME)[says[i]],
                "poor": bool(poor[i]),
                "level": told["level"],
                "why": told["why"],
                "spare": spare,
                "supply_mi": sub["mi"] if sub else None,
                "supply_kv": sub["kv"] if sub else None,
                "supply_tap": bool(sub and sub.get("tap")),
                "order": (group[i], unsure[i], -power.RANK[told["level"]], off),
            }
        )
    rated.sort(key=lambda r: r.pop("order"))
    return {
        "fit": len(ids),
        "known": int(filed.sum()),
        "does": int(((says < 2) & ~poor).sum()),
        "filed": int(((says < 2) & ~poor & filed).sum()),
        "just": int(((says == 1) & ~poor).sum()),
        "lease": int((says == 2).sum()),
        "poor": int(((says < 2) & poor).sum()),  # these run it too, but come last or not at all
        "picks": rated,
    }


def dated(picks: list[dict], days: dict[int, dict], need: float) -> list[dict]:
    """The same buildings for a client with a date. The ones that run it today stay on top, then the ones that would by
    then, then the ones that only need a better lease. The rest go by the square feet that would be running. A poor fit
    still comes after the others."""

    def order(p: dict) -> tuple:
        if p["says"] in (RUNS, JUST):
            return (0,)
        floor, day = min(p["sqft"], need), days[p["id"]]
        then = 0 if day["share"] >= service.ALL else 1 if day["needs"] == "lease" and day["maybe"] >= service.ALL else 2
        return (1, p["poor"], then, -round(day["share"] * floor, -4), -round(day["maybe"] * floor, -4))

    return sorted(picks, key=order)  # which leaves a tie in the order it came
