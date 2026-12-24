"""Every big building in the lower 48 that could hold automation: its real outline, its size and its address.
The list is data/buildings.db, made by scripts/build_buildings.py from Overture Maps."""

from __future__ import annotations

import math
import re
from functools import cached_property
from pathlib import Path

import numpy as np
import shapely
from sqlalchemy import Column, Float, Integer, LargeBinary, MetaData, String, Table, select

from poprocks.around import M_PER_DEG
from poprocks.db import ROOT, open_db

BUILDINGS_DB = ROOT / "data" / "buildings.db"
CLOSE = 60  # meters: how near a click has to land
SHORT = {
    "street": "st",
    "avenue": "ave",
    "av": "ave",
    "road": "rd",
    "boulevard": "blvd",
    "drive": "dr",
    "parkway": "pkwy",
    "pky": "pkwy",
    "highway": "hwy",
    "lane": "ln",
    "court": "ct",
    "place": "pl",
    "circle": "cir",
    "terrace": "ter",
    "trail": "trl",
    "expressway": "expy",
    "freeway": "fwy",
    "turnpike": "tpke",
    "square": "sq",
    "north": "n",
    "south": "s",
    "east": "e",
    "west": "w",
    "northeast": "ne",
    "northwest": "nw",
    "southeast": "se",
    "southwest": "sw",
    "saint": "st",
    "fort": "ft",
    "mount": "mt",
}

SHOPS = {"Commercial"}  # marked for shops or offices more than for industry
STREETS = {"st", "ave", "rd", "blvd", "dr", "pkwy", "hwy", "ln", "ct", "pl", "cir", "way", "loop", "trl", "fwy", "expy"}
MARKED = {"Warehouse", "Industrial", "Factory"}
# "Mill" alone is as often lofts, or one bay of a steelworks
FACTORY = re.compile(
    r"\b(plant|factory|(?:paper|textile|flour|feed|cotton|lumber|spinning|steel) ?mills?|manufactur\w*|assembly|foundry|works)\b",
    re.I,
)
# A steelworks, a refinery or a power station. Nobody leases a bay of one, so no search suggests them
HEAVY = re.compile(
    r"strip mill|rolling mill|slabbing mill|mill aisle|blast furnace|melt shop|coke (?:plant|works|ovens?)|steelworks|"
    r"refinery|power (?:plant|station|house)|generating (?:station|plant)|cogen",
    re.I,
)
YARD = 300  # meters around one that likely belong to it
NOT_ONE = re.compile(r"public works|water|waste|sewage|outlet|store|closed|former|abandoned|direct", re.I)

tables = MetaData()
buildings = Table(
    "buildings",
    tables,
    Column("id", Integer, primary_key=True),  # its place in the list, which the map's file shares
    Column("lon", Float),
    Column("lat", Float),
    Column("sqft", Integer),  # of ground it covers
    Column("use", String),  # what the map says it is, or empty
    Column("name", String),
    Column("address", String),  # "1200 Main St"
    Column("city", String),
    Column("state", String),
    Column("zip", String),
    Column("height", Float),  # meters, or empty
    Column("shape", LargeBinary),  # its corners, in tenths of a meter east and south of lon and lat
    Column("number", String, index=True),  # the house number, which is how an address gets found
    Column("name_key", String, index=True),
    Column("street", String),  # the closest one, for a building with no address or name of its own
)


def key(text: str) -> str:
    """ "1200 North Main Street, Suite 4" and "1200 n main st" read the same."""
    words = re.sub(r"[^a-z0-9 ]+", " ", re.sub(r"[.'’]", "", text.lower())).split()
    return " ".join(SHORT.get(w, w) for w in words)


def pack(corners: np.ndarray) -> bytes:
    return np.round(corners * 10).astype("<i2").tobytes()


def unpack(shape: bytes) -> np.ndarray:
    return np.frombuffer(shape, "<i2").reshape(-1, 2) / 10


