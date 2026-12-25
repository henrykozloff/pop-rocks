"""Which utility most likely serves a spot, and what it charges industry.

Service territories overlap, so each one that covers the spot gets a vote from every point of proof
nearby (a substation it owns, or a street on its own capacity map). Closer proof counts for more. They
have holes too, so the utilities listed for the closest ZIP code get to say who is missing.

A city that runs its own utility rarely owns the big substations around it, so proof alone would always hand it to the
neighbor. Where its territory is drawn along its city limits, the city wins inside them.

Where the state publishes its own map of who serves what (service_areas.npz), all of that only fills its gaps. Held
against those maps at 7,900 buildings, the rest names the right utility five times in six, and 94 times in 100 where it
says it is sure (scripts/check_serving.py).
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
RIVALS = {"Co-op", "Investor owned"}  # one more of these around the spot, and the pick is wrong one time in four
EDGE_DEG = 0.002  # about 200 meters: this close to a border on a state's map it could be either side
BESIDE_DEG = 0.1  # how far past its city limits a town's own utility could still be the one
# What is left of "City of Batavia" and "Rochelle Municipal Utilities" without these is the town
NOT_A_TOWN = re.compile(
    r"\(\w+\)|\b(?:(?:city|town|village|borough) (?:utilities )?of|mun|municipal\w*|elec\w*|light\w*|lgt|power|pwr"
    r"|energy|util\w*|water|wtr|sewer|gas|public|works|wks|cpw|dep\w*|board|combined|regional|system|sys|services?|serv"
    r"|plant|comm|commission\w*|communications|corporation|authority|and|of)\b|[^a-z ]"
)
# Where industry picks its own supplier. The price a utility reports there covers only the small customers
# who never picked one, so the state average is closer to what a factory would pay.
CHOICE = {"CT", "DE", "IL", "MA", "MD", "ME", "NH", "NJ", "NY", "OH", "PA", "RI", "TX"}


def town_of(name: str) -> str:
    """The town a utility is named after, and a town's own name written the same way."""
    return "".join(NOT_A_TOWN.sub(" ", name.lower().replace("saint ", "st ")).split())


# Business parks and old bases that run an electric grid of their own, as west, south, east and north. No map of who serves
# where has them right. The page behind each one is in data/MANIFEST.md
OWN_GRID = {
    "Devens Utilities": (-71.632, 42.525, -71.5855, 42.5495),
    "The Navy Yard's own utility (PIDC)": (-75.205, 39.884, -75.16, 39.8985),
    "Island Energy (Pittsburg Power Company)": (-122.295, 38.07, -122.2585, 38.1135),
    "Brunswick Landing Electric Utility": (-69.95, 43.88, -69.918, 43.908),
    "Grand River Dam Authority": (-95.34, 36.205, -95.27, 36.248),  # MidAmerica Industrial Park, Oklahoma
    "GF Power (GlobalFoundries)": (-73.105, 44.476, -73.096, 44.4815),
}


