"""Ties the parts together: one object the API asks for ranked sites and for a full look at one site."""

from __future__ import annotations

import logging
import math
import re
import threading
from collections import Counter
from functools import cached_property, lru_cache, wraps

import numpy as np
import shapely

from poprocks import (
    needs,
    db,
    energy,
    flyers,
    ground,
    layout,
    letters,
    listing,
    power,
    report,
    roster,
    rules,
    scout,
    service,
    shortlist,
    tour,
)
from poprocks.albers import project
from poprocks.around import M_PER_MI, Local, around
from poprocks.atlas import Atlas, miles_between
from poprocks.buildings import Buildings, as_place, is_factory, key, name_of, title
from poprocks.climate import Climate
from poprocks.land import Land
from poprocks.model import SiteModel
from poprocks.places import Places, abroad, closest, plain
from poprocks.names import STATES
from poprocks.owners import Owners
from poprocks.placing import SAME, Placing, core, halves, off
from poprocks.records import Records, rough, spot
from poprocks.service import Asked
from poprocks.streets import Streets
from poprocks.plants import (
    DEFAULT,
    DEFAULT_INDOORS,
    KINDS,
    MARGIN,
    MAX_SQFT,
    MIN_SQFT,
    STORAGE_WATTS,
    ask_mw,
    run_watts,
)

log = logging.getLogger("poprocks")
MAX_MW = 2000
NEAR_MI = 60  # how far "near Dallas" reaches
NEIGHBORS_M = 1100  # how far out the blueprint draws the big buildings next door
USUAL_HEIGHT = 9.8  # meters, 32 feet clear: what Pop Rocks draws when the map has no height
CELL_KM = 24  # the map's squares of industrial floor
AWAY_MI, LOOK_AT = 15, 60  # how far to look for an easier building, and at how many
FIND_MI = 15  # how far "in Ontario, CA" reaches when looking for buildings
ROOMY = 1.02  # a building this much bigger than the need has a part left over. web/src/app.tsx has the same number
LISTING = 40_000  # characters of a pasted listing. web/src/api.ts has the same number
SHOWN = 30  # of an owner's buildings with their numbers. The spreadsheet has more
IN_ONE = 10  # and of those in one letter. web/src/panel/owner.tsx has the same number
FEW = 5  # with fewer buildings than this for a need, it helps to know how it would split
REGION_MI = 150  # buildings closer together than this are one market
NEAR_TOWN_M = 16_000  # how far from the middle of town a listed building may stand
STILL_CLOSEST = "This was only the closest match before, so check that it is the right one."
SPOT_M = 900  # room to slide the building around at a spot nobody measured


UNSURE = ("Name not mapped", "Town not mapped", "Address not mapped")  # a place that only stands in for what was typed
buildings = lambda n: "1 building" if n == 1 else f"{n:,} buildings"


class NotCovered(ValueError):
    """The spot is outside the lower 48 states."""


def part_of(row: dict, need: int | None) -> int | None:
    """The square feet a client takes of a building with more room than they need, or None when it is all of it."""
    return need if need and row["sqft"] > ROOMY * need else None


def taking(fit: dict, roof: int, need: int | None) -> bool:
    """Makes a row's terms about the square feet a client needs, when its space or its roof has more, with an even share
    of the amps. True when it has too few."""
    room = fit["space"] or roof
    if need and room > ROOMY * need:
        if fit["space"] and fit["amps"]:
            fit["share_of"] = fit["share_of"] or fit["amps"]
            fit["amps"] = max(50.0, round(fit["amps"] * need / room, -1))
        elif fit["amps"]:
            fit.update(amps=None, main=fit["amps"])
        fit["space"] = need
    return bool(need) and room < shortlist.TIGHT * need


def plant(kind: str | None, sqft: int | None, mw: float | None) -> dict:
    """What was asked for, tidied up: kind, square feet, MW, and whether the MW is the person's own number."""
    kind = kind or DEFAULT["kind"]
    if kind not in KINDS:
        raise ValueError(f"Pop Rocks doesn't know a plant called {kind}. It knows {', '.join(KINDS)}.")
    sqft = min(max(int(sqft or DEFAULT["sqft"]), MIN_SQFT), MAX_SQFT)
    return {
        "kind": kind,
        "sqft": sqft,
        "mw": min(max(float(mw), 0.1), MAX_MW) if mw else ask_mw(kind, sqft),
        "own_mw": bool(mw),
    }


def to_ask(kind: str, sqft: float, air: np.ndarray, wants: Asked | None = None) -> float:
    """The MW to ask the utility for: for the floor, or for the service a client `wants`, which has to carry the hottest
    hour."""
    return wants.mw / energy.peak(kind, 1, air) if wants else ask_mw(kind, sqft)


def as_hit(owner: dict) -> dict:
    """An owner among the results of a search."""
    sub = ", ".join(p for p in (owner["known"] or owner["town"], buildings(owner["n"])) if p)
    return {"kind": "owner", "label": owner["name"], "sub": sub, "owner": owner["id"], "lon": 0, "lat": 0}


def kept(most: int):
    """An `lru_cache` for answers that rest on the amps of the buildings. Each one belongs to what was noted when it was
    asked for, so one that was still being worked out while somebody noted more isn't given again after that."""

    def wrap(ask):
        answers = lru_cache(most)(lambda self, news, *a, **k: ask(self, *a, **k))
        return wraps(ask)(lambda self, *a, **k: answers(self, self.news, *a, **k))

    return wrap


