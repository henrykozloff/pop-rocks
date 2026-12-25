"""How close is the power Pop Rocks plans with to what real buildings draw? Holds poprocks/plants.py and
poprocks/service.py against the meters in data/clean/metered_buildings.csv, metered_plants.csv and metered_survey.csv,
and the robot warehouses in data/truth/robot_warehouses.csv.

How to read it:
  The app's numbers are averages, all the electricity over all the floor. A few busy buildings pull those up, so hold
  them against "Together" and read "Middle" as what a typical one does.
  The plants are small and middle sized ones, because the Department of Energy's program takes no others. Nearly all
  have a yearly energy bill between $100,000 and $3.5 million. They say nothing about a giant chip or battery plant.
  Factories don't have to report in California or Seattle, so "buildings owners call a factory" are the ones that did.
  California doesn't check that a report has every meter in the building, so its lowest figures may be part of one.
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
from poprocks.plants import KINDS, RUN_FACTOR, SIZE, SLOPE, STORAGE_WATTS, SWING, ask_watts, run_watts  # noqa: E402
from poprocks.service import mw_of, usual_all  # noqa: E402

HOURS = 8760
# All of the country's factories together in EIA's 2022 manufacturing survey, in million kWh (table 11.1) over million
# square feet (table 9.1)
SURVEY = 932_709 / 12_387
SURVEY_PEAK = SURVEY * 1000 / HOURS * RUN_FACTOR  # watts
NONSTOP = 8000  # hours a year. Three shifts, seven days, and a couple of weeks off
THREE_SHIFTS = 6000  # hours a year, five days a week, for a kind with fewer than FEW plants that never stop
FEW = 50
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


def load(name: str, folder: str = "clean") -> list[dict]:
    rows = list(csv.DictReader((ROOT / "data" / folder / f"{name}.csv").open(encoding="utf-8")))
    for r in rows:
        for k in ("sqft", "floors_sqft", "kwh", "peak_kw"):
            r[k] = float(r[k]) if r.get(k) else np.nan
    return rows


def column(rows: list[dict], key: str) -> np.ndarray:
    return np.array([r[key] for r in rows], float)


def made_by(plants: list[dict], kind: str) -> list[dict]:
    chips = lambda r: r["naics"].startswith(NAICS["chips"]) and kind != "chips"
    return [r for r in plants if r["naics"].startswith(NAICS[kind]) and not chips(r)]


def nonstop(plants: list[dict], kind: str) -> list[dict]:
    """The plants of a kind that say what an automated one takes: the ones that never stop, with a peak on their bills."""
    open_ = lambda least: [
        r for r in made_by(plants, kind) if float(r["hours"] or 0) >= least and np.isfinite(r["peak_kw"])
    ]
    return r if len(r := open_(NONSTOP)) >= FEW else open_(THREE_SHIFTS)


def fit(plants: list[dict]):
    """The numbers in poprocks/plants.py: what the middle plant of each kind takes at SIZE, and how fast that falls as
    plants get bigger. Finds the line through the middle of the plants, which a few odd ones can't pull away."""
    kinds = [k for k in KINDS if KINDS[k]["plants"]]
    rows = [(k, r["sqft"], r["peak_kw"] * 1000 / r["sqft"]) for k in kinds for r in nonstop(plants, k)]
    kind, sqft, watts = (np.array(c) for c in zip(*rows))
    x = np.column_stack([*((kind == k).astype(float) for k in kinds), np.log(sqft / SIZE)])
    y, weight = np.log(watts), np.ones(len(rows))
    for _ in range(80):
        line = np.linalg.lstsq(x * weight[:, None] ** 0.5, y * weight**0.5, rcond=None)[0]
        weight = 1 / np.maximum(np.abs(y - x @ line), 1e-4)
    print(
        f"\nThe plan for a plant that never stops, fitted to {len(rows)} real ones of {SIZE:,} square feet or brought to it"
    )
    print(
        f"{'':<46}{'Count':>10}{'Low 1/4':>10}{'Middle':>10}{'Top 1/4':>10}{'App':>10}   watts a square foot at the peak"
    )
    for k, at in zip(kinds, line):
        low, high = np.percentile(watts[kind == k] * (sqft[kind == k] / SIZE) ** SLOPE, (25, 75))
        print(
            f"{KINDS[k]['name']:<46}{(kind == k).sum():>10}{low:>10.1f}{np.exp(at):>10.1f}{high:>10.1f}{run_watts(k):>10.1f}"
        )
    print(
        f"Each doubling in size takes {1 - 2 ** line[-1]:.0%} less for a square foot. The app has {1 - 2**-SLOPE:.0%}."
    )
    plan = np.array([run_watts(k, s) for k, s in zip(kind, sqft)])
    print("\nReal plants against the plan, by size")
    for low, high in ((0, 1e5), (1e5, 2e5), (2e5, 4e5), (4e5, 1e6), (1e6, 1e9)):
        here = (sqft >= low) & (sqft < high)
        ratio = watts[here] / plan[here]
        print(
            f"{f'{low:,.0f} square feet and up':<46}{here.sum():>10}  the middle one takes {np.median(ratio):.2f} of the plan, "
            f"{((ratio > 0.5) & (ratio < 2)).mean():.0%} fall between half and twice"
        )