class Buildings:
    def __init__(self, path: Path = BUILDINGS_DB):
        self.engine = open_db(path, tables) if path.exists() else None
        c = buildings.c
        rows = self._rows(select(c.lon, c.lat, c.sqft, c.state, c.use, c.name, c.height).order_by(c.id))
        self.lon, self.lat, self.sqft = (np.array([r[k] for r in rows], float) for k in ("lon", "lat", "sqft"))
        self.state = np.array([r["state"] or "" for r in rows], "U2")
        self.factory = np.array([is_factory(r) for r in rows], bool)
        self.height = np.array([r["height"] or np.nan for r in rows], float)
        self.named = np.array([bool(r["name"]) for r in rows], bool)
        self.shop = np.array([r["use"] in SHOPS for r in rows], bool)
        self.marked = np.array([r["use"] in MARKED for r in rows], bool)
        self.heavy = np.array([bool(HEAVY.search(r["name"] or "")) for r in rows], bool)
        works = np.array([r["use"] in ("Industrial", "Factory") for r in rows], bool)
        for i in np.nonzero(self.heavy)[0]:
            beside = self.near(self.lon[i], self.lat[i], YARD)
            self.heavy[beside[works[beside]]] = True

    def __len__(self):
        return len(self.lon)

    def _rows(self, query) -> list[dict]:
        if not self.engine:
            return []
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(query).mappings()]

    def near(self, lon: float, lat: float, meters: float) -> np.ndarray:
        """The ids of the buildings whose middles are in the square around a spot, closest first."""
        x = np.abs(self.lon - lon) * M_PER_DEG * math.cos(math.radians(lat))
        y = np.abs(self.lat - lat) * M_PER_DEG
        ids = np.nonzero((x < meters) & (y < meters))[0]
        return ids[np.hypot(x[ids], y[ids]).argsort()]

    def get(self, ids) -> list[dict]:
        ids = [int(i) for i in ids]
        by_id = {r["id"]: r for r in self._rows(select(buildings).where(buildings.c.id.in_(ids)))}
        return [by_id[i] for i in ids]

    def outline(self, row: dict, lon: float, lat: float) -> shapely.Polygon:
        """A building's walls in meters east and south of any spot."""
        x = (row["lon"] - lon) * M_PER_DEG * math.cos(math.radians(lat))
        z = (lat - row["lat"]) * M_PER_DEG
        return shapely.Polygon(unpack(row["shape"]) + (x, z))

    def at(self, lon: float, lat: float) -> dict | None:
        """The building someone pointed at: the one they are inside, or the closest within a short walk."""
        here, best = shapely.Point(0, 0), None
        for row in self.get(self.near(lon, lat, 900)[:60]):
            away = self.outline(row, lon, lat).distance(here)
            if away <= CLOSE and (best is None or away < best[0]):
                best = (away, row)
        return best and best[1]

    def in_view(self, west: float, south: float, east: float, north: float, limit: int = 4000) -> list[dict]:
        """The outlines on a piece of the map, biggest first, as corners in degrees."""
        ids = np.nonzero((self.lon > west) & (self.lon < east) & (self.lat > south) & (self.lat < north))[0]
        out = []
        for r in self.get(ids[self.sqft[ids].argsort()[::-1][:limit]]):
            corners = unpack(r["shape"]) / M_PER_DEG
            lon, lat = r["lon"] + corners[:, 0] / math.cos(math.radians(r["lat"])), r["lat"] - corners[:, 1]
            out.append(
                {
                    "id": r["id"],
                    "name": title(r),
                    "sqft": r["sqft"],
                    "height": r["height"],
                    "lon": r["lon"],
                    "lat": r["lat"],
                    "at": np.round(np.column_stack([lon, lat]), 6).ravel().tolist(),
                }
            )
        return out

    def search(self, query: str, limit: int = 6) -> list[dict]:
        """Buildings by street address, or by the name on them."""
        words = key(query).split()
        words = [w for w in words if w not in ("usa", "us")]
        if not words or len(" ".join(words)) < 4:
            return []
        c = buildings.c
        if words[0][0].isdigit() and len(words) > 1:
            found = self._rows(select(buildings).where(c.number == words[0]))
            # The last word may still be half typed, and a ZIP or town can be missing from the map
            score = lambda r: matches(words[1:], key(f"{r['address']} {r['city']} {r['state']} {r['zip']}").split()[1:])
            found = [(s, r) for r in found if (s := score(r))]
            if not found:
                return self._next_door(int(re.match(r"\d+", words[0])[0]), words[1:])
        elif len(words) > 1 and any(w in STREETS for w in words[1:]):
            found = [(1, r) for r in self._on_street(words)]
        else:
            start = " ".join(words)
            found = [
                (1, r)
                for r in self._rows(select(buildings).where(c.name_key >= start, c.name_key < start + "~").limit(200))
            ]
        found.sort(key=lambda f: (-f[0], -f[1]["sqft"]))
        return [as_place(r) for _, r in found[:limit]]

    def _on_street(self, street: list[str]) -> list[dict]:
        """Every building on a street, for when no number was typed."""
        word = next((w for w in street if len(w) > 2 and w not in SHORT.values()), "")
        rows = self._rows(select(buildings).where(buildings.c.address.ilike(f"%{word}%"))) if word else []
        full = lambda r: key(f"{r['address']} {r['city']} {r['state']} {r['zip']}").split()[1:]
        return [r for r in rows if matches(street, full(r)) == 1]

    @cached_property
    def words(self) -> set[str]:
        """Every word in every address, to tell a typo from a street name."""
        c = buildings.c
        rows = self._rows(select(c.address, c.city).distinct())
        return set(re.findall(r"[a-z]+", " ".join(f"{r['address']} {r['city']}" for r in rows).lower())) | {
            *SHORT.values()
        }

    def _next_door(self, number: int, street: list[str]) -> list[dict]:
        """No building with that number, so the closest ones on the same street. A suite or a side door often has a
        number of its own."""
        if len(street) < 2:
            return []
        found = [
            (abs(int(m[0]) - number), r) for r in self._on_street(street) if (m := re.match(r"\d+", r["number"] or ""))
        ]
        found = sorted((f for f in found if f[0] <= 200), key=lambda f: f[0])
        return [as_place(r, "Closest number, ") for _, r in found[:3]]


