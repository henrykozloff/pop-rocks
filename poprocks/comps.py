"""Real buildings whose listings say what electrical service they have: what a guess gets held up against.

Each row in data/truth/services.csv keeps the words of the listing and the page they came from."""

from __future__ import annotations

import csv
import math
import re
from functools import lru_cache
from pathlib import Path

from poprocks.service import VOLTS, usual_amps

LISTINGS = Path(__file__).resolve().parents[1] / "data" / "truth" / "services.csv"
FEW = 4  # how many to show
CLOSE = 2.0  # half the size to twice the size still says something


@lru_cache(maxsize=1)
def listings(path: Path = LISTINGS) -> list[dict]:
    """Every one, in amps at 480 volts. The biggest are sold in MW, so those are turned into amps too."""
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [
        {
            "address": re.sub(r"\s*\(.*\)|, building.*", "", r["address"], flags=re.I),
            "place": f"{r['city']}, {r['state']}",
            "sqft": int(r["sqft"]),
            "factory": r["use"] == "Factory",
            "amps": float(r["amps"]) * float(r["volts"]) / VOLTS
            if r["amps"]
            else float(r["mw"]) * 1e6 / VOLTS / math.sqrt(3),
            "url": r["url"],
            "quote": r["quote"],
            "building": r["building"],  # the one on the map it is, where that is sure
            "list": r["list"],  # the official list it is on, when that isn't a broker's page
        }
        for r in rows
    ]


def like(sqft: float, factory: bool, but: str = "") -> list[dict]:
    """The ones closest in size to a building, smallest first. Factories go with factories, and a building is never
    held up against itself: `but` is its own spot."""
    off = lambda r: abs(math.log(r["sqft"] / sqft))
    close = [r for r in listings() if r["factory"] == factory and off(r) <= math.log(CLOSE)]
    close = [r for r in close if not but or r["building"] != but]
    picked = sorted(sorted(close, key=off)[:FEW], key=lambda r: r["sqft"])
    return [{**r, "amps": round(r["amps"], -2)} for r in picked]


@lru_cache(maxsize=2)
def tested(factory: bool) -> dict:
    """How many of them really have between half the guess and twice it."""
    rows = [r for r in listings() if r["factory"] == factory]
    good = sum(0.5 <= r["amps"] / usual_amps(r["sqft"], factory=factory) <= 2 for r in rows)
    return {"good": good, "of": len(rows)}


EXAMPLE = (
    "San Bernardino",
    "Visalia",
    "Commerce",
    "Toledo",
    "Ontario",
    "Mebane",
    "Bloomington",
    "Delray Beach",
    "Altoona",
)


def example() -> str:
    """A few of those listings the way a broker's sheet has them, to try the list with."""
    with LISTINGS.open(encoding="utf-8") as f:
        rows = {r["city"]: r for r in reversed([*csv.DictReader(f)])}  # the first one in each city
    out = ["Address\tCity\tState\tBuilding SF\tPower"]
    # One has its amps left out, because most real lists do
    power = lambda r: "" if r["city"] == "Bloomington" else re.sub(r" \(volts not given.*?\)", "", r["quote"])
    for r in (rows[c] for c in EXAMPLE):
        out.append("\t".join([r["address"], r["city"], r["state"], f"{int(r['sqft']):,}", power(r)]))
    return "\n".join(out)
