"""Ties the parts together: one object the API asks for ranked sites and for a full look at one site."""
from __future__ import annotations

import threading
from functools import cached_property, lru_cache

from poprocks import db, power, report, rules, scout
from poprocks.around import around
from poprocks.atlas import Atlas
from poprocks.climate import Climate
from poprocks.land import Land
from poprocks.model import SiteModel
from poprocks.places import Places
from poprocks.plants import DEFAULT, KINDS, MAX_SQFT, MIN_SQFT, ask_mw

MAX_MW = 2000


class NotCovered(ValueError):
    """The spot is outside the lower 48 states."""


def plant(kind: str | None, sqft: int | None, mw: float | None) -> tuple[str, int, float, bool]:
    """What was asked for, tidied up: kind, square feet, MW, and whether the MW is the person's own number."""
    kind = kind if kind in KINDS else DEFAULT["kind"]
    sqft = min(max(int(sqft or DEFAULT["sqft"]), MIN_SQFT), MAX_SQFT)
    if mw:
        return kind, sqft, min(max(float(mw), 0.1), MAX_MW), True
    return kind, sqft, ask_mw(kind, sqft), False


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
        with self._lock:          # two requests at once shouldn't read the map twice
            return self._atlas

    @cached_property
    def model(self) -> SiteModel:
        return SiteModel()

    def warm(self) -> None:
        """Reads the big files ahead of the first click."""
        atlas = self.atlas
        atlas.gas, atlas.labor, atlas.towns, atlas.capacity, self.model, self.climate.grid, self.land.file

    def scout(self, kind, sqft, mw, state=None, near=None) -> dict:
        kind, sqft, mw, own = plant(kind, sqft, mw)
        found = scout.rank(self.sites, mw, sqft, state, near)
        return {"kind": kind, "sqft": sqft, "mw": mw, "own_mw": own, **{k: found[k] for k in ("checked", "room", "powered")},
                "picks": [self._card(s) for s in found["picks"]]}

    @staticmethod
    def _card(s: dict) -> dict:
        keep = ("id", "name", "state", "county", "lon", "lat", "acres", "cents", "score", "parts", "supply_mi", "supply_kv")
        return {**{k: s[k] for k in keep}, "level": s["answer"]["level"], "label": power.LEVELS[s["answer"]["level"]], "why": s["answer"]["why"], "basis": s["answer"]["basis"], "reach_mw": power.reach(s["grid"])}

    def measure(self, lon: float, lat: float) -> dict:
        """A site row for a spot that isn't on the national list."""
        f = self.atlas.features(lon, lat)
        county = self.atlas.county(lon, lat)
        if county is None:
            raise NotCovered("Pop Rocks covers the lower 48 states. This spot is outside them.")
        return {"id": None, "lon": lon, "lat": lat, "state": county[-2:], "acres": None, "cents": f["price"], "highway_mi": f["hwy_mi"], "rail_mi": f["rail_mi"],
                "record": int(self.model.percentile([f])[0]), "land": self.land.at(lon, lat), "grid": self.atlas.grid_facts(lon, lat)}

    @lru_cache(maxsize=64)
    def _site(self, site_id: int | None, lon: float, lat: float, kind: str, sqft: int, mw: float, own: bool) -> dict:
        site = self.by_id.get(site_id) if site_id else self.measure(lon, lat)
        lon, lat = site["lon"], site["lat"]
        facts = self.atlas.facts(lon, lat)
        ground = db.load_ground(site_id) if site_id else None
        return report.build(facts, site, kind, sqft, mw, own, *self.climate.at(lon, lat), rules.zoning(lon, lat, facts["state"]), rules.flood(lon, lat),
                            self.land.at(lon, lat), around(self.atlas, lon, lat, ground))

    def site(self, kind=None, sqft=None, mw=None, site_id=None, lon=None, lat=None) -> dict:
        kind, sqft, mw, own = plant(kind, sqft, mw)
        if site_id is not None:
            if site_id not in self.by_id:
                raise KeyError(site_id)
            lon = lat = 0.0
        return self._site(site_id, round(float(lon), 5), round(float(lat), 5), kind, sqft, mw, own)
