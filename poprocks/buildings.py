"""Every big building in the lower 48 that could hold automation: its real outline, its size and its address.
The list is data/buildings.db, made by scripts/build_buildings.py from Overture Maps."""

from __future__ import annotations

import math
import re
from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np
import shapely
from sqlalchemy import Column, Float, Integer, LargeBinary, MetaData, String, Table, func, select

from poprocks import unfit
from poprocks.around import M_PER_DEG
from poprocks.db import ROOT, open_db

BUILDINGS_DB = ROOT / "data" / "buildings.db"
CLOSE = 60  # meters: how near a click has to land
NEXT_TOWN = "In a nearby town, "  # over a building whose address is right and whose town isn't the one typed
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
SIDES = {"n", "s", "e", "w", "ne", "nw", "se", "sw"}
STREETS = {"st", "ave", "rd", "blvd", "dr", "pkwy", "hwy", "ln", "ct", "pl", "cir", "way", "loop", "trl", "fwy", "expy"}
SUITE = re.compile(r"(?:\b(?:suite|ste|unit)\b|#)\W*(?:\w*\d\w*|\w\b)", re.I)
MARKED = {"Warehouse", "Industrial", "Factory"}
# "Mill" alone is as often lofts, or one bay of a steelworks
FACTORY = re.compile(
    r"\b(plant|factory|(?:paper|textile|flour|feed|cotton|lumber|spinning|steel) ?mills?|manufactur\w*|assembly|foundry|works)\b",
    re.I,
)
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
    return re.sub(r"\bmc (?=[a-z])", "mc", " ".join(SHORT.get(w, w) for w in words))  # "Mc Dowell" is McDowell


def sides(words: list[str]) -> tuple[set, set]:
    """The side of town before a street's name and the one after it: "N Sam Houston Pkwy W" has both."""
    at = [i for i, w in enumerate(words) if w not in SIDES] or [0]
    return {w for w in words[: at[0]] if w in SIDES}, {w for w in words[at[-1] :] if w in SIDES}


def clash(a: list[str], b: list[str]) -> bool:
    """100 East Main isn't 100 West Main, unless one of them doesn't say."""
    return any(x and y and not x & y for x, y in zip(sides(a), sides(b)))


def pack(corners: np.ndarray) -> bytes:
    return np.round(corners * 10).astype("<i2").tobytes()


def unpack(shape: bytes) -> np.ndarray:
    return np.frombuffer(shape, "<i2").reshape(-1, 2) / 10