def is_factory(row: dict) -> bool:
    """Built to make things, by what the map says it is or by its name. An old mill with shops in it isn't one now."""
    name = row["name"] or ""
    works = row["use"] == "Industrial" and FACTORY.search(name) and not NOT_ONE.search(name)
    return bool(row["use"] == "Factory" or works)


def as_place(r: dict, sub: str = "") -> dict:
    """A building the way the search box lists it."""
    return {
        "kind": "building",
        "label": ", ".join(p for p in (title(r), r["city"], r["state"]) if p),
        "sub": f"{sub}{r['sqft']:,} sq ft",
        "sqft": r["sqft"],
        "lon": r["lon"],
        "lat": r["lat"],
    }


def matches(typed: list[str], real: list[str]) -> float:
    """0 when it isn't the one, more the better it fits. The street itself has to be right."""
    if not typed:
        return 0
    hits = [any(w == r or (i == len(typed) - 1 and r.startswith(w)) for r in real) for i, w in enumerate(typed)]
    street = next((i for i, w in enumerate(typed) if len(w) > 2 and w not in SHORT.values()), 0)
    return sum(hits) / len(typed) if hits[street] and sum(hits) >= 0.6 * len(typed) else 0


def title(row: dict) -> str:
    """What to call it: its address, or the name on the map, or the street it stands on."""
    if row["address"] or row["name"]:
        return row["address"] or row["name"]
    if not row["street"]:
        return "Building with no address on the map"
    return f"Building {'' if ' miles ' in row['street'] else 'on '}{row['street']}"
