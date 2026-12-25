"""How close is the guess at a building's electrical service? Checks poprocks/service.py against real listings that
say what they have (data/truth/services.csv), and against the city permits in the app (data/app/records.json). Then it
checks the permits themselves: a year on a building's own meter should fit through the service its permit names.

Usage (from the repo root):  python scripts/benchmark.py"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks.buildings import Buildings  # noqa: E402
from poprocks.records import Records, at_480, average_mw  # noqa: E402
from poprocks.service import VOLTS, mw_of, usual_amps  # noqa: E402

rows = list(csv.DictReader((ROOT / "data" / "truth" / "services.csv").open(encoding="utf-8")))
print(f"{'Building':<34}{'Square feet':>12}{'Has, amps':>11}{'Guess':>8}{'Guess / has':>13}")
off: dict[str, list[float]] = {}
for r in rows:
    # Bigger ones are sold in MW, so everything is put in amps at 480 volts
    has = float(r["amps"]) * float(r["volts"]) / VOLTS if r["amps"] else float(r["mw"]) * 1e6 / VOLTS / math.sqrt(3)
    guess = usual_amps(float(r["sqft"]), factory=r["use"] == "Factory")
    off.setdefault(r["use"], []).append(guess / has)
    print(
        f"{r['city'] + ', ' + r['state'] + ', ' + r['use'].lower():<34}{int(r['sqft']):>12,}{has:>11,.0f}{guess:>8,}{guess / has:>12.0%}"
    )
for use, ratios in off.items():
    print(f"{use}: {len(ratios)} buildings, the guess is {median(ratios):.0%} of what the middle one has")

b, filed = Buildings(), Records()
real, guesses, full = [], [], []
for spot in filed.spots() & b.middles.keys():
    i = b.middles[spot]
    row = {"lon": spot[0], "lat": spot[1], "sqft": int(b.sqft[i])}
    if permit := next((p for p in filed.permits(row) if p["covers"] == "building"), None):
        real.append(at_480(permit))
        guesses.append(usual_amps(row["sqft"], factory=bool(b.factory[i])))
        if meter := filed.meter(row):
            full.append(average_mw(meter, row) / mw_of(real[-1]))
off = [has / guess for has, guess in zip(real, guesses)]
near = sum(0.5 <= r <= 2 for r in off) / len(off)
print(
    f"\nCity permits: {len(off)} whole buildings. The middle one has {median(off):.2f} times the guess, and {near:.0%}"
)
print("are within half to twice. Only services of 600 amps and up were looked for, so small ones are missing here.")
print(
    f"Of these, {len(full)} have a meter too. Over a year it drew {median(full):.0%} of what the permit's service can carry in"
)
print(f"the middle one, and {max(full):.0%} in the fullest.")
