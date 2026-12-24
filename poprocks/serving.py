"""Which utility most likely serves a spot, and what it charges industry.

Service territories overlap, so each one that covers the spot gets a vote from every point of proof
nearby (a substation it owns, or a street on its own capacity map). Closer proof counts for more. They
have holes too, so the utilities listed for the closest ZIP code get to say who is missing.

A city that runs its own utility rarely owns the big substations around it, so proof alone would always hand it to the
neighbor. Where its territory is drawn along its city limits, the city wins inside them.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np

from poprocks import names

REACH_MI = 25.0  # how far proof counts
BEYOND_MI = 5.0  # a utility drawn too small serves this far around a substation of its own outside its territory
ZIP_MI = 8.0  # how far away the buildings of a ZIP code can be to speak for a spot
SURE = 0.8  # share of the vote that makes the pick a safe one
OWNED = {"City owned", "Public power district"}
BESIDE_DEG = 0.1  # how far past its city limits a town's own utility could still be the one
# What is left of "City of Batavia" and "Rochelle Municipal Utilities" without these is the town
NOT_A_TOWN = re.compile(
    r"\(\w+\)|\b(?:(?:city|town|village|borough) of|municipal\w*|electric\w*|light\w*|power|util\w*|water|sewer|gas"
    r"|public|works|dep\w*|board|system|services?|plant|commission\w*|authority|and|of)\b|[^a-z ]"
)
# Where industry picks its own supplier. The price a utility reports there covers only the small customers
# who never picked one, so the state average is closer to what a factory would pay.
CHOICE = {"CT", "DE", "IL", "MA", "MD", "ME", "NH", "NJ", "NY", "OH", "PA", "RI", "TX"}


def town_of(name: str) -> str:
    """The town a utility is named after, and a town's own name written the same way."""
    return "".join(NOT_A_TOWN.sub(" ", name.lower().replace("saint ", "st ")).split())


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
        # The map leaves holes: Everett isn't in the territory of Snohomish County's PUD, but its substations are there
        self.beyond = np.arange(len(self.u)) >= len(self.u) - s["beyond"]
        z = s["zips"]
        self.zip_x, self.zip_y = np.asarray(z["x"], dtype=float) / 1000, np.asarray(z["y"], dtype=float) / 1000
        self.zip_u = z["u"]
        self.prices, self.averages = s["prices"], s["averages"]
        self.cities = set(s["cities"])  # the city utilities drawn along their city limits (scripts/build_serving.py)
        self.towns: dict[tuple, list[int]] = {}
        for i, p in enumerate(self.props):
            if p["type"] in OWNED:
                self.towns.setdefault((town_of(p["name"]), p["state"]), []).append(i)

    def territories(self, lon: float, lat: float) -> list[int]:
        """Everyone whose territory covers the spot."""
        return [int(i) for i in self.tree.query(self._Point(lon, lat), predicate="within")]

    @staticmethod
    def _miles(lon: float, lat: float, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        return np.hypot((x - lon) * math.cos(math.radians(lat)) * 69, (y - lat) * 69)

    def who_at(self, lon: float, lat: float, skip_mi: float = 0.0) -> tuple:
        """Who most likely serves the spot, whether that is a safe call, everyone's share of the proof, and the
        utilities listed for its ZIP code. A territory that covers the spot wins, unless the ZIP code doesn't have it."""
        mi = self._miles(lon, lat, self.x, self.y)
        beyond = self.u[self.beyond & (mi <= BEYOND_MI) & (mi >= skip_mi)].tolist()
        mi = self._miles(lon, lat, self.zip_x, self.zip_y)
        listed = self.zip_u[at] if mi[at := int(mi.argmin())] < ZIP_MI else []

        cover = self.territories(lon, lat)
        best = self.pick(lon, lat, cover, skip_mi)[0]
        leader, sure, votes = self.pick(lon, lat, list(dict.fromkeys([*cover, *beyond])), skip_mi)
        if city := self.cities.intersection(cover):
            best = min(city, key=lambda i: self.props[i]["area"])
            return best, sure and best == leader, votes, listed
        if listed and best not in listed:
            best, sure, votes = self.pick(lon, lat, list(dict.fromkeys([*cover, *beyond, *listed])), skip_mi)
        elif not listed and not votes.get(best):
            best = leader
        return best, sure and (best == leader or best in listed), votes, listed

    def pick(
        self, lon: float, lat: float, here: list[int], skip_mi: float = 0.0
    ) -> tuple[int | None, bool, dict[int, float]]:
        """The territory with the most proof nearby, whether that is a safe call, and everyone's share of the proof."""
        if not here:
            return None, False, {}
        mi = self._miles(lon, lat, self.x, self.y)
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
        best = self.who_at(lon, lat)[0]
        return None if best is None else self.props[best]["id"]

    def price(self, lon: float, lat: float, state: str | None) -> float | None:
        """Industrial price in cents per kWh."""
        return self.cents(self.who_at(lon, lat)[0], state)[0]

    def cents(self, i: int | None, state: str | None) -> tuple[float | None, bool]:
        """The utility's own price in this state, or the state average, and which of the two it is."""
        p = self.props[i] if i is not None else {}
        state = state or p.get("state")
        own = None if state in CHOICE else self.prices.get(f"{p.get('id')}|{state}")
        return (own, True) if own is not None else (self.averages.get(state), False)

    def describe(self, lon: float, lat: float, state: str | None, town: str = "") -> dict | None:
        """The utility's everyday name, its price, and who else it could be. The name is None where no retail utility is
        mapped. When the building's `town` runs a utility of its own, that one is always named."""
        best, _, votes, listed = self.who_at(lon, lat)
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
        name = name_of(best)  # sister companies under one name count as one utility
        others = list(dict.fromkeys(n for n in map(name_of, sorted(votes, key=lambda i: -votes[i])) if n != name))
        total, same = sum(votes.values()), sum(v for i, v in votes.items() if name_of(i) == name)
        alone = not others or total > 0 and same / total >= SURE
        spot, own = self._Point(lon, lat), self.towns.get((town_of(town), state), ())
        beside = [name_of(i) for i in own if i in listed or self.geoms[i].distance(spot) < BESIDE_DEG]
        if beside and name not in beside:
            others, alone = [beside[0], *(o for o in others if o != beside[0])], False
        cents, own = self.cents(best, state)
        return {
            "name": name,
            "type": p["type"],
            "sure": bool(alone and (not listed or name in map(name_of, listed))),
            "others": others[:2],
            "cents": cents,
            "state_cents": self.averages.get(state),
            "own_price": own,
        }
