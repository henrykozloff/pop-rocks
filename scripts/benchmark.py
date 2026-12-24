"""How close is the guess at a building's electrical service? Checks poprocks/service.py against real listings that
say what they have (data/truth/services.csv).

Usage (from the repo root):  python scripts/benchmark.py"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks.service import VOLTS, usual_amps  # noqa: E402

rows = list(csv.DictReader((ROOT / "data" / "truth" / "services.csv").open()))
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