class Engine:
    def __init__(self):
        self.sites = db.load_sites()
        self.by_id = {s["id"]: s for s in self.sites}
        self.places, self.climate, self.land, self.buildings = Places(), Climate(), Land(), Buildings()
        self.streets, self.records, self.owners = Streets(), Records(), Owners()
        self.news = 0  # goes up with every note about a building's amps, so no answer from before is given again
        self._numbers, self._noting = None, threading.RLock()
        self.placing = Placing(self.buildings, self.streets, self.places)
        self._lock = threading.Lock()

    @cached_property
    def _atlas(self) -> Atlas:
        return Atlas()

    @property
    def atlas(self) -> Atlas:
        with self._lock:  # two requests at once shouldn't read the map twice
            return self._atlas

    @cached_property
    def model(self) -> SiteModel:
        return SiteModel()

    def warm(self) -> None:
        """Reads the big files ahead of the first click."""
        atlas = self.atlas
        (
            atlas.gas,
            atlas.workers(-97, 33),
            atlas.towns,
            atlas.capacity,
            self.model,
            self.climate.grid,
            self.climate.zones,
            self.land.file,
            self._words,
            self.streets.file,
            self.placing.named,
        )

    # ---------- the whole list ----------

    def scout(self, kind, sqft, mw, states=None, near=None) -> dict:
        want = plant(kind, sqft, mw)
        found = scout.rank(self.sites, want["mw"], want["sqft"], states, near, NEAR_MI)
        return {
            **want,
            **{k: found[k] for k in ("checked", "room", "powered")},
            "picks": [self._card(s) for s in found["picks"]],
        }

    @staticmethod
    def _card(s: dict) -> dict:
        keep = (
            "id",
            "name",
            "state",
            "county",
            "lon",
            "lat",
            "acres",
            "cents",
            "score",
            "parts",
            "supply_mi",
            "supply_kv",
            "supply_tap",
            "people",
            "flood",
            "zoning",
            "highway_mi",
            "rail_mi",
        )
        level = s["answer"]["level"]
        return {
            **{k: s[k] for k in keep},
            "level": level,
            "label": power.LEVELS[level],
            "why": s["answer"]["why"],
            "basis": s["answer"]["basis"],
        }

    def spots(self) -> dict:
        """Every site, in the order `check` answers in. `at` runs longitude, latitude, longitude, latitude..."""
        return {"ids": [s["id"] for s in self.sites], "at": [v for s in self.sites for v in (s["lon"], s["lat"])]}

    @lru_cache(maxsize=256)
    def check(
        self,
        kind: str | None,
        sqft: int | None,
        mw: float | None,
        states: tuple[str, ...] | None = None,
        near: tuple[float, float] | None = None,
    ) -> dict:
        """One digit a site, for the map: 0 not looked at, 1 too small, 2 unlikely, 3 possibly, 4 likely yes."""
        want = plant(kind, sqft, mw)
        out = []
        for s in self.sites:
            if (states and s["state"] not in states) or (near and miles_between(*near, s["lon"], s["lat"]) > NEAR_MI):
                out.append(0)
            else:
                out.append(
                    2 + power.RANK[power.answer(s["grid"], want["mw"])["level"]] if scout.fits(s, want["sqft"]) else 1
                )
        return {
            **want,
            "levels": "".join(map(str, out)),
            "checked": len(out) - out.count(0),
            "room": sum(v > 1 for v in out),
            "powered": out.count(4),
            "maybe": out.count(3),
        }

    # ---------- one site ----------

    def measure(self, lon: float, lat: float) -> dict:
        """A site row for a spot that isn't on the national list."""
        county = self.atlas.county(lon, lat)
        if county is None:
            raise NotCovered("Pop Rocks covers the lower 48 states. This spot is outside them.")
        f = self.atlas.features(lon, lat)
        return {
            "id": None,
            "lon": lon,
            "lat": lat,
            "state": county[-2:],
            "acres": None,
            "cents": f["price"],
            "highway_mi": f["hwy_mi"],
            "rail_mi": f["rail_mi"],
            "people": self.atlas.workers(lon, lat),
            "record": int(self.model.percentile([f])[0]),
            "land": self.land.at(lon, lat),
            "grid": self.atlas.grid_facts(lon, lat),
        }

    def closest(self, lon: float, lat: float, mw: float, sqft: int) -> dict | None:
        """Where to look instead when the grid here can't: the nearest listed site with room that is a likely yes,
        or else a possibly. `within` says the ordinary search around here would find something."""
        found = [
            (float(miles_between(lon, lat, s["lon"], s["lat"])), power.RANK[power.answer(s["grid"], mw)["level"]], s)
            for s in self.sites
            if scout.fits(s, sqft)
        ]
        found = [f for f in found if f[1]]
        if not found:
            return None
        mi, _, s = min(found, key=lambda f: (-f[1], f[0]))
        way = scout.compass(lon, lat, s["lon"], s["lat"])
        return {"id": s["id"], "name": s["name"], "mi": mi, "way": way, "within": min(f[0] for f in found) <= NEAR_MI}

    def draw(self, site: dict, want: dict) -> dict:
        """The floor plan, where it sits on the land, and what is really around it. The middle of the building is the
        middle of the drawing, so everything else moves over by as much as the building did."""
        lon, lat = site["lon"], site["lat"]
        here, plan, near = Local(lon, lat), layout.plan(want["kind"], want["sqft"]), around(self.atlas, lon, lat)
        supply = power.source(self.atlas.grid_facts(lon, lat), want["mw"])
        side = math.sqrt(site["acres"] * 4046.86) if site["acres"] else SPOT_M
        spot = layout.place(plan, near, side, here.xz(supply["lon"], supply["lat"]) if supply else None)
        spot["lon"], spot["lat"] = here.back(spot["x"], spot["z"])
        if spot["x"] or spot["z"]:
            near = around(self.atlas, spot["lon"], spot["lat"])
        picture = ground.for_web(db.load_ground(site["id"])) if site["id"] else None
        return {"layout": plan, "spot": spot, "around": {**near, "ground": picture}}

    @lru_cache(maxsize=64)
    def _site(self, site_id: int | None, lon: float, lat: float, kind: str, sqft: int, mw: float, own_mw: bool) -> dict:
        want = {"kind": kind, "sqft": sqft, "mw": mw, "own_mw": own_mw}
        site = self.by_id[site_id] if site_id else self.measure(lon, lat)
        lon, lat = site["lon"], site["lat"]
        facts = self.atlas.facts(lon, lat)
        out = report.build(
            facts,
            site,
            want,
            *self.climate.at(lon, lat, facts["county_key"]),
            rules.zoning(lon, lat, facts["state"]),
            rules.flood(lon, lat),
            self.land.at(lon, lat),
            self.draw(site, want),
        )
        stuck = out["answer"]["level"] == "no"
        return {**out, "closest": self.closest(lon, lat, mw, sqft) if stuck else None}

    def site(self, kind=None, sqft=None, mw=None, site_id=None, lon=None, lat=None) -> dict:
        """One site off the list, or any spot. A site that has left the list since it was saved is measured as a spot."""
        if site_id not in self.by_id:
            if lon is None:
                raise KeyError(site_id)
            site_id = None
        if site_id:
            lon = lat = 0.0
        return self._site(site_id, round(float(lon), 5), round(float(lat), 5), **plant(kind, sqft, mw))

    # ---------- one building ----------

    def read(self, text: str, single: bool = False) -> dict:
        """A pasted listing: the power it names, and the buildings it could mean. A brochure also carries the broker's
        own address, so the one whose size matches comes first. Text that is mostly addresses is a list of buildings, and
        some of it has no building at all, only what a client is looking for."""
        nothing = {**dict.fromkeys(("amps", "main", "volts", "space")), "quote": "", "also": [], "buildings": []}
        if need := needs.read(text, self.places):
            if need["abroad"]:
                raise NotCovered("Pop Rocks covers the lower 48 states, so it has nothing there.")
            wants = need["wants"] and str(need["wants"])
            return {**nothing, "by": "need", "need": {**need, "wants": wants}}
        if not roster.is_one(text, self._known, single):
            return {**nothing, "by": "list"}
        text = roster.tidy(text)
        told = listing.read(text)
        # A flyer has more of what only looks like one: "3 drive in doors" and "25 minute drive"
        named = {
            s: after for s, after in zip(told["streets"], told["after"]) if roster.is_street(s, " ".join(["", *after]))
        }
        # The rules of a list know a few more streets, like "550 Broadway"
        for line in text.splitlines():
            if (street := roster.lead(line)) and street not in named:
                named[street] = f"{line.partition(street)[2]} {text.partition(line)[2][:60]}".split()[:7]
        streets = sorted(named, key=" ".join(text.split()).find)[:8]
        size, part_of = told["sqft"], told["space"]
        places = [self.placing.where(" ".join(named[street])) for street in streets]
        if not places or not (places[0] and places[0]["spots"]):  # "Memphis, Tennessee 38118" can be on top of a flyer
            places[:1] = [self._town_in(text) or (places or [None])[0]]
        sure, maybe = self._meant_by(streets, places, size, text)
        if part_of and not sure and (again := self._meant_by(streets, places, part_of, text))[0]:
            # A long brochure names a park or a portfolio too, and that isn't the size of this building
            (sure, maybe), size, part_of = again, part_of, None
        apart = lambda r: abs(math.log(r["sqft"] / size)) if size else 0
        found = sorted((sure or maybe).values(), key=apart)
        near = [] if sure else [r for r in self._by_size(size, places) if r["id"] not in maybe]
        # Smaller than the roof is a suite, and its amps are the suite's own, the way a list reads them too. When the
        # listing says how big the whole building is as well, they are the building's, unless it calls them the suite's
        space = part_of or size
        part = len(sure) == 1 and space and 5000 <= space < roster.WHOLE * found[0]["sqft"]
        own = part and (told["own"] or told["each"])
        whole = part and part_of and not own
        # "Suite 200" behind the address of the building, and not behind the broker's own further down
        house = found[0]["address"].partition(" ")[0] if sure else ""
        line = next((s for s in streets if s.partition(" ")[0] == house), streets[0] if streets else "")
        suite = roster.suite(" ".join(["", *named.get(line, [])]))
        its = not part and (suite or not size and (told["own"] or told["each"]))
        big = len(sure) == 1 and size and size > found[0]["sqft"] / roster.WHOLE
        return {
            **{k: told[k] for k in ("volts", "quote", "also")},
            "amps": own or (None if whole else told["amps"]),
            "main": told["amps"] if whole or own and (told["amps"] or 0) > own else None,
            "space": space if part else None,
            "suite": suite or None,
            "loose": bool(its or big),  # a suite's own amps, or a whole park's, say nothing certain of the building
            "by": "address" if sure else "maybe" if maybe else "size",
            # In "my client needs 3,000 amps" those are nobody's yet, and not the next building's either
            "theirs": bool(streets) or not needs.WANTED.search(text),
            # The address it is about: the one on the map, or else the first it names
            "called": as_place(found[0])["label"] if sure else in_town(streets[0], places[0]) if streets else "",
            "sqft": size,
            "open": part_of,  # what a listing offers of a building, also of one that isn't on the map
            "buildings": [as_place(r) for r in [*found, *near][:5]],
        }

    def flyer(self, file: bytes, name: str = "") -> dict:
        """What a PDF says, read like a pasted listing, and the `lines` it would be in a list of buildings. An address
        that is only in a picture is often in the `name` of the file too."""
        text = flyers.words(file)
        got = self.read(text[:LISTING], flyers.is_single(text))
        if not got.get("called") and got["by"] not in ("need", "list") and roster.lead(called := flyers.spelled(name)):
            text = f"{called}\n{text}"
            got = self.read(text[:LISTING], True)
        if got["by"] == "need":
            return {**got, "lines": []}
        if got["by"] != "list":
            own = bool(got["amps"] and got["space"])
            line = flyers.line(
                {**got, "space": got["space"] or got["open"], "amps": got["amps"] or got["main"], "own": own}
            )
            return {**got, "lines": [line] if got["called"] else []}
        states = Counter(m[1] for m in roster.STATED.finditer(text) if m[1] in STATES)
        state = max(states, key=states.get, default="")
        rows = {}  # a building can be on the cover, on a page of its own and in a table at the end
        for r in roster.read(text, self._known)["rows"]:
            place = self._place_of(r, state)
            r["called"] = in_town(r["street"] or r["name"], place)
            before = rows.setdefault((key(r["street"]) or r["called"], r["suite"]), r)
            if len(r["called"]) < len(before["called"]):
                r["called"] = before["called"]
            if not (before["sqft"] and r["sqft"]) or 0.5 < before["sqft"] / r["sqft"] < 2:  # or it is about a suite
                before |= {k: r[k] for k in ("called", "sqft", "space", "amps", "volts", "own") if not before[k]}
        return {**got, "lines": list(map(flyers.line, rows.values()))}

    def _place_of(self, r: dict, state: str) -> dict | None:
        """The town of a building in a list: what its own lines say comes before the heading over them. Most of a
        document is about one `state`, for a town without one."""
        said = r["cells"][0]
        places = [p for p in map(self.placing.where, r["towns"]) if p and (p["state"] or p["spots"])]
        if m := IN_A_TOWN.search(said):
            places.append(self.placing.where(m[1]))
        if m := A_CITY.search(said):
            places.append(self.placing.where(f"{m[1]}, {state}"))
        own = lambda p: p["city"].lower() in said.lower()
        return max(filter(None, places), key=lambda p: (bool(p["state"]), own(p)), default=None)

    def _town_in(self, text: str) -> dict | None:
        """The first town that stands on a line of its own, or else in a sentence: "for lease in Birchwood, GA"."""
        lines = [line for line in text.splitlines() if roster.TOWN.match(line)] + IN_A_TOWN.findall(text)
        return next((place for line in lines if (place := self.placing.where(line)) and place["spots"]), None)

    def _meant_by(self, streets: list, places: list, size: int | None, text: str) -> tuple[dict, dict]:
        """The buildings at a listing's addresses, the ones that are surely meant and the ones that may be."""
        sure, maybe = {}, {}
        for first, street, place in zip([True, *[False] * 9], streets, places):
            for r, how in self._listed(street, place, size, text):
                # A listing can be for a part of a roof, but not for twice of one. The broker's office comes later on
                fits = not size or size <= 2 * r["sqft"] and (first or r["sqft"] <= 2 * size)
                if fits and how == "address":
                    sure[r["id"]] = r
                elif how and (fits or first):
                    maybe[r["id"]] = r
        return sure, maybe

    def _listed(self, street: str, place: dict | None, size: int | None, text: str) -> list[tuple[dict, str]]:
        """The buildings at an address in a listing, and how sure that is. Without a town after the street, the text has
        to name theirs somewhere, or the size has to be the same, since every state has a 100 Main Street."""
        at, sure = self.placing.at, self.placing.sure
        if place and place["spots"]:
            return [(r, sure(r, place, size)) for town in place["spots"] for r in at(street, place, town)]
        same = lambda r: size and abs(math.log(r["sqft"] / size)) < 0.02
        return [(r, "address") for r in at(street, place and {**place, "city": ""}) if same(r) or self._named(r, text)]

    def _named(self, r: dict, text: str) -> bool:
        """Whether a text names the town of a building, and doesn't put it in another state."""
        town = re.search(rf"\b{re.escape(r['city'])}\b", text, re.I)
        place = town and self.placing.where(text[town.start() :][:200])
        return bool(town and (not place or place["state"] in ("", r["state"])))

    def _by_size(self, size: int | None, places: list[dict | None]) -> list[dict]:
        """A third of the buildings have no address on the map. Their size and the town still give them away."""
        b = self.buildings
        for town in (p["spots"][0] for p in places if size and p and p["spots"]):
            ids = b.near(town["lon"], town["lat"], NEAR_TOWN_M)
            off = np.abs(np.log(b.sqft[ids] / size))
            ids = ids[np.argsort(off)][: min(4, int((off < 0.06).sum()))]
            if len(ids):
                return b.get(ids)
        return []

    def search(self, query: str) -> list[dict]:
        """What was typed, as places, buildings and owners. An owner with several buildings beats a building that only
        goes by the same name. A town or a street address beats both, unless nobody is sure of it."""
        owned = self.owners.search(query)
        try:
            found = self._search(query)
        except NotCovered:
            if not owned:
                raise
            found = []
        sure = [f for f in found if f["kind"] == "building" or f.get("sub") not in UNSURE]
        numbered = re.match(r"\s*\d+(?![a-z\d])", query, re.I)  # 3M is a company
        if sure and (numbered or sure[0]["kind"] != "building"):  # Exeter is a town first, and then a landlord
            return [*found[:5], *(as_hit(o) for o in owned if o["exact"] or o["called"] and o["n"] > 9)][:7]
        if not owned:
            return found
        many = [as_hit(o) for o in owned if o["n"] > 1 and (o["exact"] or not numbered)]
        return [*many, *(sure or found), *(as_hit(o) for o in owned if o["n"] == 1 and not numbered)][:7]

    def _search(self, query: str) -> list[dict]:
        """A street address finds buildings. Anything else finds places, with buildings of that name after them."""
        if abroad(query):  # but Jomac Canada is a building in Vermont
            if own := self.buildings.called(query):
                return own
            raise NotCovered("Pop Rocks covers the lower 48 states, so it has nothing there.")
        buildings, places = self.placing.search(query), self.places.search(query)
        numbered = query.strip()[:1].isdigit()
        if buildings and buildings[0].get("maybe"):  # it could also be one without a number, or none of them
            on_street = [b for b in self.placing.on_street(query) if b["label"] not in {n["label"] for n in buildings}]
            return [*buildings, *on_street[:3], *self.places.town_in(query)]
        if buildings or places:
            # Amazon is a company before it is the start of Amazonia, Missouri. Ontario is a town, and San the start of some
            company = numbered or not self.places.starts(query) and self.buildings.called(query, starts=True)
            return (buildings + places if company and buildings else places + buildings)[:7]
        if on_street := self.placing.on_street(query):
            return [*on_street, *self.places.town_in(query)]  # its town too, for when it is none of them
        if not numbered and (found := self._in_town(query)):
            return found
        meant = self._meant(query)
        if meant and (found := self.placing.search(meant)):
            return found
        if meant and (found := self.placing.on_street(meant)):
            return [*found, *self.places.town_in(meant)]
        return (
            ([] if numbered else self.places.spelled(query))
            or self.places.town_in(query)
            or (self.places.town_in(meant) if meant else [])
            or self._state_in(query)
        )

    def _in_town(self, query: str) -> list[dict]:
        """ "Costco Tracy CA", a company and its town with no comma in between. The longest ending that is a town with a
        building of that name in it, or the longest that is a town."""
        name, state = self.places.split_state(plain(query))
        words, towns = name.split(), []
        for i in range(1, len(words)):
            town = " ".join(words[i:])
            if self.places.named(town, state or ""):
                asked = f"{' '.join(words[:i])}, {town}{f', {state}' if state else ''}"
                if found := self.placing.search(asked):
                    return found
                known = state and self.places.starts(town)  # the Inland Empire isn't in the little town of Empire
                towns += [{**t, "sub": "Name not mapped"} for t in self.places.town_in(asked)] if known else []
        return towns[:1]

    def _state_in(self, query: str) -> list[dict]:
        """A town that nobody knows still names its state."""
        name, state = self.places.split_state(plain(re.sub(r"[\s,]+\d{5}(?:-\d{4})?\s*$", "", query)))
        ends = state and name and (" " in name or "," in query)  # "Acme Co" is a company, not a town in Colorado
        found = [p for p in self.places.search(state) if p["kind"] == "state"] if ends else []
        sub = "Address not mapped" if query.strip()[:1].isdigit() else "Town not mapped"
        return [{**p, "sub": sub} for p in found]

    def _meant(self, query: str) -> str:
        """The same words with the misspelled ones put right, or nothing if they were all fine."""
        known, typed = self._words, key(query).split()
        right = [(closest(w, known) or [w])[0] if w.isalpha() and len(w) > 3 and w not in known else w for w in typed]
        return " ".join(right) if right != typed else ""

    @cached_property
    def _words(self) -> set[str]:
        return self.buildings.words | {w for t in self.places.towns for w in t[0].split()}

    @kept(16)
    def _shares(self, kind: str) -> np.ndarray:
        """What share of every building's floor could run one kind of automation on its usual service."""
        if kind not in KINDS:
            raise ValueError(f"Pop Rocks doesn't know a plant called {kind}.")
        c = self._cells
        return energy.shares(kind, self.buildings.sqft, c["cell"], c["air"], c["cap"])

    def _running(
        self, kind: str, ids: np.ndarray, need: int | None = None, wants: Asked | None = None
    ) -> tuple[np.ndarray, np.ndarray]:
        """The share of its floor that each of these likely runs, and how much of its service that takes. A client who
        needs only a part of a bigger building gets an even share of its service. `wants` is the service they asked
        for, whatever the size of the building."""
        c, whole = self._cells, self.buildings.sqft[ids]
        size = np.where(whole > ROOMY * need, need, whole) if need else whole
        lent = c["cell"][ids], c["air"], c["cap"][ids] * size / whole, wants and wants.mw
        return energy.shares(kind, size, *lent), energy.strain(kind, size, *lent)

    @kept(64)
    def find(
        self,
        kind: str,
        need: int,
        states: tuple[str, ...] | None = None,
        near: tuple[float, float] | None = None,
        by: tuple[str, float] | None = None,
        wants: Asked | None = None,
        filed: bool = False,
    ) -> dict:
        """Buildings for a client who wants to automate `need` square feet somewhere, by a month if they gave one, and on
        the service they `wants` if they named it. `filed` leaves out the ones whose power is only a guess."""
        if kind not in KINDS:
            raise ValueError(f"Pop Rocks doesn't know a plant called {kind}.")
        b, c = self.buildings, self._cells
        ids = shortlist.inside(b, states, near, FIND_MI)
        ids = ids[c["filed"][ids]] if filed else ids
        share, strain = self._running(kind, ids, need, wants)
        hot = energy.hardest(kind, c["air"])[c["cell"][ids if len(ids) else slice(None)]]
        carries = wants.mw if wants else run_watts(kind, need) * need / 1e6 * hot
        mw = np.broadcast_to(carries, hot.shape) if wants else carries / hot * MARGIN
        found = shortlist.pick(
            b,
            ids,
            share,
            strain,
            c["filed"][ids],
            c["firm"][ids],
            need,
            mw[: len(ids)],
            np.broadcast_to(carries, hot.shape)[: len(ids)],
            self.atlas.grid_facts,
            wide=not near and not filed,  # there are so few of those that every one counts
            wants=wants and wants.mw,
        )
        picks, days = found["picks"], {}
        if by:
            for p, r in zip(picks, b.get(p["id"] for p in picks)):
                if got := self._tried(r, kind, space=part_of(r, need), by=by, wants=wants):
                    days[p["id"]] = got["day"]
            picks = shortlist.dated([p for p in picks if p["id"] in days], days, need)
        picks = picks[: shortlist.PICKS]
        rows = b.get(p["id"] for p in picks)
        owned = self.owners.among(r["id"] for r in rows)
        return {
            "kind": kind,
            "by": by and by[0],
            "need": need,
            "wants": wants and str(wants),
            "takes": wants.amps if wants else float(service.amps_for(np.median(carries))),
            "mw": float(np.median(mw)),
            "checked": len(ids),
            **{k: found[k] for k in ("fit", "known", "does", "filed", "just", "lease", "poor")},
            "split": None
            if filed or found["does"] >= FEW or not len(ids)
            else self._split(kind, need, int(ids[0]), wants),
            "picks": [
                {
                    **p,
                    **{k: r[k] for k in ("lon", "lat", "sqft", "use", "height")},
                    "name": title(r),
                    "known_as": name_of(r) if r["address"] else "",
                    "space": part_of(r, need),
                    "place": ", ".join(v for v in (r["city"], r["state"]) if v),
                    "label": power.LEVELS[p["level"]],
                    "factory": is_factory(r),
                    **self._lent(r, need),
                    "day": days.get(p["id"]),
                    "owner": owned.get(p["id"]),
                }
                for p, r in zip(picks, rows)
            ],
        }

    def _lent(self, row: dict, need: int) -> dict:
        """The amps a client who needs so much of a building likely gets of it, those of all of it, and who says so."""
        whole, record = self._service(row)
        return {
            "amps": service.said(whole * share)
            if (share := (part_of(row, need) or row["sqft"]) / row["sqft"]) < 1
            else round(whole),
            "main": round(whole),
            "by": record["by"] if record else "size",
            "paper": report.paper(record, service.VOLTS),
        }

    def _split(self, kind: str, need: int, by: int, wants: Asked | None = None) -> dict | None:
        """When no single building is likely to run it all: how many smaller ones would, each on its own service."""
        c = self._cells
        for n in range(2, 9):
            each = need / n
            if each < 50_000:
                return None
            size, cap = np.array([each]), service.mw_of(1) * service.usual_all(np.array([each]))
            if wants:  # they asked for a service, and a guess that only just matches it isn't one
                cap = cap * shortlist.SNUG
            part = wants and wants.part(n)
            if energy.shares(kind, size, c["cell"][[by]], c["air"], cap, part and part.mw)[0] >= service.ALL:
                return {"count": n, "sqft": round(each / 1000) * 1000, "wants": part and str(part)}
        return None

    @property
    def _cells(self) -> dict:
        """The numbers every search runs on. They come up with the first one, or right after the start."""
        with self._noting:
            if self._numbers is None:
                self._numbers = self._squares()
            return self._numbers

    def _squares(self) -> dict:
        """The country in squares, for the map: which one each building stands in, and what the weather there is."""
        b, g = self.buildings, self.climate.grid
        x, y = project(b.lon, b.lat)
        square, where, count = np.unique(
            np.column_stack([np.floor(x / CELL_KM), np.floor(y / CELL_KM)]).astype(int),
            axis=0,
            return_inverse=True,
            return_counts=True,
        )
        row = np.clip(np.round(b.lat - g["lat0"]), 0, g["rows"] - 1).astype(int)
        col = np.clip(np.round(b.lon - g["lon0"]), 0, g["cols"] - 1).astype(int)
        climate, cell = np.unique(row * g["cols"] + col, return_inverse=True)
        filed, firm = np.zeros((2, len(b.sqft)), bool)
        cells = {
            "at": (square + 0.5) * CELL_KM,
            "where": where.ravel(),
            "count": count,
            "cell": cell.ravel(),
            "air": g["air"].reshape(-1, 288)[climate],
            "cap": service.mw_of(1) * service.usual_all(b.sqft, b.factory).astype(float),
            "filed": filed,
            "firm": firm,
        }
        self._look_up(self.records.spots(), cells)  # the few with a record
        return cells

    def _look_up(self, spots: set[tuple[float, float]], cells: dict) -> None:
        """Puts what is known about the power of some buildings into the numbers every search runs on."""
        b = self.buildings
        for i in map(b.middles.get, spots & b.middles.keys()):
            here = {"lon": b.lon[i], "lat": b.lat[i], "sqft": b.sqft[i]}
            guess = float(service.usual_all(b.sqft[[i]], b.factory[[i]])[0])
            amps, record = self.records.service(here, guess)
            cells["cap"][i] = service.mw_of(1) * amps
            cells["filed"][i], cells["firm"][i] = bool(record), bool(record) and record["by"] in report.FIRM

    def learn(self, noted: dict[str, dict]) -> None:
        """Goes by these amps from now on, which somebody noted by hand, and forgets the ones that aren't in it."""
        with self._noting:
            was, self.records.noted = self.records.noted, noted
            changed = {tuple(map(float, at.split(","))) for at in {*was, *noted} if was.get(at) != noted.get(at)}
            if changed and self._numbers:
                self._look_up(changed, self._numbers)
            self.news += bool(changed)  # which leaves every answer from before behind

    def known_here(self, noted: dict[str, dict]) -> list[dict]:
        """The buildings somebody noted amps for, the newest first. One that a newer map has lost isn't there."""
        ids = {at: self.buildings.middles.get(tuple(map(float, at.split(",")))) for at in noted}
        rows = {r["id"]: r for r in self.buildings.get([i for i in ids.values() if i is not None])}
        return [{**rows[i], **noted[at], "name": title(rows[i])} for at, i in ids.items() if i is not None]

    @kept(16)
    def skyline(self, kind: str) -> dict:
        """How much of the country's industrial floor could run one kind of automation on the power buildings that size
        usually have. By the square for the far view, and by the building, as a percent, for the near one."""
        share, c, sqft = self._shares(kind), self._cells, self.buildings.sqft
        total, lit = (np.bincount(c["where"], v) / 1e6 for v in (sqft, sqft * share))
        return {
            "kind": kind,
            "cell_km": CELL_KM,
            "at": np.round(c["at"], 1).ravel().tolist(),
            "floor": np.round(total, 2).tolist(),  # million square feet
            "lit": np.round(lit, 2).tolist(),
            "count": c["count"].tolist(),
            "share": float(lit.sum() / total.sum()),
            "all": int((share >= service.ALL).sum()),
        }

    def dots(self) -> bytes:
        """Every building for the near view of the map: kilometers east and north, then its size, four bytes each."""
        b = self.buildings
        return np.column_stack([*project(b.lon, b.lat), b.sqft / 1000]).astype("<f4").tobytes()

    def lit(self, kind: str) -> bytes:
        """What share of each building's floor could run, 0 to 255, in the order `dots` answers in."""
        return np.round(255 * self._shares(kind)).astype("u1").tobytes()

    def _service(self, row: dict, volts: float = service.VOLTS) -> tuple[float, dict | None]:
        """The amps to start from for a whole building, and the record they come from when it isn't just its size."""
        amps, record = self.records.service(row, float(service.usual_all(np.array([row["sqft"]]), is_factory(row))[0]))
        # A number somebody wrote down stays exact, or a client who asks for just that would be a few amps short
        return service.at_volts(amps, volts) if rough(record) else amps * service.VOLTS / volts, record

    def _read(
        self, row, kind, mw=None, amps=None, volts=service.VOLTS, space=None, main=None, wants=None, grown=False
    ) -> dict:
        """The power side of a building, without its drawing: what it has, what the floor takes and how far that goes.
        `wants` is the service the client asked for. `grown` works out the bigger service too,
        which only a building's own page shows."""
        lon, lat, sqft = row["lon"], row["lat"], space or row["sqft"]
        facts = self._facts(lon, lat, row["city"])
        if facts["county_key"] is None:
            raise NotCovered("Pop Rocks covers the lower 48 states. This building is outside them.")
        sun, air, *_ = self.climate.at(lon, lat, facts["county_key"])
        ask = lambda k: to_ask(k, sqft, air, wants if k == kind else None)
        load, named = mw or ask(kind), bool(wants)
        # What a client named is what to ask for. Anybody else gets some room on top of what the floor takes
        want = {"kind": kind, "sqft": sqft, "mw": wants.mw if named else load, "own_mw": bool(mw)}
        want["wants"] = wants and str(wants)
        whole, record = self._service(row, volts)
        whole, record = main or whole, None if main else record
        usual = whole * sqft / row["sqft"]  # a tenant gets an even share
        found = "share" if main else record["by"] if record else "size"
        has = {"amps": amps or usual, "volts": volts, "known": bool(amps), "by": "typed" if amps else found}
        mine = self.records.noted.get(spot(lon, lat))
        has |= {"usual": usual, "usual_by": found, "record": record, "noted": mine}
        cap = service.mw_of(has["amps"], has["volts"])
        running = lambda k, amps: energy.running(
            k, sqft, sun, air, ask(k), service.mw_of(amps, volts), named=named and k == kind
        )
        if space:
            # The others in the building keep enough for a plain warehouse, and the rest could go to this tenant
            left = whole - service.amps_for(STORAGE_WATTS * (row["sqft"] - space) / 1e6, volts)
            most = max(running(kind, max(left, 1)), running(kind, has["amps"]))
            has["main"] = {"amps": whole, "known": bool(main), "share": most, "left": left}
        # Real services run from about half the guess to twice it, so say what either would mean
        ifs = [] if amps or main or record else [{"amps": a, "share": running(kind, a)} for a in (usual / 2, usual * 2)]
        peak = energy.peak(kind, load, air)
        big = service.grown(peak, volts) if grown and peak > cap else None
        dull = self.climate.dull(lon, lat)
        plan = energy.plan(kind, sqft, sun, air, facts["utility"]["cents"], load, cap, dull, big, grown, named)
        plan["part"] = sqft < row["sqft"]
        need = lambda k: round(service.amps_for(energy.peak(k, ask(k), air), volts))
        plan["wants"] = wants
        return {"facts": facts, "plant": want, "has": has, "ifs": ifs, "plan": plan, "running": running, "need": need}

    @lru_cache(maxsize=2048)  # the biggest landlords have more than a thousand
    def _facts(self, lon: float, lat: float, town: str = "") -> dict:
        return self.atlas.facts(lon, lat, True, town)

    @kept(64)
    def _building(
        self,
        building_id: int,
        kind: str,
        mw: float | None,
        amps: float | None,
        volts: float,
        space: int | None,
        main: float | None,
        wants: Asked | None,
        by: tuple[str, float] | None,
        suite: str,
    ) -> dict:
        """`space` is the part of the floor a tenant takes, when it isn't the whole building, and `main` the amps of
        the whole building when they know them. `by` is the month it has to be running."""
        row = self.buildings.get([building_id])[0]
        read = self._read(row, kind, mw, amps, volts, space, main, wants, grown=True)
        facts, want, has, plan, running = (read[k] for k in ("facts", "plant", "has", "plan", "running"))
        lon, lat = row["lon"], row["lat"]
        others = [
            {
                "id": k,
                "name": KINDS[k]["name"],
                "share": running(k, has["amps"]),
                "amps": read["need"](k),
            }
            for k in KINDS
        ]

        # A tenant's end of the building becomes the middle of the drawing, and the rest of it stands beside them
        walls, rest = self.buildings.outline(row, lon, lat), []
        if space:
            walls = layout.bay(walls, space / row["sqft"])
            lon, lat = Local(lon, lat).back(walls.centroid.x, walls.centroid.y)
            walls = shapely.transform(walls, lambda p: p - shapely.get_coordinates(walls.centroid))
            rest = [self.buildings.outline(row, lon, lat).difference(walls.buffer(0.5))]
        near = self.buildings.get(i for i in self.buildings.near(lon, lat, NEIGHBORS_M)[:260] if i != building_id)
        outlines = [self.buildings.outline(r, lon, lat) for r in near]
        surround = around(self.atlas, lon, lat)
        supply = power.source(facts["grid"], want["mw"])
        drawing, turn = layout.fit(
            kind,
            walls,
            row["height"] or USUAL_HEIGHT,
            [o for o in [*rest, *outlines] if o.distance(shapely.Point(0, 0)) < 400],
            Local(lon, lat).xz(supply["lon"], supply["lat"]) if supply else None,
            want["mw"],
            plan["battery_mwh"],
        )
        if space:
            most = max(getattr(rest[0], "geoms", rest), key=lambda g: g.area)
            near, outlines = [row, *near], [shapely.Polygon(most.exterior), *outlines]
        return report.building(
            row,
            facts,
            want,
            has,
            read["ifs"],
            plan,
            others,
            self.records.at(row),
            rules.zoning(lon, lat, facts["state"]),
            rules.flood(lon, lat, self.buildings.outline(row, lon, lat)),
            {
                "layout": drawing,
                "spot": {"x": 0, "z": 0, "turn": turn, "lon": lon, "lat": lat, "crosses": []},
                "around": {
                    **surround,
                    "ground": None,
                    "streets": self.streets.around(lon, lat),
                    "buildings": [
                        {
                            "height": r["height"] or USUAL_HEIGHT,
                            "at": np.round(shapely.get_coordinates(o)[:-1], 1).ravel().tolist(),
                        }
                        for r, o in zip(near, outlines)
                    ],
                },
            },
            by,
            self.owners.of(building_id),
            suite,
        )

    @kept(64)
    def easier(
        self, lon: float, lat: float, kind=None, mw=None, amps=None, volts=None, space=None, main=None, wants=None
    ) -> list[dict]:
        """Buildings about the size of the space needed, not far off, where the wires outside are more likely to bring
        what this floor needs. A utility's own number beats the estimate, and more room or a closer substation beats
        less."""
        row, b = self.buildings.at(lon, lat), self.buildings
        if row is None:
            return []
        here = self._read(row, *self._typed(row, kind, mw, amps, volts, space, main, wants))
        want, share = here["plant"], here["plan"]["cases"]["grid"]["share"]
        kind, sqft, mw = want["kind"], want["sqft"], want["mw"]

        def rate(x: float, y: float):
            grid = self.atlas.grid_facts(x, y)
            told, sub = power.answer(grid, mw), power.source(grid, mw)
            spare = grid["spare"]["mw"] if grid["spare"] and told["basis"] == "utility" else 0
            return power.RANK[told["level"]], bool(spare), spare or -(sub["mi"] if sub else 99), told["why"]

        mine = rate(row["lon"], row["lat"])
        ids = b.near(row["lon"], row["lat"], AWAY_MI * M_PER_MI)
        ids = ids[miles_between(row["lon"], row["lat"], b.lon[ids], b.lat[ids]) <= AWAY_MI]
        like = b.sqft[ids] / sqft
        found = []
        for i in ids[(like > 0.75) & (like < 1.5) & (ids != row["id"]) & b.offered[ids]][:LOOK_AT]:
            r = rate(b.lon[i], b.lat[i])
            # Worth the drive: a better answer, or clearly more of the same one
            more = r[2] > (mine[2] * 1.5 if mine[2] > 0 else mine[2] * 0.6)
            if r[0] > mine[0] or (r[:2] == mine[:2] and r[0] and more):
                found.append((r, int(i)))
        found.sort(key=lambda f: f[0][:3], reverse=True)

        def runs(r: dict) -> float:
            """The share of its floor that would run on what is usual for its size."""
            sun, air, *_ = self.climate.at(r["lon"], r["lat"], self.atlas.county(r["lon"], r["lat"], close=True))
            cap = service.mw_of(self._service(r)[0])
            ask = mw * r["sqft"] / sqft if want["own_mw"] else to_ask(kind, r["sqft"], air, wants)
            return energy.running(kind, r["sqft"], sun, air, ask, cap, named=bool(wants))

        # A line with more room is no help in a building that would run less floor to begin with
        picks = []
        for r, i in found:
            other = b.get([i])[0]
            theirs = runs(other) if len(picks) < 4 else 0
            if theirs and theirs >= share and theirs * other["sqft"] >= share * sqft:
                picks.append((r, other, theirs))
        # A closer substation alone is worth less than a utility's own number or a better answer, and the page says which
        readier = lambda r: r[0] > mine[0] or r[1]
        picks = [p for p in picks if readier(p[0])] or picks
        return [
            {
                "readier": readier(r),
                "name": title(other),
                "share": theirs,
                "place": ", ".join(p for p in (other["city"], other["state"]) if p),
                "sqft": other["sqft"],
                "lon": other["lon"],
                "lat": other["lat"],
                "mi": float(miles_between(row["lon"], row["lat"], other["lon"], other["lat"])),
                "way": scout.compass(row["lon"], row["lat"], other["lon"], other["lat"]),
                "why": r[3],
            }
            for r, other, theirs in picks
        ]

    @staticmethod
    def _typed(row: dict, kind=None, mw=None, amps=None, volts=None, space=None, main=None, wants=None) -> tuple:
        """What someone typed about a building, tidied up. Taking the whole floor is the same as not saying."""
        want = plant(kind or DEFAULT_INDOORS, None, mw)
        part = space if space and space < row["sqft"] else None
        return (
            want["kind"],
            want["mw"] if mw else None,
            amps and float(amps),
            float(volts or service.VOLTS),
            part,
            main and part and float(main),
            wants,
        )

    def building(
        self,
        lon: float,
        lat: float,
        kind=None,
        mw=None,
        amps=None,
        volts=None,
        space=None,
        main=None,
        wants=None,
        by=None,
        suite="",
    ) -> dict:
        """The building at a spot, and how much automation its power can run. `suite` is only a name for the letters."""
        row = self.buildings.at(lon, lat)
        if row is None:
            raise NotCovered("Pop Rocks has no building of 50,000 square feet or more at this spot.")
        typed = self._typed(row, kind, mw, amps, volts, space, main, wants)
        return self._building(row["id"], *typed, by, suite or "")

    def compare(
        self, saved: list[dict], kind: str, by: tuple[str, float] | None = None, wants: Asked | None = None
    ) -> list[dict]:
        """Every saved building under the same automation, the easiest to power first. The same space saved twice shows
        once, with the service someone typed in over the guess. One a newer map has lost comes last, as `gone`."""
        rows, gone = {}, []
        for s in sorted((s for s in saved if s["building"]), key=lambda s: (bool(s["amps"] or s["main"]), s["id"])):
            fit, row = {k: s[k] for k in ("amps", "volts", "space", "main")}, self.buildings.at(s["lon"], s["lat"])
            if (got := row and self._tried(row, kind, **fit, by=by, wants=wants)) is None:
                gone.append({"ids": [s["id"]], "name": s["name"], "gone": True})
                continue
            spot = row["id"], s["space"], s["suite"]
            before = rows.get(spot, {"ids": [], "note": ""})
            note = s["note"] or before["note"]
            shown = self._for_client(got["name"], roster.part_for_client(s["suite"] or ""), row, got["owner"])
            ids = [*before["ids"], s["id"]]
            its = {"suite": s["suite"], "loose": s.get("loose")}
            rows[spot] = {**got, **fit, **its, "note": note, "shown": shown, "ids": ids}
        return [*sorted(rows.values(), key=easiest), *gone]

    def tour(
        self, saved: list[dict], kind: str, by: tuple[str, float] | None = None, wants: Asked | None = None
    ) -> list[dict]:
        """The saved buildings as drives, every stop with what its main breaker or its transformer would mean."""
        rows = [r for r in self.compare(saved, kind, by, wants) if "gone" not in r]
        at = [(r["lon"], r["lat"]) for r in rows]
        out = []
        for drive in tour.drives(at):
            legs = [float(miles_between(*at[a], *at[b])) for a, b in zip(drive, drive[1:])]
            stops = [
                {**rows[i], "leg": leg, "plates": self._plates(rows[i], wants)} for i, leg in zip(drive, [None, *legs])
            ]
            out.append({"miles": sum(legs), "link": tour.directions([at[i] for i in drive]), "stops": stops})
        return out

    def _plates(self, r: dict, wants: Asked | None) -> dict:
        """What the floor could run for every size of service somebody may find there. A tenant gets an even share."""
        row, kind, volts = self.buildings.at(r["lon"], r["lat"]), r["kind"], r["service"]["volts"]
        runs = self._read(row, *self._typed(row, kind, volts=volts, space=r["space"], wants=wants))["running"]
        part = r["sqft"] / row["sqft"]
        likely = r["service"]["amps"] / part
        kva = service.amps_of(1 / 1000, volts)  # the amps in one
        return {
            # A service at a high voltage has no main breaker of a size that is sold
            "mains": [] if volts > 600 else tour.table(tour.MAINS, lambda n: runs(kind, n * part), likely),
            "transformers": tour.table(tour.TRANSFORMERS, lambda n: runs(kind, n * kva * part), likely / kva),
        }

    def _powered(
        self, row: dict, kind: str, amps=None, volts=None, space=None, main=None, wants=None, by=None, placed=True
    ) -> dict:
        """The numbers a list shows for one building, the same ones its own page has."""
        read = self._read(row, *self._typed(row, kind, None, amps, volts, space, main, wants))
        told = report.powered(row, *(read[k] for k in ("facts", "plant", "has", "ifs", "plan")), by, placed)
        return told

    def _tried(self, row: dict, kind: str, **fit) -> dict | None:
        """The same for one of many, with its owner. Whatever goes wrong with it goes to the log, and the others still
        get an answer."""
        try:
            owner = self.owners.among([row["id"]]).get(row["id"]) if fit.get("placed", True) else None
            return {**self._powered(row, kind, **fit), "owner": owner}
        except NotCovered:
            return None
        except Exception:
            log.exception("No answer for the building at %s, %s", row["lon"], row["lat"])
            return None

    # ---------- everything one owner has ----------

    @kept(16)
    def holds(
        self,
        owner: int,
        kind: str,
        by: tuple[str, float] | None = None,
        need: int | None = None,
        wants: Asked | None = None,
        most: int | None = SHOWN,
    ) -> dict:
        """Every building of one landlord, and how much each could run. The easiest `most` of them come with their
        numbers, and the rest are only on the map. For a client who needs so many square feet it is the ones with room
        for that."""
        if (who := self.owners.get(owner)) is None:
            raise NotCovered("That owner isn't on the map any more. Open the building again.")
        ids, names, mail, mailed = self.owners.holds(who)
        ids, b = np.array(ids), self.buildings
        fit = ids[b.sqft[ids] >= shortlist.TIGHT * need] if need else ids
        share, strain = self._running(kind, fit, need, wants)
        order = np.lexsort((-b.sqft[fit], strain, -np.round(np.minimum(share, service.ALL), 2)))
        rows = [self._held(r, kind, by, need, wants) for r in b.get(fit[order[:most]])]
        return {
            "id": who["id"],
            "known": who["known"],
            "mail": mail,
            "mailed": mailed,
            "name": who["known"] or who["name"],
            "kind": kind,
            "by": by and by[0],
            "names": [{"name": name, "count": n} for name, n in names],
            "count": len(ids),
            "sqft": int(b.sqft[ids].sum()),
            "need": need,
            "wants": wants and str(wants),
            "fit": len(fit),
            "runs": int((share >= service.ALL).sum()),
            "states": sorted(set(b.state[ids].tolist())),
            "rows": sorted(filter(None, rows), key=easiest),
            "all": [
                {"name": title(r), **{k: r[k] for k in ("id", "lon", "lat", "sqft")}, "share": round(float(s), 3)}
                for r, s in zip(b.get(fit), share)
            ],
        }

    def _held(
        self, row: dict, kind: str, by: tuple[str, float] | None, need: int | None, wants: Asked | None
    ) -> dict | None:
        space = part_of(row, need)
        got = self._tried(row, kind, space=space, by=by, wants=wants)
        return got and {**got, "id": row["id"], "space": space}

    # ---------- letters ----------

    def letter_to(
        self,
        owner: int,
        kind: str,
        by: tuple[str, float] | None = None,
        need: int | None = None,
        wants: Asked | None = None,
        also: int | None = None,
    ) -> list[str]:
        """The letter to one landlord, about the buildings of theirs that are the easiest to power and the one the
        broker came from, which is `also`."""
        rows = self.holds(owner, kind, by, need, wants)["rows"][:IN_ONE]
        if also in self.owners.holds(self.owners.get(owner))[0] and also not in [r["id"] for r in rows]:
            first = self._held(self.buildings.get([also])[0], kind, by, need, wants)
            rows = [first, *rows[: IN_ONE - 1]] if first else rows
        return self.letters(rows, kind, by, need, wants)

    def letters(
        self,
        rows: list[dict],
        kind: str,
        by: tuple[str, float] | None = None,
        need: int | None = None,
        wants: Asked | None = None,
    ) -> list[str]:
        """A letter to the landlord of each of these buildings, about all of theirs at once, for a client who wants
        `need` square feet or the space each row names. The ones without a company on file get none."""
        mine: dict[str, dict] = {}
        for r in rows:
            if not (owner := r.get("owner")) or not (row := self.buildings.at(r["lon"], r["lat"])):
                continue
            typed, suite = {k: r.get(k) for k in ("amps", "volts", "space", "main")}, r.get("suite")
            read = self._read(row, *self._typed(row, kind, None, **typed, wants=wants))
            now = (read[k] for k in ("facts", "plant", "has", "plan"))
            told = report.for_letter(row, *now, owner, suite, need or r.get("space"))
            mine.setdefault(owner["one"], {})[row["id"], typed["space"], suite] = told
        return [self._letter([*its.values()], by and by[0]) for its in mine.values()]

    def _letter(self, its: list[dict], by: str | None) -> str:
        """One letter about all of these. When their maps don't agree on who gets it or where, that is the company with
        the most of this landlord's buildings, at its busiest address. A public body has one name and one office here,
        in more than one spelling."""
        owner, to = its[0]["owner"], {}
        for k in ("to", "post"):
            said = Counter(b["owner"][k] for b in its if b["owner"][k]).most_common()
            to[k] = said[0][0] if said else ""
            if len(said) > 1 and owner["one"] == owner["desk"]:
                to[k] = self.owners.lead(owner["desk"])[k]
        return letters.to_landlord(to, its, by)

    # ---------- a broker's own list ----------

    def roster(
        self,
        text: str,
        kind: str,
        by: tuple[str, float] | None = None,
        need: int | None = None,
        wants: Asked | None = None,
    ) -> dict:
        """Every building in a list someone pasted, found on the map where it can be, and ranked for one kind of
        automation, in `need` square feet of each and on the service a client `wants` when they said. The list's own sizes
        and amps always win over a guess. Buildings that are too `small` for the client come after the others."""
        told, spots = roster.read(text, self._known), self._spots(text)
        rows = []
        for i, (r, (row, how, notes)) in enumerate(zip(told["rows"], spots)):
            line = {k: r[k] for k in ("suite", "cells", "quote")} | {"line": r["text"], "at": i}
            line["street"] = r["street"] or r["name"]
            if row is None:
                rows.append({**line, "how": "lost", "notes": notes})
                continue
            fit, more = roster.terms(r, row, how)
            small = taking(fit, row["sqft"], need)
            if small:
                more.insert(0, f"Too small for the {need:,} sq ft they need.")
            extra = {k: fit.pop(k) for k in ("share_of", "listed")}
            called = roster.for_client(r["street"] or r["name"], row, how, title(row), self.streets.known)
            part = roster.part_for_client(r["suite"], r["cells"], r["street"])
            if (got := self._tried(row, kind, **fit, by=by, wants=wants, placed=how != "town")) is None:
                rows.append({**line, "how": "lost", "notes": ["Pop Rocks has no answer for this spot."]})
                continue
            if how == "town" and by and got["day"]["needs"] == "service":
                got["day"]["says"] += " The grid outside wasn't checked."
            if r["unread"] and not fit["amps"]:
                more.insert(
                    0,
                    f'"{r["unread"]}" doesn\'t say how many amps the building has now, so '
                    + {"size": "these are a guess.", "noted": "this goes by the ones noted for it."}.get(
                        got["service"]["by"], "this goes by the record of its power."
                    ),
                )
            line |= {"how": how, "notes": notes + more, "small": small}
            line["shown"] = self._for_client(called, part, row, got["owner"])
            rows.append({**line, **extra, **got, **fit})
        found = sorted((r for r in rows if r["how"] != "lost"), key=lambda r: (r["small"], easiest(r)))
        return {
            "kind": kind,
            "by": by and by[0],
            "need": need,
            "wants": wants and str(wants),
            "head": told["head"],
            "left": told["left"],
            "guessed": told["guessed"],
            "aside": [r["cells"] for r in told["aside"]],
            "rows": found + [r for r in rows if r["how"] == "lost"],
        }

    @staticmethod
    def _for_client(called: str, part: str, row: dict, owner: dict | None) -> str:
        """What a client's book calls a building and its part. One without an address can go by its owner's name on the
        map, and then its town has to do."""
        if owner and not row["address"] and called == name_of(row):
            theirs = {plain(w) for k in ("name", "known") for w in re.findall(r"[^\W\d_]{3,}", owner[k] or "")}
            if theirs & {plain(w) for w in re.findall(r"[^\W\d_]{3,}", called)} - {plain(row["city"])}:
                called = f"Building in {row['city']}, {row['state']}"
        called = re.sub(r"\s*\[[^\]]*\]", "", called).strip() or called
        again = called.lower().endswith(part.lower()) or called.startswith("Building in ")
        return called if not part or again else f"{called}, {part}"

    @lru_cache(maxsize=1024)
    def _known(self, name: str, town: str) -> bool:
        """Whether the map has a building with exactly this name in a town."""
        found = self.placing.titled(name, self.placing.where(town), None)
        return isinstance(found, str) or bool(found) and found[1] == "address"

    @lru_cache(maxsize=4)
    def _spots(self, text: str) -> list[tuple[dict | None, str, list[str]]]:
        """The building behind each row, how it was found and what to know about that, or nothing and why. Finding them
        is the slow part, and it stays the same when only the automation changes."""
        told, place = roster.read(text, self._known), self.placing
        rows = told["rows"]
        above = [w for line in told["above"].splitlines() if (w := place.where(line))]
        above = min(above, key=lambda w: w["state"] == "--", default=None)  # one of ours, if any line names one
        places = [next(filter(None, map(place.where, r["towns"])), None) for r in rows]
        # A town whose state nobody typed is most likely the one near the others, when the others are near each other
        sure = [p["spots"][0] for p in places if p and len(p["spots"]) == 1]
        middle = {k: float(np.median([s[k] for s in sure])) for k in ("lon", "lat")} if sure else None
        away = lambda s: miles_between(middle["lon"], middle["lat"], s["lon"], s["lat"])
        if middle and np.median([away(s) for s in sure]) > REGION_MI:
            middle = None
        return [self._spot(r, p or above, middle, away) for r, p in zip(rows, places)]

    def _spot(self, r: dict, where: dict | None, middle: dict | None, away) -> tuple[dict | None, str, list[str]]:
        place, sqft, notes = self.placing, r["sqft"] or r["space"], []
        if r.get("spot") and (row := self.buildings.at(*r["spot"])):  # back from one of our own spreadsheets
            return (row, "street", [STILL_CLOSEST]) if r["unsure"] else (row, "address", [])
        if r.get("like") and where and where["spots"]:
            notes.append(
                f"Its town is blank in your list, so this is {where['spots'][0]['label']}, like the row above."
            )
        spots = where["spots"] if where else [middle] if middle else []
        if middle and len(spots) > 1:
            spots = sorted(spots, key=away)
        look = lambda town: (
            place.find(r["street"], where, town, sqft)
            or (r["cell"] not in ("", r["street"]) and place.find(r["cell"], where, town, sqft) or None)
        )
        tries = [(look(town), town) for town in spots or [None]]
        found, town = min(tries, key=lambda t: not t[0])
        if len(spots) > 1:
            notes.append(f"Your list doesn't name its state, so this is the one in {town['label']}.")
        if not found and r["name"]:
            found = place.titled(r["name"], where, sqft)
            if isinstance(found, str):
                return None, "lost", [found]
            if found and found[1] == "street":
                its = title(found[0])
                its = f"{found[0]['name']}, {its}" if found[0]["address"] else its
                return (*found, [f"The closest match by name is {its}, so check that it is the right one.", *notes])
            if found and r.get("unsure"):
                return found[0], "street", [STILL_CLOSEST, *notes]
            if found and not place.home(found[0], where):
                notes.append(f"The map has it in {found[0]['city']}, {found[0]['state']}.")
            if found:
                return (*found, notes)
        if not found:
            row, how = roster.unplaced(r, place.land(town if where else None, where["state"] if where else ""))
            if row is None:
                return None, "lost", [how]
            at = f"in {row['city']}" if row["city"] else f"in the middle of {STATES[row['state']]}"
            return row, how, [f"Not on the map, so this uses the weather {at}.", *notes]
        row, how = found
        its, typed = title(row), r["street"]
        next_town = where and where["city"] and not place.home(row, where)
        filed = f"The map has it in {row['city']}, {row['state']}"
        if how == "street" and next_town and halves(typed)[0] == halves(row["address"])[0]:
            return row, how, [f"{filed}, so check that it is the right one.", *notes]
        if how == "street":
            at = its if row["address"] else "a roof with no address on the map"
            return (
                row,
                how,
                [f"The closest match by street and size is {at}, so check that it is the right one.", *notes],
            )
        if next_town:
            notes.append(f"{filed}.")
        if core(halves(typed)[1]) != core(halves(row["address"])[1]):
            notes.append(f"The map spells it {row['address']}.")
        if r.get("unsure"):
            return row, "street", [STILL_CLOSEST, *notes]
        if (n := self._sharing(row, typed, where, town, r["sqft"])) > 1:
            says = f"{n} buildings with different owners share this address, so check that it is the right one."
            return row, "street", [says, *notes]
        return row, how, notes

    def _sharing(self, row: dict, typed: str, where: dict | None, town: dict | None, sqft: int | None) -> int:
        """How many buildings at an address it could be, when they don't all have the same landlord."""
        others = self.placing.at(typed, where, town)
        if sqft and off(row["sqft"], sqft) <= SAME:
            others = [r for r in others if off(r["sqft"], sqft) <= SAME]
        landlords = {(self.owners.of(r["id"]) or {}).get("one") for r in others} - {None}
        return len(others) if len(landlords) > 1 else 0