class Buildings:
    def __init__(self, path: Path = BUILDINGS_DB):
        self.engine = open_db(path, tables) if path.exists() else None
        c = buildings.c
        rows = self._rows(
            select(c.lon, c.lat, c.sqft, c.state, c.use, c.name, c.address, c.city, c.height).order_by(c.id)
        )
        self.lon, self.lat, self.sqft = (np.array([r[k] for r in rows], float) for k in ("lon", "lat", "sqft"))
        self.state = np.array([r["state"] or "" for r in rows], "U2")
        self.factory = np.array([is_factory(r) for r in rows], bool)
        self.height = np.array([r["height"] or np.nan for r in rows], float)
        self.named = np.array([bool(r["name"]) for r in rows], bool)
        self.shop = np.array([r["use"] in SHOPS for r in rows], bool)
        self.marked = np.array([r["use"] in MARKED for r in rows], bool)
        self.data_center = np.array([unfit.is_data_center(r) for r in rows], bool)
        # Every word in every address, to tell a typo from a street name
        said = " ".join({f"{r['address']} {r['city']}" for r in rows}).lower()
        self.words = {*re.findall(r"[a-z]+", said), *SHORT.values()}
        self.offered = ~(unfit.heavy(self, rows) | self.data_center)  # the ones a search may suggest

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

    def around(self, lon: float, lat: float, meters: float, state: str) -> list[dict]:
        """Every building of a state in the square around a spot."""
        c, tall = buildings.c, meters / M_PER_DEG
        wide = tall / math.cos(math.radians(lat))
        return self._inside(state, c.lon.between(lon - wide, lon + wide), c.lat.between(lat - tall, lat + tall))

    def get(self, ids) -> list[dict]:
        ids = [int(i) for i in ids]
        by_id = {r["id"]: r for r in self._rows(select(buildings).where(buildings.c.id.in_(ids)))}
        return [by_id[i] for i in ids]

    @staticmethod
    def corners(row: dict) -> np.ndarray:
        """A building's walls in degrees."""
        off = unpack(row["shape"]) / M_PER_DEG
        return np.column_stack([row["lon"] + off[:, 0] / math.cos(math.radians(row["lat"])), row["lat"] - off[:, 1]])

    def outline(self, row: dict, lon: float, lat: float) -> shapely.Polygon:
        """A building's walls in meters east and south of any spot."""
        x = (row["lon"] - lon) * M_PER_DEG * math.cos(math.radians(lat))
        z = (lat - row["lat"]) * M_PER_DEG
        walls = shapely.Polygon(unpack(row["shape"]) + (x, z))
        if walls.is_valid:
            return walls
        # A few outlines cross or touch themselves. Two inches more all round joins what only met at a corner
        return max(shapely.get_parts(walls.buffer(0).buffer(0.05, join_style="mitre")), key=shapely.area)

    @cached_property
    def middles(self) -> dict[tuple[float, float], int]:
        """Every building by its middle, about a meter exact. A few are on the map twice, and the first one counts."""
        spots = list(zip(self.lon.round(5).tolist(), self.lat.round(5).tolist()))
        return {spot: len(spots) - 1 - i for i, spot in enumerate(reversed(spots))}

    def at(self, lon: float, lat: float) -> dict | None:
        """The building someone pointed at: the one with this very middle, which on an L can be outside its walls, or
        the one they are inside, or the closest within a short walk."""
        if (own := self.middles.get((round(lon, 5), round(lat, 5)))) is not None:
            return self.get([own])[0]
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
            out.append(
                {
                    "id": r["id"],
                    "name": title(r),
                    "sqft": r["sqft"],
                    "height": r["height"],
                    "lon": r["lon"],
                    "lat": r["lat"],
                    "at": np.round(self.corners(r), 6).ravel().tolist(),
                }
            )
        return out

    def towns(self) -> list[tuple[str, str, float, float, int]]:
        """Every town the map files buildings under, its state, the middle of them and how many there are."""
        c = buildings.c
        # Named, because two averages without a name come back as one
        middle = func.avg(c.lon).label("lon"), func.avg(c.lat).label("lat"), func.count().label("count")
        rows = self._rows(select(c.city, c.state, *middle).group_by(c.city, c.state))
        return [tuple(r.values()) for r in rows]

    def in_zip(self, code: str) -> tuple[float, float] | None:
        """The middle of the buildings with a ZIP code."""
        c = buildings.c
        middle = func.avg(c.lon).label("lon"), func.avg(c.lat).label("lat")
        [row] = self._rows(select(*middle).where(c.zip == code))
        return (row["lon"], row["lat"]) if row["lon"] else None

    def search(self, query: str, stands=None, state: str = "", limit: int = 6) -> list[dict]:
        """Buildings by street address, or by the name on them. When the town that was typed is known it isn't in the
        `query`, and `stands` tells how well a building fits it: 0 when it's somewhere else, 1 in the next town."""
        by_name = False
        words = [w for w in key(SUITE.sub(" ", query)).split() if w not in ("usa", "us")]
        if not words or len(" ".join(words)) < 2:
            return []
        c, there = buildings.c, stands or (lambda r: 2)
        town = lambda r: None if stands else key(f"{r['city']} {r['state']} {r['zip']}").split()
        fits = lambda typed, r: there(r) and matches(typed, key(r["address"]).split()[1:], town(r))
        named = own_name(words[words[0][0].isdigit() :])
        if words[0][0].isdigit() and len(words) > 1:
            found = [(s, r) for r in self._inside(state, c.number == words[0]) if (s := fits(words[1:], r))]
            if not found and len(words) > 2:
                street = [r for r in self._with(named, state) if there(r) > 1 and fits(words[1:], r) == 1]
                return self._next_door(int(re.match(r"\d+", words[0])[0]), street)
        elif len(words) > 1 and any(w in STREETS for w in words[1:]):
            found = [(1, r) for r in self._with(named, state) if fits(words, r) == 1]
        else:
            start, by_name = " ".join(words), True
            start += " " if len(start) < 4 else ""  # UPS isn't Upstate Storage
            named = self._inside(state, c.name_key >= start, c.name_key < start + "~", limit=200)
            found = [(1, r) for r in named if there(r) > 1 and not only_town(r)]
        found.sort(key=lambda f: (-there(f[1]), -f[0], -f[1]["sqft"]))
        why = lambda r: NEXT_TOWN if there(r) == 1 else f"{r['name']}, " if by_name and r["address"] else ""
        return [as_place(r, why(r)) for _, r in found[:limit]]

    def called(self, name: str, starts: bool = False) -> list[dict]:
        """The buildings with exactly this name on them, or with one that `starts` with these words."""
        start = key(name)
        rows = self._inside("", buildings.c.name_key >= start, buildings.c.name_key < start + "~", limit=200)
        same = lambda r: key(r["name"]) == start or starts and key(r["name"]).startswith(f"{start} ")
        return [as_place(r) for r in rows if start and same(r) and not only_town(r)][:6]

    def _inside(self, state: str, *where, limit: int | None = None) -> list[dict]:
        """The buildings that fit, in one state when it is known."""
        where = (*where, buildings.c.state == state) if state else where
        return self._rows(select(buildings).where(*where).limit(limit))

    @lru_cache(maxsize=32)
    def _with(self, word: str, state: str) -> list[dict]:
        """Every building with a word in its address. This reads them all, and the next letter typed asks again."""
        return self._inside(state, buildings.c.address.ilike(f"%{word}%")) if word else []

    @staticmethod
    def _next_door(number: int, street: list[dict]) -> list[dict]:
        """No building has that number, so the closest ones on the same street. A suite or a side door often has a
        number of its own. They are only `maybe` the one, so the person is asked."""
        found = [(abs(int(m[0]) - number), r) for r in street if (m := re.match(r"\d+", r["number"] or ""))]
        found = sorted((f for f in found if f[0] <= 200), key=lambda f: f[0])
        return [as_place(r, "Closest number, ") | {"maybe": True} for _, r in found[:3]]


