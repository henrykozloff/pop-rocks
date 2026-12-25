"""Finds the real building behind an address someone typed in a list.

Two thirds of the buildings have an address on the map. For the rest the street helps: a listing on Barry Drive of
338,000 square feet is the one roof of about that size beside Barry Drive. A building that can't be told from its
neighbors stays off the map, and the list says so."""

from __future__ import annotations

import difflib
import re
from functools import cached_property, lru_cache

import numpy as np
import shapely
from sqlalchemy import and_, or_, select

from poprocks.around import M_PER_MI, Local
from poprocks.atlas import miles_between
from poprocks.buildings import NEXT_TOWN, SHORT, SIDES, STREETS, Buildings, as_place, buildings, clash, key
from poprocks.names import STATES
from poprocks.places import Places, abroad, plain
from poprocks.streets import Streets

TOWN_MI = 15  # how far from the middle of town a listed building may stand
AREA_MI = 40  # or from the middle of the other buildings in the list, when the line names no town
SAME = 0.10  # how far a roof on the map can be off from the size in a listing
CLEAR = 0.05  # how much closer than the next one it has to be, when two fit
EXACT = 0.006, 0.02  # or this close, with the next one at least this far off
NEXT_DOOR = 20  # how far off the house number on the map can be
DOWN_THE_ROAD = 100  # or this far, when the size is the same to the percent
BESIDE = 250  # meters from the walls to the street it is on
WAYS = STREETS | {
    "ter",
    "tpke",
    "sq",
    "expy",
    "street",
    "sr",
    "us",
    "state",
    "route",
    "rte",
    "highway",
    "interstate",
    "i",
    "pike",
    "run",
}
ENDS = {*SHORT, *SHORT.values(), "way", "bl", "circle", "terrace", "trail"} - SIDES - {"north", "south", "east", "west"}
BY_NAME = {name.lower(): state for state, name in STATES.items()}
# A state is in capitals, and it isn't the start of a name: "LA MIRADA, CA" is in California. "Home Depot DC" is a
# distribution center
CAPITALS = (
    rf"\b(?:{'|'.join(s for s in STATES if s != 'DC')}|(?:(?<=[Ww]ashington )|(?<=WASHINGTON )|(?<=, )|(?<=\t)|^)DC)\b"
)
CODE = re.compile(rf"{CAPITALS}(?!\.?\s+[A-Za-z])")
SPELLED = re.compile(rf"\b(?:{'|'.join(sorted(BY_NAME, key=len, reverse=True))})\b(?!\s+[a-z])", re.I)
# In small letters it comes after a comma and ends something: "columbus, ga - 200,000 SF"
SMALL = re.compile(rf"(?<=, )(?:{'|'.join(STATES)})\b(?=\.?\s*(?:$|[,;:|()–-]|\d{{5}}\b))", re.I)
LOOSE = re.compile(CAPITALS)  # "Dallas TX Industrial"
ZIP = re.compile(r"(?<![\d,.])(\d{5})(?:-\d{4})?(?![\d,.]*\d)")


# Rural addresses are mostly written short: "1438 CR 2321", "1105 SH 36"
SHORTER = [
    (
        re.compile(
            r"\b(?:c\.?r\.?|co\.?\s+r(?:oa)?d\.?|cty\.?\s+r(?:oa)?d\.?|county\s+(?:rd\.?|hwy|highway))(?=\s+\w)", re.I
        ),
        "county road",
    ),
    (re.compile(r"\bs\.?h\.?(?=\s+\d)", re.I), "state highway"),
    (re.compile(r"\bfarm\s+to\s+market\b", re.I), "fm"),
]


def core(street: str) -> str:
    """What is left of a street's name for two spellings to agree on: "West 12th St." and "W 12 Street" are both 12."""
    street = re.split(r"\b(?:suite|ste|unit)\b|#", street, maxsplit=1, flags=re.I)[0]
    for short, long in SHORTER:
        street = short.sub(long, street)
    words = [re.sub(r"^(\d+)(?:st|nd|rd|th|[nsew])$", r"\1", w) for w in key(street).split()]
    left = [w for w in words if w not in WAYS and w not in SIDES]
    if any(
        w in ("hwy", "sr", "us", "route", "rte", "highway") for w in words
    ):  # "SD Highway 169" is also "Highway 169"
        left = [w for w in left if any(c.isdigit() for c in w)] or left
    return " ".join(left or words)


