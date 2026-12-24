"""Finds the real building behind an address someone typed in a list.

Two thirds of the buildings have an address on the map. For the rest the street helps: a listing on Barry Drive of
338,000 square feet is the one roof of about that size beside Barry Drive. A building that can't be told from its
neighbors stays off the map, and the list says so."""

from __future__ import annotations

import re
from functools import cached_property

import numpy as np
import shapely
from sqlalchemy import and_, or_, select

from poprocks.around import Local
from poprocks.atlas import miles_between
from poprocks.buildings import SHORT, STREETS, Buildings, buildings, key
from poprocks.places import Places
from poprocks.streets import Streets

TOWN_MI = 15  # how far from the middle of town a listed building may stand
SAME = 0.10  # how far a roof on the map can be off from the size in a listing
CLEAR = 0.05  # how much closer than the next one it has to be, when two fit
EXACT = 0.006, 0.02  # or this close, with the next one at least this far off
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
SIDES = {"n", "s", "e", "w", "ne", "nw", "se", "sw"}


def core(street: str) -> str:
    """What is left of a street's name for two spellings to agree on: "West 12th St." and "W 12 Street" are both 12."""
    words = [re.sub(r"^(\d+)(?:st|nd|rd|th|[nsew])$", r"\1", w) for w in key(street).split()]
    left = [w for w in words if w not in WAYS and w not in SIDES]
    if any(
        w in ("hwy", "sr", "us", "route", "rte", "highway") for w in words
    ):  # "SD Highway 169" is also "Highway 169"
        left = [w for w in left if any(c.isdigit() for c in w)] or left
    return " ".join(left or words)


def halves(street: str) -> tuple[str, str]:
    """The house number and the street."""
    m = re.match(r"\s*(\d+)(?:-\d+)?\s+(.*)", street)
    return (m[1], m[2]) if m else ("", street)


def off(a: float, b: float) -> float:
    return abs(np.log(a / b))


class Placing:
    def __init__(self, b: Buildings, streets: Streets, places: Places):
        self.b, self.streets, self.places = b, streets, places

    def town(self, words: str) -> dict | None:
        """The town at the start of some words, like "Ontario, CA 91761, 2,000 amps"."""
        words = re.sub(r"^\W*(?:(?:suite|ste|unit|bldg|building|#)\W*[\w-]+\W+)", "", words, flags=re.I).split()[:8]
        for n in range(len(words), 0, -1):
            if found := self.places.town_in(" ".join(["0", *words[:n]])):
                return found[0]
        return None

    def state(self, words: str) -> str:
        """The state in some words, for a town too small to be on the map."""
        ids = {s["id"] for s in self.places.states}
        return next((w for w in re.findall(r"\b[A-Z]{2}\b", words) if w in ids), "")

    def find(self, street: str, town: dict | None, sqft: int | None, state: str = "") -> tuple[dict, str] | None:
        """The building and how it was told: by its "address", or by its "street" and size."""
        number, name = halves(street)
        if not name:
            return None
        near = lambda lon, lat: miles_between(town["lon"], town["lat"], lon, lat) <= TOWN_MI
        rows = [r for r in self._numbered(number, name) if not town or near(r["lon"], r["lat"])]
        if not town:  # every state has a 100 Main Street, so only its size can say which
            close = SAME if state else 0.02
            rows = [r for r in rows if sqft and off(r["sqft"], sqft) < close and state in ("", r["state"])]
            return (rows[0], "address") if len(rows) == 1 else None
        if rows:
            # One address can cover a whole campus
            return min(rows, key=lambda r: off(r["sqft"], sqft) if sqft else -r["sqft"]), "address"
        found = self._beside(name, town, sqft) if sqft else None
        return (found, "street") if found else None

    def _numbered(self, number: str, name: str) -> list[dict]:
        if not number:
            return []
        c, want, words = buildings.c, core(name), key(name).split()
        ranged = and_(c.number >= f"{number}-", c.number < f"{number}.")  # "1300-1310"
        rows = self.b._rows(select(buildings).where(or_(c.number == number, ranged)))
        same = [r for r in rows if core(halves(r["address"])[1]) == want]
        # 100 East Main isn't 100 West Main, unless one of them doesn't say
        side = lambda s: {w for w in s if w in SIDES}
        clash = lambda r: (a := side(words)) and (b := side(key(r["address"]).split())) and not a & b
        return [r for r in same if not clash(r)]

    @cached_property
    def named(self) -> dict[str, list[int]]:
        out = {}
        for i, n in enumerate(self.streets.file["names"]):
            out.setdefault(core(n), []).append(i)
        return out

    def _beside(self, name: str, town: dict, sqft: int) -> dict | None:
        """The one roof of about that size along a street of that name."""
        f, reach = self.streets.file, TOWN_MI / 69
        ids = self.named.get(core(name), [])
        if not ids:
            return None
        box = f["box"]
        wide = reach / np.cos(np.radians(town["lat"]))
        pieces = np.nonzero(
            np.isin(f["name"], ids)
            & (box[:, 0] < town["lon"] + wide)
            & (box[:, 2] > town["lon"] - wide)
            & (box[:, 1] < town["lat"] + reach)
            & (box[:, 3] > town["lat"] - reach)
        )[0]
        found = {}
        for p in pieces:
            west, south, east, north = box[p]
            at = Local((west + east) / 2, (south + north) / 2)
            line = shapely.LineString(at.path(f["xy"][f["start"][p] : f["start"][p + 1]]))
            long = max((east - west) * at.mx, (north - south) * 111_000) / 2
            for i in self.b.near(at.lon, at.lat, long + 800):
                if i in found or off(self.b.sqft[i], sqft) > SAME:
                    continue
                here = shapely.Point(at.xz(self.b.lon[i], self.b.lat[i]))
                if line.distance(here) <= np.sqrt(self.b.sqft[i] / 10.7639) * 0.65 + BESIDE:
                    found[int(i)] = off(self.b.sqft[i], sqft)
        best = sorted(found, key=found.get)
        if not best:
            return None
        first, second = found[best[0]], found[best[1]] if len(best) > 1 else 1
        if second - first < CLEAR and not (first < EXACT[0] and second > EXACT[1]):
            return None
        return self.b.get(best[:1])[0]