def only_town(row: dict) -> bool:
    """A few buildings are called "Atlanta, GA" on the map, which is no name."""
    return key(row["name"]) in (key(row["city"]), key(f"{row['city']} {row['state']}"))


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


def own_name(street: list[str]) -> str:
    """The first word that tells a street from others: "main" in "n main st" and "72" in "hwy 72"."""
    return next((w for w in street if (len(w) > 2 or w.isdigit()) and w not in SHORT.values()), "")


def matches(typed: list[str], real: list[str], town: list[str] | None = None) -> float:
    """0 when it isn't the one, more the better it fits. The street's own name has to be right, and most of the rest.
    With a `town` its words were typed too, and every word but the kind of street and its side has to be there."""
    last, words = len(typed) - 1, [*real, *(town or ())]
    there = lambda i, among: any(typed[i] == r or i == last and r.startswith(typed[i]) for r in among)
    name = own_name(typed)
    if not typed or not there(typed.index(name) if name else 0, real) or clash(typed, real):
        return 0
    hits = [there(i, words) for i in range(len(typed))]
    enough = all(h or w in SHORT.values() for h, w in zip(hits, typed)) if town else sum(hits) >= 0.6 * len(typed)
    return enough and sum(hits) / len(typed)


NTH = re.compile(r"\d(?:st|nd|rd|th)\b", re.I)  # some cities file 11th Street as "11Th Street"


GRID = re.compile(r"\b(?:[NSEW]\d+[nsew]\d+|A1a)\b")  # N64W23110 Main Street in Wisconsin, and Florida's A1A
LETTERS = re.compile(
    r"\b((?:county|co|state) (?:road|rd|highway|hwy) |cth |highway (?=(.)\2$))(?!ext$)([a-z]{1,3})$", re.I
)


def name_of(row: dict) -> str:
    """Its name on the map. Some campuses only number their buildings there."""
    return f"Building {row['name']}" if re.fullmatch(r"\W*\d+[a-z]?", row["name"] or "", re.I) else row["name"]


def title(row: dict) -> str:
    """What to call it: its address, or the name on the map, or the street it stands on."""
    if row["address"]:
        told = GRID.sub(lambda m: m[0].upper(), NTH.sub(lambda m: m[0].lower(), row["address"]))
        return LETTERS.sub(lambda m: m[1] + m[3].upper(), told)
    if row["name"]:
        return name_of(row)
    if not row["street"]:
        return "Building with no address on the map"
    return f"Building {'' if ' miles ' in row['street'] else 'on '}{row['street']}"