def way(street: str) -> str:
    """What kind of street it says it is: "avenue" for "300 S 55th Ave"."""
    words = [w for w in key(street).split() if w not in SIDES]
    return SHORT.get(words[-1], words[-1]) if len(words) > 1 and words[-1] in ENDS else ""


def another(a: str, b: str) -> bool:
    """55th Street and 55th Avenue are miles apart in Phoenix. Oak Street and Oak Avenue are mostly a slip."""
    return core(a).isdigit() and bool(way(a) and way(b)) and way(a) != way(b)


def halves(street: str) -> tuple[str, str]:
    """The house number and the street. Austin numbers some of its warehouses "16300 1/2"."""
    m = re.match(r"\s*((?:[nsew]\d{0,3}[nsew]?)?\d+)(?:-\d+)?(?:\s+\d/\d)?\s+(.*)", street, re.I)
    return (m[1].lower(), m[2]) if m else ("", street)


def state_in(words: str) -> re.Match | None:
    """Where some words say their state. It comes after the town, so one at the very start only counts on its own."""
    for how in CODE, SPELLED, SMALL, LOOSE:
        if found := list(how.finditer(words)):
            after = [m for m in found if m.start()] or found
            return after[-1] if how is SPELLED else after[0]
    return None


def alike(a: str, b: str) -> bool:
    """The same street with a typo in it: "Cajon Raod" and "Cajon". Numbers have to agree, and Westpark isn't Eastpark."""
    fixed = lambda s: re.findall(r"\d+|\b(?:north|south|east|west)", s)
    if fixed(a) != fixed(b) or not a or not b:
        return False
    meant = " ".join(w for w in a.split() if not difflib.get_close_matches(w, ENDS, 1, 0.75))
    like = lambda x: min(len(x), len(b)) > 3 and difflib.SequenceMatcher(None, x, b).ratio() >= 0.86
    return meant == b or like(a) or like(meant)


def off(a: float, b: float) -> float:
    return abs(np.log(a / b))


