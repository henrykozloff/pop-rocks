"""The buildings no search should suggest, because their floor isn't for lease: steelworks, refineries, power stations
and data centers. They stay on the map, and each still has its own page."""

from __future__ import annotations

import json
import re

import numpy as np
import shapely

from poprocks.around import M_PER_DEG
from poprocks.atlas import APP_DATA

MILL = re.compile(
    r"\bhot strip|\b(?:strip|rolling|roll|slabbing|slab|plate|sheet|tin|hot) mill|mill aisle|blast furnace|melt shop|"
    r"\bq?-?bo[fp]\b|slab caster|annealing line|batch anneal|anneal bay|pickle line|sinter plant|"
    r"coke (?:plant|works|ovens?)|steelworks|smelter|refinery|cogen|observatory",
    re.I,
)
POWER = re.compile(
    r"power ?(?:plant|station|house)|(?:generating|steam) (?:station|plant)|hydroelectric|boiler house|\bnuclear\b|"
    r"\breactor\b|energy center|\bedwards station\b",
    re.I,
)
# The companies that run them, and the way they number their halls
DATA_CENTER = re.compile(
    r"data ?cent(?:er|re)|equinix|\bqts\b|digital realty|cyrus ?one|cloudhq|coresite|databank|centersquare|cyxtera|"
    r"flexential|tierpoint|ragingwire|edgeconnex|cologix|sabey|yondr|menlo digital|serverfarm|ovhcloud|evoque|"
    r"\bcolo(?:cation)?\b|digital fortress|\bxai\b|stargate|copt dc|powerhouse (?:pacific|ctp)|\biad-?\d|^iad$|\baws\b|"
    r"amazon web services|compass iad|iron mountain [a-z]{2,3}-\d|^ric\d dc\d|^(?:aligned|stack|ntt|h5|t5)\b|"
    r"^vantage (?:data|building|santa clara|[a-z]{2}\d)|^switch(?:$|:| las| supernap)|"
    r"^(?:google|microsoft) (?:arcola|leesburg|mango)",
    re.I,
)
# These four have offices and shops too, so the map's mark or the size has to agree
CLOUD = re.compile(r"google|microsoft|meta|apple|facebook", re.I)
CLOUD_HALL = re.compile(r"(?:google|microsoft|facebook)\b.*", re.I)
HALL = 200_000  # square feet: past this one with nothing but the company's name on it is no office

YARD = 300  # meters from a mill's walls that likely belong to it
BURNS = {"Gas", "Coal", "Oil", "Nuclear", "Hydro"}  # the stations with halls of their own
LEAST_MW = 100
SITE = 8  # meters for each square root of a MW: how far a station's halls stand from its spot on the map
MOST_SITE = 300
TALL, BESIDE = 30, 150  # meters: a boiler hall this tall this close to a substation was a power station once
FAR = 1200  # meters: what the middle of a huge building can be from its own wall
EARTH = M_PER_DEG * 180 / np.pi


def is_data_center(row: dict) -> bool:
    name, use = row["name"] or "", row["use"]
    if DATA_CENTER.search(name):
        return True
    if use in ("Industrial", "Warehouse"):
        return bool(CLOUD.fullmatch(name) or CLOUD_HALL.fullmatch(name))
    return bool(CLOUD.fullmatch(name)) and row["sqft"] > HALL


def flat(lon, lat) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mercator meters, where shapes keep their angles, and how many of them make a real one at each spot."""
    lat = np.radians(lat)
    return EARTH * np.radians(lon), EARTH * np.arctanh(np.sin(lat)), 1 / np.cos(lat)


class Ground:
    """Which buildings stand near others, wall to wall."""

    def __init__(self, b):
        self.b = b
        self.x, self.y, self.k = flat(b.lon, b.lat)
        self.middles = shapely.STRtree(shapely.points(self.x, self.y))

    def walls(self, ids: np.ndarray) -> np.ndarray:
        here = lambda i: lambda p: p * (self.k[i], -self.k[i]) + (self.x[i], self.y[i])
        rows = self.b.get(ids)
        return np.array(
            [shapely.transform(self.b.outline(r, r["lon"], r["lat"]), here(i)) for i, r in zip(ids, rows)], object
        )

    def beside(self, shapes: np.ndarray, reach: np.ndarray, k: np.ndarray, among: np.ndarray):
        """Pairs of a shape and a building of `among` whose walls stand within `reach` meters of it."""
        _, near = self.middles.query(shapes, "dwithin", (reach + FAR) * k)
        ids = np.unique(near)
        ids = ids[among[ids]]
        at, found = shapely.STRtree(self.walls(ids)).query(shapes, "dwithin", reach * k)
        return at, ids[found]


def heavy(b, rows: list[dict]) -> np.ndarray:
    """Which buildings are part of a steelworks, a refinery or a power station."""
    if not rows:
        return np.zeros(0, bool)
    names, uses = [r["name"] or "" for r in rows], np.array([r["use"] or "" for r in rows])
    own = np.array([bool(r["name"] or r["address"]) for r in rows])
    open_ = ~np.isin(uses, ["Warehouse", "Commercial"])
    works = np.isin(uses, ["Industrial", "Factory"])
    ground = Ground(b)

    # A mill is many halls, few of them named, so whatever stands around one goes with it, twice over
    mill = open_ & np.array([bool(MILL.search(n)) for n in names])
    for _ in range(2):
        ids = np.nonzero(mill)[0]
        mill[ground.beside(ground.walls(ids), np.full(len(ids), YARD), ground.k[ids], works)[1]] = True
    out = mill | open_ & np.array([bool(POWER.search(n)) for n in names])

    # Running stations stand on the map as one spot. A gas turbine can stand among ordinary warehouses, so a building
    # with a name or an address of its own has to be closer to one
    plants = [
        (*f["geometry"]["coordinates"], f["properties"]["mw"], f["properties"]["fuel"] in ("Gas", "Oil"))
        for f in json.loads((APP_DATA / "plants.json").read_bytes())["features"]
        if "plan" not in f["properties"] and f["properties"]["mw"] >= LEAST_MW and f["properties"]["fuel"] in BURNS
    ]
    lon, lat, mw, small = (np.array(v) for v in zip(*plants))
    x, y, k = flat(lon, lat)
    reach, spots = np.minimum(SITE * np.sqrt(mw), MOST_SITE), shapely.points(x, y)
    out[ground.beside(spots, reach, k, open_ & ~own)[1]] = True
    out[ground.beside(spots, np.where(small, reach / 2, reach), k, open_ & own)[1]] = True

    # One that shut down is in no list of stations
    ids = np.nonzero((uses == "Industrial") & (b.height > TALL))[0]
    subs = np.array(json.loads((APP_DATA / "substations.json").read_bytes())["xy"], float).reshape(-1, 2) / 1e4
    x, y, _ = flat(*subs.T)
    middles = shapely.points(ground.x[ids], ground.y[ids])
    away = shapely.STRtree(shapely.points(x, y)).query(middles, "dwithin", BESIDE * ground.k[ids])[0]
    out[ids[np.unique(away)]] = True
    return out
