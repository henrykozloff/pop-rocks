"""Which utility most likely serves a spot, and what it charges industry.

Service territories overlap, so each one that covers the spot gets a vote from every point of proof
nearby (a substation it owns, or a street on its own capacity map). Closer proof counts for more.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from poprocks import names

REACH_MI = 25.0  # how far proof counts
SURE = 0.8  # share of the vote that makes the pick a safe one
# Where industry picks its own supplier. The price a utility reports there covers only the small customers
# who never picked one, so the state average is closer to what a factory would pay.
CHOICE = {"CT", "DE", "IL", "MA", "MD", "ME", "NH", "NJ", "NY", "OH", "PA", "RI", "TX"}


class Serving:
    def __init__(self, data_dir: str | Path):
        from shapely.geometry import Point, shape
        from shapely.strtree import STRtree

        self._Point = Point
        d = Path(data_dir)
        feats = json.loads((d / "utilities.json").read_text())["features"]
        s = json.loads((d / "serving.json").read_text())
        self.props = [f["properties"] for f in feats]
        self.geoms = [shape(f["geometry"]).buffer(0) for f in feats]
        self.tree = STRtree(self.geoms)
        self.x = np.asarray(s["x"], dtype=float) / 1000
        self.y = np.asarray(s["y"], dtype=float) / 1000
        self.u = np.asarray(s["u"], dtype=int)
        self.prices, self.averages = s["prices"], s["averages"]

    def territories(self, lon: float, lat: float) -> list[int]:
        return [int(i) for i in self.tree.query(self._Point(lon, lat), predicate="within")]

    def pick(
        self, lon: float, lat: float, here: list[int], skip_mi: float = 0.0
    ) -> tuple[int | None, bool, dict[int, float]]:
        """The territory with the most proof nearby, whether that is a safe call, and everyone's share of the proof."""
        if not here:
            return None, False, {}
        dx = (self.x - lon) * math.cos(math.radians(lat)) * 69
        dy = (self.y - lat) * 69
        mi = np.hypot(dx, dy)
        close = np.nonzero((mi <= REACH_MI) & (mi >= skip_mi))[0]
        weight, owner = 1 / (mi[close] + 0.5) ** 2, self.u[close]
        votes = {i: float(weight[owner == i].sum()) for i in here}
        total = sum(votes.values())
        # No proof nearby: the big investor owned utility first, then the smallest territory
        order = sorted(
            here, key=lambda i: (-votes[i], self.props[i]["type"] != "Investor owned", self.props[i]["area"])
        )
        best = order[0]
        return best, bool(len(here) == 1 or (total > 0 and votes[best] / total >= SURE)), votes

    def who(self, lon: float, lat: float) -> int | None:
        """The EIA number of the utility that most likely serves a spot."""
        best = self.pick(lon, lat, self.territories(lon, lat))[0]
        return None if best is None else self.props[best]["id"]

    def price(self, lon: float, lat: float, state: str | None) -> float | None:
        """Industrial price in cents per kWh."""
        return self.cents(self.pick(lon, lat, self.territories(lon, lat))[0], state)[0]

    def cents(self, i: int | None, state: str | None) -> tuple[float | None, bool]:
        """The utility's own price in this state, or the state average, and which of the two it is."""
        p = self.props[i] if i is not None else {}
        state = state or p.get("state")
        own = None if state in CHOICE else self.prices.get(f"{p.get('id')}|{state}")
        return (own, True) if own is not None else (self.averages.get(state), False)

    def describe(self, lon: float, lat: float, state: str | None) -> dict | None:
        """The utility's everyday name, its price, and who else it could be. The name is None where no retail utility is mapped."""
        best, sure, votes = self.pick(lon, lat, self.territories(lon, lat))
        if best is None:
            return {
                "name": None,
                "type": None,
                "sure": False,
                "others": [],
                "cents": self.averages.get(state),
                "state_cents": self.averages.get(state),
                "own_price": False,
            }
        p = self.props[best]
        state = state or p["state"]
        name_of = lambda i: names.utility(self.props[i]["id"], self.props[i]["name"], state)
        name = name_of(best)
        total = sum(votes.values())
        # Sister companies under one name count as one utility
        if total > 0:
            sure = bool(sum(v for i, v in votes.items() if name_of(i) == name) / total >= SURE)
        cents, own = self.cents(best, state)
        others = list(dict.fromkeys(n for n in map(name_of, sorted(votes, key=lambda i: -votes[i])) if n != name))[:2]
        return {
            "name": name,
            "type": p["type"],
            "sure": sure or len(votes) == 1,
            "others": others,
            "cents": cents,
            "state_cents": self.averages.get(state),
            "own_price": own,
        }
