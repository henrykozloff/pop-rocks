"""How often the app names the right utility, held against the states that publish their own map of who serves what.

    python3 scripts/check_serving.py

It asks who serves 400 buildings in each of those states twice: once with the state's map, which is taken as the truth,
and once without it, which is how the app answers in every other state."""

import random
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks import names  # noqa: E402
from poprocks.serving import Serving  # noqa: E402

EACH = 400


def main():
    serving, blind = Serving(ROOT / "data" / "app"), Serving(ROOT / "data" / "app")
    blind.by_state = lambda *_: ([], [])
    buildings = sqlite3.connect(ROOT / "data" / "buildings.db")
    called = lambda i, state: names.utility(serving.props[i]["id"], serving.props[i]["name"], state)
    count = defaultdict(lambda: defaultdict(int))
    random.seed(4)
    for state in sorted(serving.states):
        spots = buildings.execute("select lon, lat from buildings where state = ? order by id", (state,)).fetchall()
        for lon, lat in random.sample(spots, min(EACH, len(spots))):
            if not (here := serving.by_state(lon, lat, state)[0]):
                continue
            truth = {called(i, state) for i in here}
            guess = blind.describe(lon, lat, state)
            for c in (count[state], count["all"]):
                c["asked"] += 1
                c["right"] += guess["name"] in truth
                c["sure"] += guess["sure"]
                c["sure and right"] += guess["sure"] and guess["name"] in truth
                c["sure with the map"] += serving.describe(lon, lat, state)["sure"]
    print(f"{'':5}{'buildings':>10}{'right':>8}{'sure':>8}{'right when sure':>17}{'sure with the map':>19}")
    for state, c in count.items():
        shares = [c["right"] / c["asked"], c["sure"] / c["asked"], c["sure and right"] / max(1, c["sure"])]
        first, second, third, last = (f"{v:.0%}" for v in (*shares, c["sure with the map"] / c["asked"]))
        print(f"{state:5}{c['asked']:>10,}{first:>8}{second:>8}{third:>17}{last:>19}")


if __name__ == "__main__":
    main()
