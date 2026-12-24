"""How often a list row lands on the right building, measured on buildings whose answer is known.

Every test takes real buildings with an address on the map, writes each one down the way a broker might, with a typo, a
missing town or a size that is off, and checks which roof Pop Rocks picks.

    python scripts/benchmark_list.py            400 buildings a test, a few minutes"""

from __future__ import annotations

import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from sqlalchemy import select

from poprocks import roster
from poprocks.atlas import miles_between
from poprocks.buildings import STREETS, buildings
from poprocks.engine import Engine
from poprocks.places import plain
from poprocks.placing import SIDES

HEAD = "Address\tCity\tState\tZip\tBuilding SF\tAvailable SF"
TYPO = {
    "Street": "Steet",
    "Avenue": "Avenu",
    "Road": "Raod",
    "Boulevard": "Boulevrd",
    "Drive": "Dirve",
    "Ave": "Avneue",
}
TYPO |= {
    "Parkway": "Parkwy",
    "Highway": "Higway",
    "Lane": "Lnae",
    "St": "Sreet",
    "Rd": "Raod",
    "Dr": "Drv",
    "Blvd": "Bvld",
}
ENDS = {
    *STREETS,
    "street",
    "avenue",
    "road",
    "boulevard",
    "drive",
    "parkway",
    "highway",
    "lane",
    "court",
    "place",
    "circle",
}


def size(r, low: float, high: float) -> str:
    return f"{r['sqft'] * (1 + random.choice((-1, 1)) * random.uniform(low, high)):,.0f}"


def off_by(r, least: int, most: int) -> str:
    number, street = r["address"].split(" ", 1)
    away = random.randrange(least, most + 1, 2) * random.choice((-1, 1))
    there = int(re.match(r"\d+", number)[0])
    return f"{max(1, there + away)} {street}"


def words(r, keep) -> str | None:
    number, *street = r["address"].split()
    out = " ".join([number, *(w for w in street if keep(w.lower().strip(".")))])
    return out if out != r["address"] else None


TESTS = {
    "Address, town and state": lambda r: [r["address"], r["city"], r["state"], "", ""],
    "The same, with a size up to 10% off": lambda r: [r["address"], r["city"], r["state"], "", size(r, 0, 0.1)],
    "Only a ZIP code": lambda r: r["zip"] and [r["address"], "", "", r["zip"], size(r, 0, 0.1)],
    "Only a state": lambda r: [r["address"], "", r["state"], "", size(r, 0, 0.02)],
    "A suite's size and nothing else": lambda r: [
        f"{r['address']}, Suite 200",
        r["city"],
        r["state"],
        "",
        "",
        size(r, 0.5, 0.9),
    ],
    "A typo in Street, Road or Drive": lambda r: (
        (a := " ".join(TYPO.get(w, w) for w in r["address"].split())) != r["address"]
        and [a, r["city"], r["state"], "", size(r, 0, 0.1)]
    ),
    "No Street, Road or Drive": lambda r: (
        (a := words(r, lambda w: w not in ENDS)) and [a, r["city"], r["state"], "", size(r, 0, 0.1)]
    ),
    "No North, South, East or West": lambda r: (
        (a := words(r, lambda w: w not in SIDES | {"north", "south", "east", "west"}))
        and [a, r["city"], r["state"], "", size(r, 0, 0.1)]
    ),
    "House number off by 2 to 10": lambda r: [off_by(r, 2, 10), r["city"], r["state"], "", size(r, 0, 0.03)],
    "Not on the map at all": lambda r: [
        off_by(r, 12, 90),
        r["city"],
        r["state"],
        "",
        f"{random.choice(POOL)['sqft']:,}",
    ],
}
POOL: list[dict] = []


def run(engine: Engine, count: int = 400, seed: int = 11) -> dict[str, tuple[int, int, int]]:
    """For each test, how many landed on the right building, how many on a wrong one and how many on none."""
    random.seed(seed)
    c = buildings.c
    POOL[:] = [
        r
        for r in engine.buildings._rows(select(c.id, c.lon, c.lat, c.sqft, c.address, c.city, c.state, c.zip))
        if r["city"] and re.match(r"\d+ \S+ \S+", r["address"] or "") and "\t" not in r["address"]
    ]
    some, out = random.sample(POOL, count), {}
    for name, write in TESTS.items():
        rows = [(r, cells) for r in some if (cells := write(r))]
        right = wrong = 0
        for i in range(0, len(rows), roster.MOST):
            part = rows[i : i + roster.MOST]
            text = "\n".join([HEAD, *("\t".join([*cells, ""][:6]) for _, cells in part)])
            for (r, _), (found, how, _) in zip(part, engine._spots(text)):
                if how in ("address", "street"):
                    near = miles_between(r["lon"], r["lat"], found["lon"], found["lat"]) < 1
                    # Two roofs on one lot share an address, and a list can't say which it means
                    same = found["id"] == r["id"] or near and plain(found["address"] or "") == plain(r["address"])
                    ok = same and name != "Not on the map at all"
                    right, wrong = right + ok, wrong + (not ok)
        out[name] = (right, wrong, len(rows) - right - wrong)
        print(f"{name:40} right {right:4}  wrong {wrong:4}  not placed {len(rows) - right - wrong:4}", flush=True)
    return out


if __name__ == "__main__":
    run(Engine(), int(sys.argv[1]) if len(sys.argv) > 1 else 400)