class Placing:
    def __init__(self, b: Buildings, streets: Streets, places: Places):
        self.b, self.streets, self.places = b, streets, places
        places.learn(b)

    # ---------- which town ----------

    def where(self, words: str) -> dict | None:
        """The place some words start with, like "Ontario, CA 91761, 2,000 amps": its `state` and `zip` when they say,
        and `spots`, the towns it could be. A town is never looked for in another state than the one that was typed."""
        words = re.sub(r"\s*,\s*(?!\d)", ", ", " ".join(re.sub(r"[()]", " ", words).split()))[:90]
        if abroad(words):  # Hamilton, ON isn't Hamilton, OH
            return {"state": "--", "zip": "", "city": "", "spots": []}
        state = state_in(words)
        code = next((m for m in ZIP.finditer(words) if m[1] in self.places.zips), None)
        ends = [m.start() for m in (state, code) if m and m.start()]
        name = "" if state and not state.start() else words[: min(ends)] if ends else re.split(r"\d", words)[0]
        name = plain(re.split(r"[,;:|]\s*|\s[-–]\s", name.strip(" ,;:|.-–"))[-1 if ends else 0])
        state = state and (state[0].upper() if len(state[0]) == 2 else BY_NAME[state[0].lower()])
        out = {"state": state or "", "zip": "", "city": name if ends else "", "spots": []}
        if code:
            label, lon, lat = self.places.zips[code[1]]
            if not state or label.endswith(f", {state}"):
                spot = {"label": label, "lon": lon, "lat": lat, "pop": 0}
                return {**out, "state": label[-2:], "zip": code[1], "spots": [spot]}
        parts = name.split()
        for i in range(len(parts) if state else 1):  # "South Austin, TX" is in Austin, TX
            tail = " ".join(parts[i:])
            if found := self.places.named(tail, state or "", whole=not i):
                spots = [{"label": f"{t[1]}, {t[2]}", "lon": t[3], "lat": t[4], "pop": t[5]} for t in found]
                return {**out, "city": tail, "spots": spots[: 1 if state else 9]}
        return out if state else None

    def land(self, spot: dict | None, state: str) -> dict | None:
        """A spot to stand in for a building that isn't on the map: the closest one that is, so it is never out at sea.
        Without a town it is one in the middle of the state."""
        b = self.b
        inside = np.nonzero(b.state == state)[0] if state else np.arange(len(b))
        if not len(inside) or not (spot or state):
            return None
        lon, lat = (spot["lon"], spot["lat"]) if spot else (np.median(b.lon[inside]), np.median(b.lat[inside]))
        i = inside[np.argmin(miles_between(lon, lat, b.lon[inside], b.lat[inside]))]
        city = spot["label"].rpartition(", ")[0] if spot else ""
        return {"lon": float(b.lon[i]), "lat": float(b.lat[i]), "city": city, "state": state or str(b.state[i])}

    # ---------- which building ----------

    def find(self, street: str, place: dict | None, town: dict | None, sqft: int | None) -> tuple[dict, str] | None:
        """The building and how it was told: by its "address", or by its "street" and size. `town` is the one of the
        place's spots to look around."""
        number, name = halves(street)
        if not name:
            return None
        place = place or {"state": "", "zip": "", "city": ""}
        state = town["label"][-2:] if town and "label" in town else place["state"]
        rows = self._numbered(number, name, state, place, town)
        apart = lambda r: off(r["sqft"], sqft) if sqft else -r["sqft"]
        if not rows and not town and place["city"]:  # a town nobody knows
            place = {**place, "city": ""}
            rows = self._numbered(number, name, state, place, town)
        if not town and not place["city"]:  # every state has a 100 Main Street, so only its size can say which
            rows = [r for r in rows if sqft and off(r["sqft"], sqft) < (SAME if state else 0.02)]
            return (rows[0], "address") if len(rows) == 1 else None
        if rows:
            # Its own ZIP code or town first, then the street spelled the same way, and only then the size.
            # One address can cover a whole campus
            whole = key(name)
            spelled = lambda r: key(halves(r["address"])[1]) == whole
            best = min(rows, key=lambda r: (-self.home(r, place), not spelled(r), apart(r)))
            if how := self.sure(best, place, sqft):
                return best, how
        if not sqft or not town:
            return None
        found = self._next_door(number, name, state, place, sqft) or self._beside(
            name, town, sqft, state, number, place
        )
        return (found, "street") if found else None

    def titled(self, name: str, place: dict | None, sqft: int | None) -> tuple[dict, str] | str | None:
        """The building with this name on the map, or the one that Pop Rocks calls "Building on Kennedy Road" because it
        has none, and how sure that is. When the size can't tell which one of several it is, it says so instead."""
        if not place or not (start := key(name)):
            return None
        c, on = buildings.c, re.match(r"Building (?:on )?(.+)", name)
        rows = self.b._rows(select(buildings).where(c.name_key >= start, c.name_key < start + "~"))
        same = [r for r in rows if key(r["name"]) == start]
        rows = same or [r for r in rows if key(r["name"]).startswith(f"{start} ")]
        if not rows and on:
            nameless = and_(c.street == on[1], c.address == "", c.name == "")
            numbered = c.name_key == key(on[1])  # "Building 689" is only 689 on the map
            it = numbered if re.fullmatch(r"\d+[a-z]?", on[1], re.I) else nameless
            rows = same = self.b._rows(select(buildings).where(it))
        fits = [(self.stands(r, place), r) for r in rows]
        best = max((n for n, _ in fits), default=0)
        rows = [r for n, r in fits if n and n == best]
        if len(rows) > 1 and sqft:
            apart = lambda r: off(r["sqft"], sqft)
            rows.sort(key=apart)
            if apart(rows[0]) <= SAME and (apart(rows[1]) > SAME or apart(rows[0]) <= 0.005 < apart(rows[1])):
                rows = rows[:1]
        if len(rows) > 1:
            there = f"The map has {len(rows)} buildings like that there"
            if not sqft:
                return f"{there}. Add a size to the line to tell which one it is."
            if close := sum(apart(r) <= SAME for r in rows):
                return f"{there}, and {close} of them are about {sqft:,} sq ft. Its street number would tell which one it is."
            low, high = min(r["sqft"] for r in rows), max(r["sqft"] for r in rows)
            return f"{there}, from {low:,} to {high:,} sq ft, but none is close to {sqft:,}."
        return (rows[0], "address" if same else "street") if rows else None

    def _next_door(self, number: str, name: str, state: str, place: dict, sqft: int) -> dict | None:
        """The one building of about that size a few numbers down the same street: 830 Westwood is on the map as 900."""
        city = place["city"]
        if not number or not city:
            return None
        fits = []
        for r in self._towns(state, city[:2]):
            its, on = halves(r["address"] or "")
            if (
                its.isdigit()
                and number.isdigit()
                and plain(r["city"]) == city
                and core(on) == core(name)
                and not another(on, name)
            ):
                doors, apart = abs(int(its) - int(number)), off(r["sqft"], sqft)
                if doors <= NEXT_DOOR and apart <= SAME or doors <= DOWN_THE_ROAD and apart <= 0.01:
                    fits.append((apart, r["id"], r))
        fits.sort()
        return dict(fits[0][2]) if len(fits) == 1 or fits and fits[1][0] - fits[0][0] > 0.02 else None

    @lru_cache(maxsize=32)  # a list often stays in a few towns
    def _towns(self, state: str, begins: str) -> list[dict]:
        """Every building in the towns that begin with these two letters."""
        c = buildings.c
        return self.b._rows(select(buildings).where(c.state == state, c.city.ilike(f"{begins}%")))

    def home(self, r: dict, place: dict) -> int:
        """2 when the building says it is in the very ZIP code that was typed, 1 for the same town, or else 0."""
        if place["zip"] and (r["zip"] or "")[:5] == place["zip"]:
            return 2
        called = self.places.called
        return int(bool(place["city"]) and called(r["city"], r["state"]) == called(place["city"], r["state"]))

    def stands(self, r: dict, place: dict, reach: float = TOWN_MI) -> int:
        """How well a building fits the place that was typed: 3 or 2 for its ZIP code or town, 1 for one close by, since
        the map often files a building under the next town, and 0 for any other."""
        if place["state"] not in ("", r["state"]):
            return 0
        if home := self.home(r, place):
            return home + 1
        if place["zip"] and r["zip"]:  # it says itself that it is somewhere else
            return 0
        return int(any(miles_between(s["lon"], s["lat"], r["lon"], r["lat"]) <= reach for s in place["spots"]))

    def sure(self, r: dict, place: dict, sqft: int | None) -> str:
        """How the right number on the right street was told. In its own town that is enough. In the next one the size
        has to agree, or else it is only the closest match, and a roof under half the size isn't the one at all."""
        if self.home(r, place) or sqft and off(r["sqft"], sqft) <= SAME:
            return "address"
        return "" if sqft and r["sqft"] < sqft / 2 else "street"

    def search(self, query: str) -> list[dict]:
        """Buildings for the search box. One in the next town comes after the town that was typed."""
        street, place = self.places.ending(query)
        if not place:
            return self.b.search(street)
        found = self.b.search(street, lambda r: self.stands(r, place), place["state"])
        if not found and not place["state"]:  # "100 Old Columbus" can be a street that is still being typed
            return self.b.search(query)
        if found and found[0]["sub"].startswith(NEXT_TOWN):  # likely the one, but it says another town, so ask
            return [*self.places.town_in(query), *({**f, "maybe": True} for f in found)]
        return found

    def on_street(self, query: str, limit: int = 5) -> list[dict]:
        """A third of the buildings have no address of their own, only a street. So when a number isn't on the map, it
        could be one of those, on that street in or near that town. The biggest come first."""
        street, place = self.places.ending(query)
        number, name = halves(street)
        if not place or not core(name):
            return []
        town, found = place["spots"][0], []
        for r in self.b.around(town["lon"], town["lat"], TOWN_MI * M_PER_MI, place["state"] or town["label"][-2:]):
            on = halves(r["address"])[1] or r["street"] or ""
            if core(on) == core(name) and not another(on, name) and not clash(key(name).split(), key(on).split()):
                if not number or not r["address"]:  # one with another number of its own isn't it
                    found.append(r)
        found = [r for r in found if self.home(r, place)] or found
        found.sort(key=lambda r: -r["sqft"])
        return [as_place(r, "On that street, ") | {"maybe": True} for r in found[:limit]]

    def at(self, street: str, place: dict | None, town: dict | None = None) -> list[dict]:
        """Every building at an address: one roof, or the many of a campus. One in the next town only counts when the
        town that was typed has none."""
        number, name = halves(street)
        place = place or {"state": "", "zip": "", "city": ""}
        state = town["label"][-2:] if town and "label" in town else place["state"]
        rows = self._numbered(number, name, state, place, town)
        return [r for r in rows if self.home(r, place)] or rows

    def _numbered(self, number: str, name: str, state: str, place: dict, town: dict | None) -> list[dict]:
        """The buildings with this number on a street of this name: anywhere in their own town, or close to it."""
        if not number:
            return []
        c, want, words = buildings.c, core(name), key(name).split()
        ranged = and_(c.number >= f"{number}-", c.number < f"{number}.")  # "1300-1310"
        rows = self.b._rows(select(buildings).where(or_(c.number == number, ranged)))
        reach = TOWN_MI if town and "label" in town else AREA_MI
        here = {**place, "state": state, "spots": [town] if town else []}
        nowhere = not town and not place["city"]
        rows = [r for r in rows if state in ("", r["state"]) and (nowhere or self.stands(r, here, reach))]
        on = lambda r: halves(r["address"])[1]
        rows = [r for r in rows if not clash(words, key(on(r)).split()) and not another(name, on(r))]
        run_on = lambda street: key(street).replace(" ", "")  # "State Line Road" and "Stateline Road"
        same = [r for r in rows if core(on(r)) == want or run_on(on(r)) == run_on(name)]
        if same or nowhere or town and len(self._along(name, town)):  # a street that is really there has no typo in it
            return same
        return [r for r in rows if alike(want, core(on(r)))]

    @cached_property
    def named(self) -> dict[str, list[int]]:
        out = {}
        for i, n in enumerate(self.streets.file["names"]):
            out.setdefault(core(n), []).append(i)
        return out

    def _along(self, name: str, town: dict) -> np.ndarray:
        """The pieces of the streets of that name around a town."""
        f, reach = self.streets.file, TOWN_MI / 69
        ids = [i for i in self.named.get(core(name), []) if not another(name, f["names"][i])]
        if not ids:
            return np.zeros(0, int)
        box, wide = f["box"], reach / np.cos(np.radians(town["lat"]))
        return np.nonzero(
            np.isin(f["name"], ids)
            & (box[:, 0] < town["lon"] + wide)
            & (box[:, 2] > town["lon"] - wide)
            & (box[:, 1] < town["lat"] + reach)
            & (box[:, 3] > town["lat"] - reach)
        )[0]

    def _beside(
        self, name: str, town: dict, sqft: int, state: str = "", number: str = "", place: dict | None = None
    ) -> dict | None:
        """The one roof of about that size along a street of that name. One with another address of its own is out, and
        one in the same town comes first."""
        f, pieces = self.streets.file, self._along(name, town)
        found = {}
        for p in pieces:
            west, south, east, north = f["box"][p]
            at = Local((west + east) / 2, (south + north) / 2)
            line = shapely.LineString(at.path(f["xy"][f["start"][p] : f["start"][p + 1]]))
            long = max((east - west) * at.mx, (north - south) * 111_000) / 2
            for i in self.b.near(at.lon, at.lat, long + 800):
                if i in found or off(self.b.sqft[i], sqft) > SAME:
                    continue
                here = shapely.Point(at.xz(self.b.lon[i], self.b.lat[i]))
                if line.distance(here) <= np.sqrt(self.b.sqft[i] / 10.7639) * 0.65 + BESIDE:
                    found[int(i)] = off(self.b.sqft[i], sqft)
        rows = {r["id"]: r for r in self.b.get(found)}
        city = place["city"] if place else ""
        best = [i for i in sorted(found, key=found.get) if self._could_be(rows[i], name, number, state, city, found[i])]
        best = [i for i in best if city and plain(rows[i]["city"]) == city] or best
        if not best:
            return None
        first, second = found[best[0]], found[best[1]] if len(best) > 1 else 1
        if second - first < CLEAR and not (first < EXACT[0] and second > EXACT[1]):
            return None
        return self.b.get(best[:1])[0]

    @staticmethod
    def _could_be(r: dict, name: str, number: str, state: str, city: str, apart: float) -> bool:
        """Without an address of its own, a roof has to stand on that street, or be the right size in the right town."""
        if state not in ("", r["state"]):
            return False
        its, on = halves(r["address"])
        if not on:
            there = r["street"] and core(r["street"]) == core(name) and not another(r["street"], name)
            return bool(there or not city or plain(r["city"]) == city and apart < (0.04 if r["street"] else 0.06))
        close = not (number.isdigit() and its.isdigit()) or abs(int(number) - int(its)) <= NEXT_DOOR
        return core(on) == core(name) and not another(on, name) and close
