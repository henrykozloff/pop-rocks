"""Ties the parts together: one object the API asks for ranked sites and for a full look at one site."""

from __future__ import annotations

import math
import threading
from functools import cached_property, lru_cache

from poprocks import db, ground, layout, power, report, rules, scout
from poprocks.around import Local, around
from poprocks.atlas import Atlas, miles_between
from poprocks.climate import Climate
from poprocks.land import Land
from poprocks.model import SiteModel
from poprocks.places import Places
from poprocks.plants import DEFAULT, KINDS, MAX_SQFT, MIN_SQFT, ask_mw

MAX_MW = 2000
NEAR_MI = 60  # how far "near Dallas" reaches
SPOT_M = 900  # room to slide the building around at a spot nobody measured


class NotCovered(ValueError):
    """The spot is outside the lower 48 states."""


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


class Engine:
    def __init__(self):
        self.sites = db.load_sites()
        self.by_id = {s["id"]: s for s in self.sites}
        self.places, self.climate, self.land = Places(), Climate(), Land()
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