def called(kind: str) -> str:
    # The program takes no big chip plants. The ones it does visit mostly make solar panels and parts for the big ones
    return "Computer chips, only small plants" if kind == "chips" else KINDS[kind]["name"]


USE = "kwh", "sqft", 1  # kWh a square foot
USE_ON_EVERY_FLOOR = "kwh", "floors_sqft", 1
PEAK = "peak_kw", "sqft", 1000  # watts a square foot
OVER = "peak_kw", "kwh", HOURS  # the peak over the yearly average


def table(title: str, unit: str, measure: tuple, rows: list[tuple[str, list[dict], float]]):
    """The quarter marks and the middle, then everything added together, beside what the app says."""
    top, bottom, scale = measure
    heads = "Count", "Low 1/4", "Middle", "Top 1/4", "Together", "App", "Below app"
    print(f"\n{title}\n{'':<46}" + "".join(f"{h:>10}" for h in heads) + f"   {unit}")
    for name, real, says in rows:
        over, under = column(real, top), column(real, bottom)
        known = np.isfinite(over / under)
        over, under = over[known] * scale, under[known]
        marks = *np.percentile(over / under, (25, 50, 75)), over.sum() / under.sum(), says
        print(
            f"{name:<46}{len(over):>10,}"
            + "".join(f"{m:>10.1f}" for m in marks)
            + f"{(over / under < says).mean():>10.0%}"
        )


