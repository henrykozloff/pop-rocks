"""The map data, in memory, and every measurement Pop Rocks takes at a spot.

`features` are the twelve numbers the site models were trained on. `facts` is the longer list a
person wants to read. Both come from the same files in data/app, so the app, the national site
list and the training table can't disagree.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import cached_property
from itertools import chain
from pathlib import Path

import numpy as np

from poprocks import names
from poprocks.serving import Serving

APP_DATA = Path(__file__).resolve().parents[1] / "data" / "app"
MI_PER_DEG = 69.0
CAP_MI = 60.0
GEN_MI = 25  # how far out power plants count
KV_STEPS = (60, 100, 220, 345)  # voltages that matter for the power answer (poprocks/power.py)
BACKBONE_KV = 220  # from here up it is the grid's backbone. A plant under about 50 MW can't plug straight in
WORK_MI = 40  # how far people drive to a factory job
# Direct current lines, by voltage and where they start. A plant can't tap one without a converter station of its
# own, so they never count as supply. HIFLD doesn't say which ones they are.
DIRECT = {
    (1000, -121.11, 45.59),  # Pacific Intertie, Oregon to Los Angeles
    (500, -112.58, 39.5),  # Intermountain, Utah to Adelanto, California
    (500, -74.35, 40.47),  # Neptune, New Jersey to Long Island
    (450, -71.52, 42.57),  # Quebec to New England
    (450, -71.99, 44.32),
    (400, -101.16, 47.37),  # CU, North Dakota to the Twin Cities
    (250, -92.29, 46.77),  # Square Butte, North Dakota to Duluth
}

FEATURES = [
    "sub_mi",  # miles to the nearest substation
    "sub_kv5",  # highest substation voltage within 5 miles (kV)
    "sub_n5",  # substations within 5 miles
    "hv220_mi",  # miles to the nearest 220 kV or higher line
    "hv345_mi",  # miles to the nearest 345 kV or higher line
    "gen_mw25",  # log of plant capacity within 25 miles (MW)
    "hwy_mi",  # miles to the nearest interstate, freeway or expressway (FHWA National Highway System)
    "city_mi",  # miles to the nearest city of 100,000 or more
    "urban",  # 1 if the site is inside a built up area
    "queue_gw",  # log of generation waiting to connect in the county (MW, Berkeley Lab queues)
    "price",  # industrial power price of the utility that serves the site (cents per kWh, EIA-861)
    "rail_mi",  # miles to the nearest freight rail line, siding or yard in service (BTS/FRA)
]
LABELS = {
    "sub_mi": "Substation distance",
    "sub_kv5": "Substation voltage nearby",
    "sub_n5": "Substations within 5 mi",
    "hv220_mi": "220 kV+ line distance",
    "hv345_mi": "345 kV+ line distance",
    "gen_mw25": "Generation within 25 mi",
    "hwy_mi": "Freeway distance",
    "city_mi": "Distance to a big city",
    "urban": "Inside a built up area",
    "queue_gw": "Queue in the county",
    "price": "Industrial power price",
    "rail_mi": "Freight rail distance",
}
# More of these never hurts (+1) or never helps (-1). XGBoost keeps the model to it.
# The queue and price are left free: a busy queue marks both a strong grid and a crowded one.
# Rail is free too: it helps factories and warehouses, but data centers have no use for it.
MONOTONE = {
    "sub_mi": -1,
    "sub_kv5": 1,
    "sub_n5": 1,
    "hv220_mi": -1,
    "hv345_mi": -1,
    "gen_mw25": 1,
    "hwy_mi": -1,
    "city_mi": -1,
    "urban": 1,
    "queue_gw": 0,
    "price": 0,
    "rail_mi": 0,
}


def miles_between(lon1, lat1, lon2, lat2):
    t = math.pi / 180
    dlat, dlon = (lat2 - lat1) * t, (lon2 - lon1) * t
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1 * t) * np.cos(lat2 * t) * np.sin(dlon / 2) ** 2
    return 2 * 3958.8 * np.arcsin(np.sqrt(a))


@dataclass
class Hit:
    mi: float
    lon: float
    lat: float
    i: int  # which line


class Lines:
    """Many polylines with a box around each, for "what is the nearest one" and "what is in view"."""

    def __init__(self, parts: list[np.ndarray]):
        self.parts = parts
        xy, at = np.concatenate(parts), np.cumsum([0, *map(len, parts[:-1])])
        self.bbox = np.hstack([np.minimum.reduceat(xy, at), np.maximum.reduceat(xy, at)])

    def nearest(self, lon: float, lat: float) -> Hit:
        kx = math.cos(math.radians(lat))
        dx = np.maximum.reduce([self.bbox[:, 0] - lon, np.zeros(len(self.bbox)), lon - self.bbox[:, 2]]) * kx
        dy = np.maximum.reduce([self.bbox[:, 1] - lat, np.zeros(len(self.bbox)), lat - self.bbox[:, 3]])
        lower = np.hypot(dx, dy) * MI_PER_DEG
        # The closest box gives a first answer, and then only the boxes that could still beat it are worth a look
        i = int(lower.argmin())
        best = self._along(self.parts[i], lon, lat, kx, i)
        near = np.nonzero(lower <= best.mi)[0]
        for i in near[lower[near].argsort()]:
            if lower[i] > best.mi:
                break
            hit = self._along(self.parts[i], lon, lat, kx, int(i))
            if hit.mi < best.mi:
                best = hit
        return best

    @staticmethod
    def _along(xy, lon, lat, kx, i) -> Hit:
        a = (xy[:-1] - (lon, lat)) * (kx, 1)
        d = (xy[1:] - xy[:-1]) * (kx, 1)
        ln = (d**2).sum(1)
        t = np.where(ln > 0, np.clip(-(a * d).sum(1) / np.where(ln > 0, ln, 1), 0, 1), 0)
        p = a + d * t[:, None]
        dist = np.hypot(p[:, 0], p[:, 1])
        k = int(dist.argmin())
        return Hit(float(dist[k]) * MI_PER_DEG, lon + p[k, 0] / kx, lat + p[k, 1], i)

    def within(self, west, south, east, north) -> np.ndarray:
        b = self.bbox
        return np.nonzero((b[:, 0] <= east) & (b[:, 2] >= west) & (b[:, 1] <= north) & (b[:, 3] >= south))[0]


def _deltas(d) -> np.ndarray:
    return np.cumsum(np.asarray(d, dtype=np.int64).reshape(-1, 2), axis=0) / 1e4


def _chain(pieces) -> list[np.ndarray]:
    """Lines stored as one delta chain: each piece starts from the last point of the piece before."""
    xy = np.fromiter(chain.from_iterable(pieces), np.int64).reshape(-1, 2).cumsum(0) / 1e4
    return np.split(xy, np.cumsum([len(piece) // 2 for piece in pieces[:-1]]))


def _group_of(runs) -> np.ndarray:
    return np.repeat(np.arange(len(runs)), runs)


class Atlas:
    def __init__(self, data_dir: str | Path = APP_DATA):
        self.dir = d = Path(data_dir)
        read = lambda name: json.loads((d / f"{name}.json").read_bytes())

        # Power lines. s: i = in service, u = under construction, o = out of service, n = not known
        lines = read("lines")
        kv = np.asarray(lines["kv"], dtype=float)
        on = np.asarray(list(lines["s"])) != "o"
        parts = [_deltas(c) for c in lines["c"]]
        self.lines = Lines(parts)
        self.line_kv, self.line_on = kv, on
        direct = np.asarray([(int(v), *p[0].round(2).tolist()) in DIRECT for v, p in zip(kv, parts)])
        pick = lambda keep: (Lines([parts[i] for i in keep]), keep)
        # Every big line for the factory model, and the ones a plant could tap for the power answer
        self._big = {step: pick(np.nonzero((kv >= step) & on)[0]) for step in (220, 345)}
        self._tap = {step: pick(np.nonzero((kv >= step) & on & ~direct)[0]) for step in (220, 345)}

        subs = read("substations")
        self.sub_xy = np.asarray(subs["xy"], dtype=float).reshape(-1, 2) / 1e4
        self.sub_kv = np.asarray(subs["kv"], dtype=float)
        # The lowest voltage a substation steps down to, where the map says. Unknown ones count as zero
        self.sub_low = np.asarray(subs["minKv"], dtype=float)
        self.sub_name, self.sub_op, self.sub_est = subs["name"], subs["op"], np.asarray(subs["est"])

        plants = read("plants")["features"]
        running = [f for f in plants if "plan" not in f["properties"]]  # planned plants carry a "plan" date
        coming = [f for f in plants if "plan" in f["properties"]]
        at = lambda fs: np.asarray([f["geometry"]["coordinates"] for f in fs], dtype=float)
        self.plant_xy, self.plant_mw = at(running), np.asarray([f["properties"]["mw"] for f in running], dtype=float)
        self.plant_id = np.asarray([f["properties"]["id"] for f in running])  # a plant has a row for each fuel
        self.plant_fuel = np.asarray([f["properties"]["fuel"] for f in running])
        self.plan_xy, self.plan_mw = at(coming), np.asarray([f["properties"]["mw"] for f in coming], dtype=float)

        hw = read("highways")
        self.highways = Lines(_chain(hw["c"]))
        self._hw_name = [hw["names"][hw["groups"][g][1]] for g in _group_of(hw["runs"])]
        rail = read("rail")
        self.rail = Lines(_chain(rail["c"]))
        self._rail_group = [rail["groups"][g] for g in _group_of(rail["runs"])]
        self._rail_names, self._rail_kinds = rail["names"], rail["kinds"]

        places = read("places")
        big = [p for p in places if p["kind"] == "city" and p["pop"] >= 100_000]
        self.city_xy = np.asarray([[p["lon"], p["lat"]] for p in big], dtype=float)
        self.city_name = [f"{p['name']}, {p['state']}" for p in big]

        # Counties, for the queue and the job numbers
        from shapely import points
        from shapely.geometry import shape
        from shapely.strtree import STRtree

        self._point = points
        counties = read("counties")["features"]
        shapes = [shape(f["geometry"]) for f in counties]
        self.county_tree = STRtree(shapes)
        self.county_keys = _county_keys(counties, shapes)
        self.urban_tree = STRtree([shape(f["geometry"]).buffer(0) for f in read("urban")["features"]])
        q = read("queue")
        self.queue_mw = {k: v[q["fields"].index("mw")] for k, v in q["counties"].items()}
        self.serving = Serving(d)

    # ---------- files only a site report needs, read the first time one is asked for ----------

    @cached_property
    def gas(self):
        g = json.loads((self.dir / "gas.json").read_bytes())
        return Lines(_chain(g["c"])), [g["names"][g["groups"][k][1]] for k in _group_of(g["runs"])]

    @cached_property
    def labor(self):
        return json.loads((self.dir / "labor.json").read_bytes())

    @cached_property
    def towns(self):
        t = json.loads((self.dir / "towns.json").read_bytes())
        return {
            "xy": np.asarray(t["xy"], float).reshape(-1, 2) / 1e4,
            "pop": np.asarray(t["pop"]),
            "name": t["names"],
            "state": np.asarray(t["states"])[t["st"]],
        }

    @cached_property
    def capacity(self):
        """Spare room on local lines, from the few utilities that publish it (scripts/build_capacity.py)."""
        c = json.loads((self.dir / "capacity.json").read_bytes())
        circuit = np.asarray(c["c"])
        u = np.asarray([row[4] for row in c["circuits"]])[circuit]
        return {
            "x": np.asarray(c["x"]) * c["step"],
            "y": np.asarray(c["y"]) * c["step"],
            "mw": np.asarray(c["mw"]) / 10,
            "u": u,
            "eia": np.asarray([u["eia"] for u in c["utilities"]])[u],
            "utilities": c["utilities"],
        }

    # ---------- lookups ----------

    def county(self, lon: float, lat: float, close: bool = False) -> str | None:
        """ "Dallas|TX", the way the county files are keyed. A pier just outside every outline counts when `close` does."""
        hit = self.county_tree.query(self._point(lon, lat), predicate="within")
        if close and not len(hit):
            hit = self.county_tree.query_nearest(self._point(lon, lat), max_distance=0.1)
        return self.county_keys[hit[0]] if len(hit) else None

    def in_urban(self, lon: float, lat: float) -> bool:
        return len(self.urban_tree.query(self._point(lon, lat), predicate="within")) > 0

    def big_line(self, step: int, lon: float, lat: float) -> dict | None:
        """The closest alternating current line this strong."""
        lines, ids = self._tap[step]
        h = lines.nearest(lon, lat)
        return {"mi": h.mi, "kv": float(self.line_kv[ids[h.i]]), "lon": h.lon, "lat": h.lat} if h.mi <= CAP_MI else None

    def price(self, lon: float, lat: float, county: str | None) -> float:
        """What industry pays here, in cents. Outside every state it falls back to the middle of the state averages."""
        cents = self.serving.price(lon, lat, county[-2:] if county else None)
        return float(cents) if cents is not None else float(np.median(list(self.serving.averages.values())))

    def _subs(self, lon, lat):
        return miles_between(lon, lat, self.sub_xy[:, 0], self.sub_xy[:, 1])

    def features(self, lon: float, lat: float) -> dict:
        sd = self._subs(lon, lat)
        near5 = sd <= 5
        kv5 = self.sub_kv[near5]
        kv5 = kv5[kv5 > 0]
        gen = self.plant_mw[miles_between(lon, lat, self.plant_xy[:, 0], self.plant_xy[:, 1]) <= GEN_MI].sum()
        city = miles_between(lon, lat, self.city_xy[:, 0], self.city_xy[:, 1]).min()
        county = self.county(lon, lat)
        return {
            "sub_mi": min(float(sd.min()), CAP_MI),
            "sub_kv5": float(kv5.max()) if len(kv5) else 0.0,
            "sub_n5": float(near5.sum()),
            "hv220_mi": min(self._big[220][0].nearest(lon, lat).mi, CAP_MI),
            "hv345_mi": min(self._big[345][0].nearest(lon, lat).mi, CAP_MI),
            "gen_mw25": float(math.log1p(gen)),
            "hwy_mi": min(self.highways.nearest(lon, lat).mi, CAP_MI),
            "city_mi": min(float(city), 150.0),
            "urban": float(self.in_urban(lon, lat)),
            "queue_gw": float(math.log1p(self.queue_mw.get(county or "", 0) / 1000)),
            "price": self.price(lon, lat, county),
            "rail_mi": min(self.rail.nearest(lon, lat).mi, CAP_MI),
        }

    def _sub(self, i: int, mi: float) -> dict:
        lon, lat = self.sub_xy[i]
        return {
            "mi": round(float(mi), 2),
            "kv": max(float(self.sub_kv[i]), 0),
            "low": max(float(self.sub_low[i]), 0),
            "lon": float(lon),
            "lat": float(lat),
            "name": self.sub_name[i],
            "op": self.sub_op[i],
            "est": bool(self.sub_est[i]),
        }

    def _pair(self, ids: np.ndarray, sd: np.ndarray) -> tuple[dict | None, dict | None]:
        """The closest of these substations, and the next one that could back it up. Mapped twice or side by side
        is still one source, so the backup has to stand well apart."""
        ids = ids[np.argsort(sd[ids])]
        if not len(ids):
            return None, None
        apart = [i for i in ids[1:] if miles_between(*self.sub_xy[ids[0]], *self.sub_xy[i]) > 0.5]
        return self._sub(ids[0], sd[ids[0]]), self._sub(apart[0], sd[apart[0]]) if apart else None

    def grid_facts(self, lon: float, lat: float) -> dict:
        """What the power answer needs: the closest substation at each step of voltage, a second one that
        could back it up, and the closest big lines.

        The steps under 220 kV only count substations that also run at a voltage a mid sized plant can use."""
        sd = self._subs(lon, lat)
        near = np.nonzero(sd <= 5)[0]
        subs, second = {}, {}
        for step in KV_STEPS:
            fit = self.sub_kv[near] >= step
            if step < BACKBONE_KV:
                fit &= self.sub_low[near] < BACKBONE_KV
            subs[str(step)], second[str(step)] = self._pair(near[fit], sd)
        local = self.sub_low < BACKBONE_KV
        subs["any"], second["any"] = self._pair(near[local[near]], sd)
        if not subs["any"]:
            i = int(np.where(local, sd, np.inf).argmin())
            subs["any"] = self._sub(i, sd[i]) if sd[i] <= 40 else None
        pd = miles_between(lon, lat, self.plant_xy[:, 0], self.plant_xy[:, 1]) <= GEN_MI
        return {
            "subs": subs,
            "second": second,
            "line220": self.big_line(220, lon, lat),
            "line345": self.big_line(345, lon, lat),
            "gen_mw": float(self.plant_mw[pd].sum()),
            "gen_n": len(np.unique(self.plant_id[pd])),
            "spare": self.spare(lon, lat),
        }

    def workers(self, lon: float, lat: float) -> int:
        """Factory jobs in this county, and in every other whose middle is an ordinary drive away. BLS hides a few small
        counties, so it can run low."""
        w = self._work
        near = miles_between(lon, lat, w["lon"], w["lat"]) <= WORK_MI
        own = np.array(self.county_keys) == self.county(lon, lat)  # the middle of a desert county can be far off
        near[: len(own)] |= own
        return int(w["jobs"][near].sum())

    @cached_property
    def _work(self):
        middle = [g.representative_point() for g in self.county_tree.geometries]
        k = self.labor["fields"].index("mfg_jobs")
        jobs = [(self.labor["counties"].get(key) or [0] * 20)[k] or 0 for key in self.county_keys]
        spots = [(p.x, p.y, n) for p, n in zip(middle, jobs)]
        # Connecticut's counties have no numbers, but its planning regions do
        spots += [(lon, lat, n or 0) for _, lon, lat, n, _ in self.labor["regions"]]
        return dict(zip(("lon", "lat", "jobs"), np.array(spots, float).T))

    def pay(self, lon: float, lat: float, county: str) -> dict:
        """What factory work pays in this county, or in the planning region closest by in Connecticut."""
        if row := self.labor["counties"].get(county):
            return {"wage": dict(zip(self.labor["fields"], row))["mfg_wage"], "where": "the county"}
        if not county.endswith("|CT"):
            return {"wage": None, "where": "the county"}
        name, *_, wage = min(self.labor["regions"], key=lambda r: miles_between(lon, lat, r[1], r[2]))
        return {"wage": wage, "where": f"the {name} planning region"}

    def spare(self, lon: float, lat: float) -> dict | None:
        """The most spare capacity within half a mile on the lines of the utility that serves the spot. None where it
        doesn't publish any. A neighbor's line can run right past a building it will never feed."""
        c, half = self.capacity, 0.5 / MI_PER_DEG
        band = slice(*np.searchsorted(c["y"], (lat - half, lat + half)))  # the points run south to north
        away = np.hypot((c["x"][band] - lon) * math.cos(math.radians(lat)), c["y"][band] - lat)
        near = band.start + np.nonzero(away <= half)[0]
        if len(near):
            county = self.county(lon, lat)
            near = near[c["eia"][near] == self.serving.who(lon, lat, county[-2:] if county else None)]
        if not len(near):
            return None
        k = near[c["mw"][near].argmax()]
        u = c["utilities"][c["u"][k]]
        return {"mw": float(c["mw"][k]), "utility": u["id"], "source": u["source"], "url": u["url"]}

    def place(self, lon: float, lat: float, state: str | None = None) -> str:
        """ "Dallas, TX" or "6 mi SE of Dallas, TX". How far out counts as "in" grows with the town.
        A town across the state line only wins when it is more than twice as close."""
        t = self.towns
        mi = miles_between(lon, lat, t["xy"][:, 0], t["xy"][:, 1])
        if state:
            mi = np.where(t["state"] == state, mi, 2 * mi + 1)
        i = int(mi.argmin())
        name, d = f"{t['name'][i]}, {t['state'][i]}", float(miles_between(lon, lat, *t["xy"][i]))
        if d > 40:
            return f"{lat:.3f}, {lon:.3f}"
        if d < max(1.0, 0.005 * math.sqrt(t["pop"][i])):
            return name
        east, north = (lon - t["xy"][i, 0]) * math.cos(math.radians(lat)), lat - t["xy"][i, 1]
        way = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][round(math.degrees(math.atan2(east, north)) / 45) % 8]
        return f"{max(1, round(d))} mi {way} of {name}"

    def facts(self, lon: float, lat: float, close: bool = False, town: str = "") -> dict:
        """Everything a person would want to read about the spot."""
        county = self.county(lon, lat, close)
        state = county[-2:] if county else None
        hw, rl = self.highways.nearest(lon, lat), self.rail.nearest(lon, lat)
        gas_lines, gas_names = self.gas
        gs = gas_lines.nearest(lon, lat)
        cd = miles_between(lon, lat, self.city_xy[:, 0], self.city_xy[:, 1])
        city = int(cd.argmin())
        kind, owner, _ = self._rail_group[rl.i]
        plans = miles_between(lon, lat, self.plan_xy[:, 0], self.plan_xy[:, 1]) <= GEN_MI
        name = self._hw_name[hw.i]
        return {
            "lon": round(lon, 5),
            "lat": round(lat, 5),
            "place": self.place(lon, lat, state),
            "state": state,
            "county": names.county(county),
            "county_key": county,
            "grid": self.grid_facts(lon, lat),
            "coming_mw": float(self.plan_mw[plans].sum()),
            "highway": {"mi": hw.mi, "name": "" if name == "Unnamed freeway" else name},
            "rail": {
                "mi": rl.mi,
                "owner": names.railroad(self._rail_names[owner]),
                "kind": self._rail_kinds.get(kind, "track"),
            },
            "gas": {"mi": gs.mi, "operator": gas_names[gs.i]} if gs.mi <= CAP_MI else None,
            "city": {"mi": float(cd[city]), "name": self.city_name[city]},
            "utility": self.serving.describe(lon, lat, state, town),
            "queue_mw": self.queue_mw.get(county or "", 0),
            "labor": {
                **self.pay(lon, lat, county or ""),
                "us_wage": self.labor["us"]["manufacturing"]["wage"],
                "near": self.workers(lon, lat),
            },
        }


def _county_keys(counties: list[dict], shapes: list) -> list[str]:
    """ "Dallas|TX". Where a city stands apart from the county of the same name, the small one is the city."""
    keys, biggest = [f"{f['properties']['name']}|{f['properties']['state']}" for f in counties], {}
    for key, s in zip(keys, shapes):
        biggest[key] = max(biggest.get(key, 0), s.area)
    return [key if s.area == biggest[key] else key.replace("|", " city|") for key, s in zip(keys, shapes)]


def rule_score(f: dict) -> float:
    """Grid strength from 0 to 100: a close substation, its voltage, a close big line, power plants nearby."""
    c = lambda v: max(0.0, min(1.0, v))
    kv = f["sub_kv5"]
    kvp = (
        20
        if kv >= 345
        else 16
        if kv >= 220
        else 12
        if kv >= 138
        else 10
        if kv >= 115
        else 6
        if kv >= 69
        else 3
        if kv > 0
        else (2 if f["sub_n5"] else 0)
    )
    return (
        25 * c(1 - (f["sub_mi"] - 1) / 9)
        + kvp
        + 30 * c(1 - (f["hv220_mi"] - 0.5) / 14.5)
        + 25 * c(math.log10(1 + math.expm1(f["gen_mw25"])) / math.log10(4001))
    )


class States:
    """Lower 48 state outlines, for point lookups."""

    def __init__(self, data_dir: str | Path = APP_DATA):
        from shapely import points
        from shapely.geometry import shape
        from shapely.strtree import STRtree

        self._point = points
        feats = json.loads((Path(data_dir) / "states.json").read_bytes())["features"]
        self.abbr = [f["properties"]["abbr"] for f in feats]
        self.tree = STRtree([shape(f["geometry"]).buffer(0) for f in feats])

    def at(self, lon: float, lat: float) -> str | None:
        hit = self.tree.query(self._point(lon, lat), predicate="within")
        return self.abbr[hit[0]] if len(hit) else None
