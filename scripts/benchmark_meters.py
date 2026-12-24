"""How close is the power Pop Rocks plans with to what real buildings draw? Holds poprocks/plants.py and
poprocks/service.py against the meters in data/clean/metered_buildings.csv and metered_plants.csv.

A meter says what a building draws, not how big its service is. So the last table can only prove a guess at a service
too small (a building can't draw more than its service brings). It never proves one too big.

Usage (from the repo root):  python scripts/benchmark_meters.py"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks.buildings import Buildings  # noqa: E402
from poprocks.plants import KINDS, MARGIN, RUN_FACTOR, STORAGE_WATTS, ask_watts  # noqa: E402
from poprocks.service import FACTORY_WATTS, mw_of, usual_all  # noqa: E402

HOURS = 8760
NONSTOP = 8000  # hours a year. Three shifts, seven days, and a couple of weeks off
ORDINARY = "Warehouse", "Distribution center"
# The industry codes behind each kind of factory, the same ones the survey in poprocks/plants.py was read for
NAICS = {
    "coldstore": ("49312",),
    "chips": ("334413",),
    "electronics": ("334",),
    "robotics": ("333",),
    "vehicles": ("336",),
    "metal": ("332",),
    "food": ("311",),
}


def load(name: str) -> list[dict]:
    rows = list(csv.DictReader((ROOT / "data" / "clean" / f"{name}.csv").open()))
    for r in rows:
        for k in ("sqft", "kwh", "kwh_sqft", "peak_kw"):
            r[k] = float(r[k]) if r[k] else np.nan
    return rows


def column(rows: list[dict], key: str) -> np.ndarray:
    return np.array([r[key] for r in rows], float)


def made_by(plants: list[dict], kind: str) -> list[dict]:
    chips = lambda r: r["naics"].startswith(NAICS["chips"]) and kind != "chips"
    return [r for r in plants if r["naics"].startswith(NAICS[kind]) and not chips(r)]


def table(title: str, unit: str, rows: list[tuple[str, np.ndarray, float]]):
    """What was measured, the quarter marks and the middle, beside what the app says and how many draw less than that."""
    print(
        f"\n{title}\n{'':<46}{'Count':>7}{'Low 1/4':>9}{'Middle':>9}{'Top 1/4':>9}{'App':>9}{'Below app':>11}   {unit}"
    )
    for name, real, says in rows:
        real = real[np.isfinite(real)]
        low, middle, top = np.percentile(real, (25, 50, 75))
        print(f"{name:<46}{len(real):>7,}{low:>9.1f}{middle:>9.1f}{top:>9.1f}{says:>9.1f}{(real < says).mean():>11.0%}")


def main():
    buildings, plants = load("metered_buildings"), load("metered_plants")
    of = lambda types, where=None: [r for r in buildings if r["type"] in types and where in (None, r["source"])]
    stored = [r for r in plants if r["naics"].startswith("493") and not r["naics"].startswith("49312")]
    made = [r for r in plants if not r["naics"].startswith("493")]
    nonstop = [r for r in made if float(r["hours"] or 0) >= NONSTOP]
    survey = STORAGE_WATTS / RUN_FACTOR * HOURS / 1000  # what the app takes a plain warehouse to use
    factory = FACTORY_WATTS / RUN_FACTOR / MARGIN * HOURS / 1000
    use = lambda rows: column(rows, "kwh_sqft")
    peak = lambda rows: column(rows, "peak_kw") * 1000 / column(rows, "sqft")
    swing = lambda rows: column(rows, "peak_kw") * HOURS / column(rows, "kwh")
    kinds = [k for k in NAICS if k != "coldstore"]

    table(
        "Electricity in a year",
        "kWh a square foot",
        [
            *(
                (f"Ordinary warehouses, {s}", use(of(ORDINARY, s)), survey)
                for s in dict.fromkeys(r["source"] for r in buildings)
            ),
            ("The same, distribution centers only", use(of(["Distribution center"])), survey),
            ("Cold storage, from owners' reports", use(of(["Cold storage"])), KINDS["coldstore"]["kwh_sqft"]),
            ("Cold storage, from plant visits", use(made_by(plants, "coldstore")), KINDS["coldstore"]["kwh_sqft"]),
            *((KINDS[k]["name"], use(made_by(plants, k)), KINDS[k]["kwh_sqft"]) for k in kinds),
            ("All factories, from plant visits", use(made), factory),
            ("Buildings owners call a factory", use(of(["Factory"])), factory),
        ],
    )
    table(
        "The most it draws in a month, for a typical month",
        "watts a square foot, against the running load the app plans",
        [
            ("Ordinary warehouses, from plant visits", peak(stored), STORAGE_WATTS),
            ("Ordinary warehouses, New York City, yearly", peak(of(ORDINARY)), STORAGE_WATTS),
            ("Cold storage", peak(made_by(plants, "coldstore")), ask_watts("coldstore") / MARGIN),
            *((KINDS[k]["name"], peak(made_by(plants, k)), ask_watts(k) / MARGIN) for k in kinds),
            ("All factories", peak(made), FACTORY_WATTS / MARGIN),
        ],
    )
    table(
        "How far the peak is above the yearly average",
        "times, against the app's rule",
        [
            ("Ordinary warehouses, from plant visits", swing(stored), RUN_FACTOR),
            ("Ordinary warehouses, New York City, yearly", swing(of(ORDINARY)), RUN_FACTOR),
            ("Cold storage", swing(made_by(plants, "coldstore")), RUN_FACTOR),
            *((KINDS[k]["name"], swing(made_by(plants, k)), RUN_FACTOR) for k in kinds),
            ("All factories", swing(made), RUN_FACTOR),
            (f"Factories open {NONSTOP:,} hours a year or more", swing(nonstop), RUN_FACTOR),
        ],
    )

    table(
        f"The same peak in factories open {NONSTOP:,} hours a year or more",
        "watts a square foot, against what the app says to ask the utility for",
        [
            *((KINDS[k]["name"], peak(made_by(nonstop, k)), ask_watts(k)) for k in kinds),
            ("All of them", peak(nonstop), FACTORY_WATTS),
        ],
    )

    print("\nThe metered peak against the service the app guesses from size (what it can carry around the clock)")
    for name, rows, is_factory in (
        ("Factories", made, True),
        ("The same, if guessed as warehouses", made, False),
        ("Ordinary warehouses", stored + of(ORDINARY), False),
    ):
        real = column(rows, "peak_kw") / 1000
        guess = mw_of(1) * usual_all(column(rows, "sqft"), is_factory)
        part = (real / guess)[np.isfinite(real)]
        print(
            f"{name:<46}{len(part):>7,}  the middle one uses {np.median(part):.0%} of the guess, "
            f"{(part > 1).mean():.0%} draw more than it"
        )

    app = Buildings()
    known = [r for r in buildings if r["building"]]
    ids = np.array([int(r["building"]) for r in known])
    average = column(known, "kwh") / HOURS / 1000
    short = average > mw_of(1) * usual_all(app.sqft[ids], app.factory[ids])
    owners = np.array([r["type"] == "Factory" for r in known])
    print(
        f"\nOn the app's own list: {len(known):,} metered buildings. {short.sum()} draw more on an average hour than the "
        f"guess can carry, so the guess is too small for them.\nOwners call {owners.sum()} of them a factory, and the "
        f"app knows {(owners & app.factory[ids]).sum()} of those."
    )


if __name__ == "__main__":
    main()