def main():
    buildings, plants, survey = load("metered_buildings"), load("metered_plants"), load("metered_survey")
    of = lambda types, where=None: [r for r in buildings if r["type"] in types and where in (None, r["source"])]
    asked = lambda types, new: [r for r in survey if r["type"] in types and (r["year"] == "2018") == new]
    stored = [r for r in plants if r["naics"].startswith("493") and not r["naics"].startswith("49312")]
    made = [r for r in plants if not r["naics"].startswith("493")]
    never = [r for r in made if float(r["hours"] or 0) >= NONSTOP]
    fit(plants)
    storage = STORAGE_WATTS / RUN_FACTOR * HOURS / 1000  # what the app takes a plain warehouse to use
    cold, kinds = KINDS["coldstore"]["kwh_sqft"], [k for k in NAICS if k != "coldstore"]
    warehouse_peaks = {
        "Ordinary warehouses, from plant visits": stored,
        "Ordinary warehouses, 1986 to 1995, year's top": asked(ORDINARY, new=False),
    }
    cold_peaks = {
        "Cold storage, from plant visits": made_by(plants, "coldstore"),
        "Cold storage, 1986 to 1995, year's top": asked(["Cold storage"], new=False),
    }

    table(
        "Electricity in a year",
        "kWh a square foot",
        USE,
        [
            *(
                (f"Ordinary warehouses, {s}", of(ORDINARY, s), storage)
                for s in dict.fromkeys(r["source"] for r in buildings)
            ),
            ("Ordinary warehouses, national survey", asked(ORDINARY, new=True), storage),
            ("Distribution centers alone, owners' reports", of(["Distribution center"]), storage),
            ("Distribution centers alone, national survey", asked(["Distribution center"], new=True), storage),
            ("Cold storage, owners' reports", of(["Cold storage"]), cold),
            ("Cold storage, national survey", asked(["Cold storage"], new=True), cold),
            ("Cold storage, from plant visits", made_by(plants, "coldstore"), cold),
            *((called(k), made_by(plants, k), KINDS[k]["kwh_sqft"]) for k in kinds),
            ("All plants visited, against EIA's survey", made, SURVEY),
            ("Buildings owners call a factory", of(["Factory"]), SURVEY),
        ],
    )
    table(
        "The most it draws in a typical month, or in the whole year where it says so",
        "watts a square foot, against the running load the app plans",
        PEAK,
        [
            *((name, rows, STORAGE_WATTS) for name, rows in warehouse_peaks.items()),
            *((name, rows, run_watts("coldstore")) for name, rows in cold_peaks.items()),
            *((called(k), made_by(plants, k), run_watts(k)) for k in kinds),
            ("All plants visited, against EIA's survey", made, SURVEY_PEAK),
        ],
    )
    table(
        f"The same, only plants open {NONSTOP:,} hours a year or more, which is how the app plans an automated one",
        "watts a square foot, against the running load the app plans",
        PEAK,
        [
            *((called(k), made_by(never, k), run_watts(k)) for k in kinds),
            ("All of them, against EIA's survey", never, SURVEY_PEAK),
        ],
    )
    table(
        "How far the peak is above the yearly average",
        "times, against the app's rule",
        OVER,
        [
            *((name, rows, RUN_FACTOR) for name, rows in warehouse_peaks.items()),
            *((name, rows, KINDS["coldstore"]["swing"]) for name, rows in cold_peaks.items()),
            *((called(k), made_by(plants, k), KINDS[k]["swing"]) for k in kinds),
            ("All plants visited", made, RUN_FACTOR),
            (f"Plants open {NONSTOP:,} hours a year or more", never, SWING),
        ],
    )

    middle = lambda rows: np.median(column(rows, "kwh") / column(rows, "sqft"))
    print("\nWhat a plant that never stops uses in a year, against the middle plant of its kind")
    for name, rows, all_day in (
        *((called(k), made_by(plants, k), made_by(never, k)) for k in kinds),
        ("All plants visited", made, never),
    ):
        print(f"{name:<46}{len(all_day):>10,}{middle(all_day) / middle(rows):>10.1f}")

    print("\nThe metered peak against the service the app guesses from size (what it can carry around the clock)")
    for name, rows, is_factory in (
        ("Plants visited", made, True),
        ("The same, if guessed as warehouses", made, False),
        *((name, rows, False) for name, rows in warehouse_peaks.items()),
    ):
        guess = mw_of(1) * usual_all(column(rows, "sqft"), is_factory)
        part = column(rows, "peak_kw") / 1000 / guess
        part = part[np.isfinite(part)]
        low, half, top = np.percentile(part, (25, 50, 75))
        print(
            f"{name:<46}{len(part):>10,}  the middle one uses {half:.0%} of the guess, half use {low:.0%} to {top:.0%}, "
            f"{(part > 1).mean():.0%} draw more than it"
        )

    robots = [r for r in load("robot_warehouses", "truth") if r["kind"] == "warehouse"]
    whole, part = ([r for r in robots if r["robots"] == s] for s in ("All of it", "Part of it"))
    planned, stacked = KINDS["warehouse"]["kwh_sqft"], KINDS["fulfillment"]["kwh_sqft"]
    table(
        "Real robot warehouses, in a year",
        "kWh a square foot of roof, which is the size the app knows",
        USE,
        [("Robots all through it", whole, stacked), ("Robots in part of it", part, planned)],
    )
    table(
        "The same, where somebody says how big all its floors are together",
        "kWh a square foot of floor",
        USE_ON_EVERY_FLOOR,
        [("Robots all through it", whole, planned)],
    )
    roofs, draws = column(whole, "sqft"), column(whole, "kwh") / HOURS / 1000
    print(
        f"An average hour in the {len(whole)} with robots all through takes {np.median(draws):.1f} MW in the middle one. "
        f"{(draws > ask_watts('fulfillment') * roofs / 1e6).sum()} take more than the app would ask the utility for,\n"
        f"and {(draws > mw_of(1) * usual_all(roofs, False)).sum()} take more than the service it guesses they have."
    )

    app = Buildings()
    ids = [app.middles.get(tuple(map(float, r["building"].split(",")))) if r["building"] else None for r in buildings]
    known = [r for r, i in zip(buildings, ids) if i is not None]
    ids = np.array([i for i in ids if i is not None])
    sqft, average = app.sqft[ids], column(known, "kwh") / HOURS / 1000
    short = average > mw_of(1) * usual_all(sqft, app.factory[ids])
    owners = np.array([r["type"] == "Factory" for r in known])
    swing = np.nanmedian(column(made, "peak_kw") * HOURS / column(made, "kwh"))
    over = (average * swing > mw_of(1) * usual_all(sqft, False))[owners].mean()
    print(
        f"\nOn the app's own list: {len(known):,} metered buildings. {short.sum()} draw more on an average hour than the "
        f"guess can carry, so the guess is too small for them.\nOwners call {owners.sum()} of them a factory, and the "
        f"app knows {(owners & app.factory[ids]).sum()} of those. If their peaks stand {swing:.1f} times over their "
        f"average, as at the plants visited,\n{over:.0%} of them outgrow what the app guesses for a warehouse."
    )


if __name__ == "__main__":
    main()
