"""Opens thousands of pages at random, the way people would, and looks for a crash or a sentence that reads wrong.

    python scripts/sweep.py             1,000 buildings, 100 fields, 60 searches, 60 owners and 10 pasted lists, about ten minutes
    python scripts/sweep.py 5000 7      more buildings, in another order

It prints what broke and how to open it again. A few hits are fine: a permit is quoted with the typos it came with."""

from __future__ import annotations

import json
import random
import re
import sys
import traceback
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from poprocks import waits
from poprocks.engine import Engine
from poprocks.plants import KINDS
from poprocks.service import asked

# A number that never got filled in, a hole between two words, or "1 miles"
WRONG = re.compile(
    r"\bnan\b|\binf\b|\bundefined\b|  |[{}]|(?<!\.)\.\.(?!\.)| [,.](?:\s|$)|(?<![\d.,])[01] (?:miles|months|amps|services)\b"
    r"|\d{4,} (?:amps|sq)"
)
MONTHS = None, None, "2027-02", "2027-10", "2028-06", "2029-12"
# The service a client names, when they name one
ASKED = (
    None,
    None,
    *map(asked, ("150 amps", "1,200 amps at 208 volts", "4,000 amps", "3 MW", "2,500 kVA", "30,000 amps")),
)


def words(page, at: str = ""):
    """Every piece of text on a page, and where it is."""
    if isinstance(page, str):
        yield at, page
    for k, v in page.items() if isinstance(page, dict) else []:
        yield from words(v, f"{at}.{k}")
    for v in page if isinstance(page, (list, tuple)) else []:
        yield from words(v, f"{at}[]")


class Sweep:
    def __init__(self, seed: int):
        self.engine, self.pick = Engine(), random.Random(seed)
        self.recorded = sorted(self.engine.records.spots())
        self.hits = Counter()

    def hit(self, what: str, how: str, detail: str) -> None:
        self.hits[what] += 1
        if self.hits[what] <= 2:
            print(f"{what}\n    {how}\n    {detail}", flush=True)

    def open(self, how: str, page) -> None:
        try:
            page = page()
            json.dumps(page, allow_nan=False)
        except Exception as e:
            return self.hit(
                f"CRASH {type(e).__name__}: {e}"[:120], how, traceback.format_exc().splitlines()[-2].strip()
            )
        for at, text in words(page):
            if (
                (m := WRONG.search(text))
                and "http" not in text
                and not re.search(r"\.(?:id|quote|text|cells\[\])$", at)
            ):
                self.hit(f"{at} says {m[0]!r}", how, text[:200])

    def month(self):
        return waits.when(m) if (m := self.pick.choice(MONTHS)) else None

    def building(self) -> None:
        pick, b = self.pick, self.engine.buildings
        # One in four has a record of its own power, since those pages say more
        row = b.at(*pick.choice(self.recorded)) if pick.random() < 0.25 else b.get([pick.randrange(len(b))])[0]
        fit = {"by": self.month(), "wants": pick.choice(ASKED)}
        if pick.random() < 0.4:
            fit |= {"amps": pick.choice((100, 400, 1200, 4000, 40_000)), "volts": pick.choice((208, 480, 600, 12_470))}
        if pick.random() < 0.25:
            fit["space"] = round(row["sqft"] * pick.uniform(0.05, 0.95))
        kind = pick.choice(list(KINDS))
        self.open(
            f"building {row['id']}, {kind}, {fit}", lambda: self.engine.building(row["lon"], row["lat"], kind, **fit)
        )

    def field(self) -> None:
        s, kind = self.pick.choice(self.engine.sites), self.pick.choice(list(KINDS))
        self.open(f"field {s['id']}, {kind}", lambda: self.engine.site(kind, lon=s["lon"], lat=s["lat"]))

    def search(self) -> None:
        name, state, *_ = self.pick.choice(self.engine.places.towns)
        found = self.engine.places.search(f"{name}, {state}")
        kind, need = self.pick.choice(list(KINDS)), self.pick.choice((25_000, 60_000, 150_000, 400_000, 1_200_000))
        asks = {"by": self.month(), "wants": self.pick.choice(ASKED)}
        for at in found[:1]:
            near = at["lon"], at["lat"]
            self.open(
                f"{need} for {kind} near {name}, {state}, {asks}",
                lambda: self.engine.find(kind, need, near=near, **asks),
            )

    def owner(self) -> None:
        """Everything one owner has. A building picked at random often has an owner with many."""
        b, kind = self.engine.buildings, self.pick.choice(list(KINDS))
        for i in self.pick.sample(range(len(b)), 40):
            if (who := self.engine.owners.of(i)) and who["id"]:
                asks = {"by": self.month(), "need": self.pick.choice((None, 90_000)), "wants": self.pick.choice(ASKED)}
                self.open(f"owner {who['id']}, {kind}, {asks}", lambda: self.engine.holds(who["id"], kind, **asks))
                self.open(f"owners like {who['name']!r}", lambda: self.engine.search(who["name"]))
                return

    def pasted(self) -> None:
        b, pick = self.engine.buildings, self.pick
        rows = b.get(pick.sample(range(len(b)), 30))
        cells = [
            f"{r['address'] or r['name']}\t{r['city']}\t{r['state']}\t{r['sqft']}\t{pick.choice(('', 1200))}"
            for r in rows
        ]
        text = "\n".join(["Address\tCity\tState\tSF\tAmps", *cells])
        kind = pick.choice(list(KINDS))
        asks = {"by": self.month(), "wants": pick.choice(ASKED)}
        self.open(f"a list that starts with {cells[0]!r}, {asks}", lambda: self.engine.roster(text, kind, **asks))


if __name__ == "__main__":
    given = [int(a) for a in sys.argv[1:3]]
    count, seed = given + [1000, 1][len(given) :]
    sweep = Sweep(seed)
    pages = (
        (sweep.building, count),
        (sweep.field, count // 10),
        (sweep.search, 60),
        (sweep.owner, 60),
        (sweep.pasted, 10),
    )
    for page, times in pages:
        for _ in range(times):
            page()
        print(f"{times:,} of {page.__name__} done", flush=True)
    print(f"{sum(sweep.hits.values())} hits of {len(sweep.hits)} kinds")