# "a 197,450 SF building for sale in Birchwood, GA"
IN_A_TOWN = re.compile(r"\bin ((?-i:[A-Z])[\w.'’-]+(?: (?-i:[A-Z])[\w.'’-]+){0,2}, (?-i:[A-Z]{2}))\b", re.I)
A_CITY = re.compile(r"\bcity\b:? ((?-i:[A-Z])[\w.'’-]+(?: (?-i:[A-Z][a-z.'’-]+))?)", re.I)  # "CITY Wind Gap"


def in_town(street: str, place: dict | None) -> str:
    """An address with its town behind it, as far as somebody named one."""
    town = place["spots"][0]["label"] if place and len(place["spots"]) == 1 else place["city"] if place else ""
    return ", ".join(filter(None, (street, town)))


def easiest(r: dict) -> tuple:
    """The order a list of buildings goes in: how much of the floor runs, then how much room is left over. A guess
    gets less credit for room than a number someone has read off the switchgear."""
    s, outside, day = r["service"], r["outside"], r.get("day")
    if s["share"] >= service.ALL:
        return (
            0,
            -s["amps"]
            / max(s["need_amps"], 1)
            * (1 if s["known"] or s["by"] == "noted" and not s["main"] else shortlist.SNUG),
        )
    then = (-round(day["share"], 2), -round(day["maybe"], 2)) if day else (-round(s["share"], 2), 0)
    return (1, *then, -round(s["share"], 2), -round(s["helped"], 2), -power.RANK[outside["level"]] if outside else 0)
