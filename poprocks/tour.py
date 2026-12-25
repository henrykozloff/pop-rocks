"""A drive past several buildings: the order to take them in, and what the plates on site would say about each one."""

from __future__ import annotations

from typing import Callable
from urllib.parse import urlencode

from poprocks import service
from poprocks.atlas import miles_between

FAR = 60  # miles in a straight line. Two stops further apart than that belong to different drives
MOST = 10  # stops in one drive, and a link to Google Maps takes no more than one past that
STARTS = 12  # how many of the stops it tries to begin at
ROWS = 6  # how many sizes one table has
# What switchgear adds up to when a building has several of the biggest, and the kVA transformers outside come in
MAINS = (*service.SIZES, 5000, 6000, 8000, 10_000, 12_000, 16_000, 20_000, 24_000, 32_000, 40_000)
TRANSFORMERS = (150, 225, 300, 500, 750, 1000, 1500, 2000, 2500, 3750, 5000, 7500, 10_000, 15_000, 20_000, 30_000)


def drives(at: list[tuple[float, float]]) -> list[list[int]]:
    """The stops as one drive or several, each in the order to take them. Stops far from all the others get a drive of
    their own, and one with too many stops for a day is cut into even parts. The first in the list are the ones
    somebody wants to see most, so a drive begins at whichever end has the earlier one."""
    legs = [[float(miles_between(*a, *b)) for b in at] for a in at]
    left, out = list(range(len(at))), []
    while left:
        group = near(left, legs)
        left = [i for i in left if i not in group]
        way = short_way(group, legs)
        parts = -(-len(way) // MOST)
        cuts = [round(len(way) * k / parts) for k in range(parts + 1)]
        out += [way[a:b] for a, b in zip(cuts, cuts[1:])]
    return out


def near(stops: list[int], legs: list[list[float]]) -> list[int]:
    """Everything somebody gets to from the first stop without ever driving far in one go."""
    group = stops[:1]
    for here in group:  # it grows while it is read
        group += [i for i in stops if i not in group and legs[here][i] <= FAR]
    return sorted(group)


def short_way(stops: list[int], legs: list[list[float]]) -> list[int]:
    """A short way past all of them. From several beginnings it always goes on to the closest one, and then turns
    around every stretch that gets shorter the other way."""
    length = lambda way: sum(legs[a][b] for a, b in zip(way, way[1:]))
    ways = []
    for start in stops[:STARTS]:
        way, left = [start], [i for i in stops if i != start]
        while left:
            way.append(min(left, key=lambda i: legs[way[-1]][i]))
            left.remove(way[-1])
        ways.append(untangled(way, legs))
    best = min(ways, key=length)
    return best if best[0] <= best[-1] else best[::-1]


def untangled(way: list[int], legs: list[list[float]]) -> list[int]:
    leg = lambda a, b: (
        legs[way[a]][way[b]] if a >= 0 and b < len(way) else 0.0
    )  # nothing before the first or past the last
    shorter = True
    while shorter:
        shorter = False
        for i in range(len(way)):
            for j in range(i + 1, len(way)):
                if leg(i - 1, j) + leg(i, j + 1) < leg(i - 1, i) + leg(j, j + 1) - 1e-6:
                    way[i : j + 1] = way[i : j + 1][::-1]
                    shorter = True
    return way


def directions(at: list[tuple[float, float]]) -> str:
    """The drive in Google Maps. Somebody with one stop starts from where they are."""
    spots = [f"{lat:.6f},{lon:.6f}" for lon, lat in dict.fromkeys(at)]
    first = {"origin": spots[0]} if len(spots) > 1 else {}
    between = {"waypoints": "|".join(spots[1:-1])} if len(spots) > 2 else {}
    return "https://www.google.com/maps/dir/?" + urlencode(
        {"api": 1, **first, "destination": spots[-1], **between, "travelmode": "driving"}
    )


def table(sizes: tuple[int, ...], runs: Callable[[float], float], likely: float) -> list[dict]:
    """What the floor could run for the sizes somebody may find on site, from about half of what is likely up to the
    first that runs all of it."""
    shares = {n: runs(n) for n in sizes}
    enough = next((i for i, n in enumerate(sizes) if shares[n] >= service.ALL), len(sizes) - 1)
    low = next((i for i, n in enumerate(sizes) if n >= likely / 2), enough)
    low = max(0, min(low, enough - 2))
    # Where that is a long way, some in between are left out
    step = max(1, -(-(enough - low) // (ROWS - 1)))
    return [{"size": sizes[i], "share": shares[sizes[i]]} for i in range(enough, low - 1, -step)][::-1]