class Serving:
    def __init__(self, data_dir: str | Path):
        from shapely.geometry import Point, shape
        from shapely.strtree import STRtree

        self._Point = Point
        d = Path(data_dir)
        feats = json.loads((d / "utilities.json").read_bytes())["features"]
        s = json.loads((d / "serving.json").read_bytes())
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
        self._read_states(d / "service_areas.npz")
        # A utility is drawn once for every state it is in. The few without a number get one of their own, below zero
        self.ids = np.array([p["id"] or -i for i, p in enumerate(self.props, 1)])
        self.towns: dict[tuple, list[int]] = {}
        for i, p in enumerate(self.props):
            if p["type"] in OWNED:
                self.towns.setdefault((town_of(p["name"]), p["state"]), []).append(i)

    def _read_states(self, path: Path) -> None:
        """The states' own maps: the outlines, and who serves inside each one."""
        import shapely

        f = np.load(path)
        about = json.loads(str(f["about"]))
        self.states = about["states"]
        corners = np.cumsum(f["step"], axis=0) / about["scale"]
        outlines = shapely.from_ragged_array(shapely.GeometryType.POLYGON, corners, (f["rings"], f["polygons"]))
        self.drawn, self.drawn_u, self.drawn_state = shapely.STRtree(outlines), f["u"], f["state"]
        self.props += about["more"]  # the ones only a state's map knows
        self.on_map = {(self.props[u]["id"], s) for u, s in zip(self.drawn_u.tolist(), self.drawn_state.tolist())}

    def by_state(self, lon: float, lat: float, state: str | None = None) -> tuple[list[int], list[int]]:
        """Who serves the spot on its state's own map, and who serves close enough to be the one too."""
        spot = self._Point(lon, lat)
        around = self.drawn.query(spot, predicate="dwithin", distance=EDGE_DEG)
        inside = self.drawn.query(spot, predicate="within")
        here, close = (
            [self.drawn_u[i].item() for i in at if state in (None, self.drawn_state[i])] for at in (inside, around)
        )
        here = list(dict.fromkeys(here))
        return here, [u for u in dict.fromkeys(close) if u not in here] if here else []

    def _sells(self, i: int, state: str | None) -> bool:
        """Whether a utility sells power in a state. City limits near a river are drawn into the next one."""
        return state in (None, *self.props[i].get("states", [state]))

    def territories(self, lon: float, lat: float, state: str | None = None) -> list[int]:
        """Everyone whose territory covers the spot."""
        cover = self.tree.query(self._Point(lon, lat), predicate="within").tolist()
        return [i for i in cover if self._sells(i, state)]

    @staticmethod
    def _miles(lon: float, lat: float, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        return np.hypot((x - lon) * math.cos(math.radians(lat)) * 69, (y - lat) * 69)

    def who_at(self, lon: float, lat: float, state: str | None = None, skip_mi: float = 0.0) -> tuple:
        """Who most likely serves the spot, whether that is a safe call, everyone's share of the proof, and the
        utilities listed for its ZIP code. A territory that covers the spot wins, unless the ZIP code doesn't have it.
        Before all that comes the state's own map, where it has one."""
        here, near = self.by_state(lon, lat, state)
        if here:
            best, _, votes = self.pick(lon, lat, here, skip_mi)
            if (city := self._unmapped_city(lon, lat, state)) is not None:
                return city, False, {city: 0.0, **votes}, [city, *here]
            if len(here) > 1 and (own := [i for i in here if self.props[i]["type"] == "City owned"]):
                best = own[0]  # drawn over the big utility around it
            return best, len(here) == 1 and not near, votes | dict.fromkeys(near, 0.0), here
        mi = self._miles(lon, lat, self.x, self.y)
        beyond = self.u[self.beyond & (mi <= BEYOND_MI) & (mi >= skip_mi)].tolist()
        mi = self._miles(lon, lat, self.zip_x, self.zip_y)
        listed = self.zip_u[at] if mi[at := int(mi.argmin())] < ZIP_MI else []
        beyond, listed = ([i for i in found if self._sells(i, state)] for found in (beyond, listed))

        cover = self.territories(lon, lat, state)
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

    def _unmapped_city(self, lon: float, lat: float, state: str | None) -> int | None:
        """A city's own utility, inside its limits, when the state's map leaves it out. Ohio's draws none of them."""
        missing = [i for i in self.cities.intersection(self.territories(lon, lat, state)) if not self._mapped(i, state)]
        return min(missing, key=lambda i: self.props[i]["area"], default=None)

    def _mapped(self, i: int, state: str | None) -> bool:
        """Whether a utility is on the state's own map."""
        p = self.props[i]
        return (p["id"], state or p["state"]) in self.on_map

    def pick(
        self, lon: float, lat: float, here: list[int], skip_mi: float = 0.0
    ) -> tuple[int | None, bool, dict[int, float]]:
        """The territory with the most proof nearby, whether that is a safe call, and everyone's share of the proof."""
        if not here:
            return None, False, {}
        mi = self._miles(lon, lat, self.x, self.y)
        close = np.nonzero((mi <= REACH_MI) & (mi >= skip_mi))[0]
        weight, owner = 1 / (mi[close] + 0.5) ** 2, self.u[close]
        votes = {i: float(weight[self.ids[owner] == self.ids[i]].sum()) for i in here}
        total = sum(votes.values())
        # No proof nearby: the big investor owned utility first, then the smallest territory
        kind, area = lambda i: self.props[i]["type"] != "Investor owned", lambda i: self.props[i].get("area", 0)
        order = sorted(here, key=lambda i: (-votes[i], kind(i), area(i)))
        best = order[0]
        return best, bool(len(here) == 1 or (total > 0 and votes[best] / total >= SURE)), votes

    @staticmethod
    def own_grid(lon: float, lat: float) -> str | None:
        """The utility of a business park that runs its own, when the spot is inside one."""
        return next((name for name, (w, s, e, n) in OWN_GRID.items() if w <= lon <= e and s <= lat <= n), None)

    def who(self, lon: float, lat: float, state: str | None = None) -> int | None:
        """The EIA number of the utility that most likely serves a spot. None in a park with a grid of its own."""
        if self.own_grid(lon, lat):
            return None
        best = self.who_at(lon, lat, state)[0]
        return None if best is None else self.props[best]["id"]

    def price(self, lon: float, lat: float, state: str | None) -> float | None:
        """Industrial price in cents per kWh."""
        if self.own_grid(lon, lat):
            return self.averages.get(state)
        return self.cents(self.who_at(lon, lat, state)[0], state)[0]

    def cents(self, i: int | None, state: str | None) -> tuple[float | None, bool]:
        """The utility's own price in this state, or the state average, and which of the two it is."""
        p = self.props[i] if i is not None else {}
        state = state or p.get("state")
        own = None if state in CHOICE else self.prices.get(f"{p.get('id')}|{state}")
        return (own, True) if own is not None else (self.averages.get(state), False)

    def describe(self, lon: float, lat: float, state: str | None, town: str = "") -> dict | None:
        """The utility's everyday name, its price, and who else it could be when that isn't sure. The name is None where no
        retail utility is mapped. When the building's `town` runs a utility of its own, that one is always named. A park
        with its own grid comes first of all, with the utility around it as the other one to try."""
        told, park = self._describe(lon, lat, state, town), self.own_grid(lon, lat)
        if not park or told["name"] == park:
            return told
        average = self.averages.get(state)
        others = [told["name"]] if told["name"] else []
        return {**told, "name": park, "type": "", "sure": False, "others": others, "map": None} | {
            "cents": average,
            "own_price": False,
        }

    def _describe(self, lon: float, lat: float, state: str | None, town: str = "") -> dict:
        best, _, votes, listed = self.who_at(lon, lat, state)
        mapped = bool(self.by_state(lon, lat, state)[0])
        if best is None:
            return {
                "name": None,
                "type": None,
                "sure": False,
                "others": [],
                "cents": self.averages.get(state),
                "state_cents": self.averages.get(state),
                "own_price": False,
                "map": None,
            }
        p = self.props[best]
        state = state or p["state"]
        name_of = lambda i: names.utility(self.props[i]["id"], self.props[i]["name"], state)
        name = name_of(best)  # sister companies under one name count as one utility
        rest = [i for i in sorted(votes, key=lambda i: -votes[i]) if name_of(i) != name]
        others = list(dict.fromkeys(map(name_of, rest)))
        total = sum(votes.values())
        proven = total > 0 and 1 - sum(votes[i] for i in rest) / total >= SURE
        alone = not others or not mapped and proven and not any(self.props[i]["type"] in RIVALS for i in rest)
        spot, own = self._Point(lon, lat), self.towns.get((town_of(town), state), ())
        own = [i for i in own if not (mapped and self._mapped(i, state))]  # that map would have said so
        beside = [name_of(i) for i in own if i in listed or self.geoms[i].distance(spot) < BESIDE_DEG]
        if beside and name not in beside:
            others, alone = [beside[0], *(o for o in others if o != beside[0])], False
        sure = bool(alone and (not listed or name in map(name_of, listed)))
        cents, own = self.cents(best, state)
        return {
            "name": name,
            "type": p["type"],
            "sure": sure,
            "others": [] if sure else others[:2],
            "cents": cents,
            "state_cents": self.averages.get(state),
            "own_price": own,
            "map": self.states[state] if mapped else None,  # whose map says so
        }
