"""Loads the same grid data the app ships (public/data) and measures a site.

Every feature here is computed the same way in lib/model.ts, so the score the
app shows matches the score the model was trained on.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MI_PER_DEG = 69.0
CAP_MI = 60.0
FEATURES = [
    "sub_mi",      # miles to the nearest substation
    "sub_kv5",     # highest substation voltage within 5 miles (kV)
    "sub_n5",      # substations within 5 miles
    "hv220_mi",    # miles to the nearest 220 kV or higher line
    "hv345_mi",    # miles to the nearest 345 kV or higher line
    "gen_mw25",    # log of plant capacity within 25 miles (MW)
    "hwy_mi",      # miles to the nearest major highway
    "city_mi",     # miles to the nearest city of 100,000 or more
    "urban",       # 1 if the site is inside a built up area
    "queue_gw",    # log of generation waiting to connect in the county (MW, Berkeley Lab queues)
    "price",       # industrial power price of the utility that serves the site (cents per kWh, EIA-861)
    "rail_mi",     # miles to the nearest freight rail line, siding or yard in service (BTS/FRA)
]
LABELS = {
    "sub_mi": "Substation distance",
    "sub_kv5": "Substation voltage nearby",
    "sub_n5": "Substations within 5 mi",
    "hv220_mi": "220 kV+ line distance",
    "hv345_mi": "345 kV+ line distance",
    "gen_mw25": "Generation within 25 mi",
    "hwy_mi": "Highway distance",
    "city_mi": "Distance to a big city",
    "urban": "Inside a built up area",
    "queue_gw": "Queue in the county",
    "price": "Industrial power price",
    "rail_mi": "Freight rail distance",
}
# More of these never hurts (+1) or never helps (-1). XGBoost keeps the model to it.
# The queue and price are left free: a busy queue marks both a strong grid and a crowded one.
# Rail is free too: it helps factories and warehouses, but data centers have no use for it.
MONOTONE = {"sub_mi": -1, "sub_kv5": 1, "sub_n5": 1, "hv220_mi": -1, "hv345_mi": -1,
            "gen_mw25": 1, "hwy_mi": -1, "city_mi": -1, "urban": 1, "queue_gw": 0, "price": 0, "rail_mi": 0}
# Used when no utility territory covers a site. Same number in lib/model.ts.
DEFAULT_PRICE = 8.0


def miles_between(lon1, lat1, lon2, lat2):
    r = 3958.8
    t = math.pi / 180
    dlat = (lat2 - lat1) * t
    dlon = (lon2 - lon1) * t
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1 * t) * np.cos(lat2 * t) * np.sin(dlon / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


def _decode_line(deltas):
    a = np.cumsum(np.asarray(deltas, dtype=np.int64).reshape(-1, 2), axis=0) / 1e4
    return a


def _nearest_on_segments(xy: np.ndarray, lon: float, lat: float) -> float:
    """Same flat projection as nearestOnPolyline in lib/score.ts."""
    kx = math.cos(lat * math.pi / 180)
    a = np.column_stack([(xy[:-1, 0] - lon) * kx, xy[:-1, 1] - lat])
    c = np.column_stack([(xy[1:, 0] - lon) * kx, xy[1:, 1] - lat])
    d = c - a
    ln = (d ** 2).sum(1)
    t = np.where(ln > 0, np.clip(-(a * d).sum(1) / np.where(ln > 0, ln, 1), 0, 1), 0)
    p = a + d * t[:, None]
    return float(np.sqrt((p ** 2).sum(1).min()) * MI_PER_DEG)


@dataclass
class _Lines:
    parts: list  # list of (n,2) arrays
    bbox: np.ndarray  # (n,4) minx miny maxx maxy


class Atlas:
    def __init__(self, data_dir: str | Path):
        d = Path(data_dir)
        lines = json.loads((d / "lines.json").read_text())
        subs = json.loads((d / "substations.json").read_text())
        # Operating plants only; planned ones (with a "plan" date) are not built yet.
        plants = [f for f in json.loads((d / "plants.json").read_text())["features"] if "plan" not in f["properties"]]
        highways = json.loads((d / "highways.json").read_text())["features"]
        urban = json.loads((d / "urban.json").read_text())["features"]
        places = json.loads((d / "places.json").read_text())

        self.lines = {}
        for min_kv in (220, 345):
            parts = [_decode_line(c) for c, kv, s in zip(lines["c"], lines["kv"], lines["s"]) if kv >= min_kv and s != "o"]
            self.lines[min_kv] = self._index(parts)
        hw_parts = []
        for f in highways:
            g = f["geometry"]
            for part in ([g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]):
                if len(part) >= 2:
                    hw_parts.append(np.asarray(part, dtype=float)[:, :2])
        self.highways = self._index(hw_parts)

        # Freight rail: one delta chain, each piece starting from the last point of the one
        # before (scripts/build_rail.py), decoded the same way as lib/rail.ts.
        self.rail = None
        if (d / "rail.json").exists():
            chain = json.loads((d / "rail.json").read_text())["c"]
            rail_parts, x, y = [], 0, 0
            for piece in chain:
                a = np.asarray(piece, dtype=np.int64).reshape(-1, 2)
                a[0] += (x, y)
                xy = np.cumsum(a, axis=0)
                x, y = int(xy[-1, 0]), int(xy[-1, 1])
                rail_parts.append(xy / 1e4)
            self.rail = self._index(rail_parts)

        xy = np.asarray(subs["xy"], dtype=float).reshape(-1, 2) / 1e4
        self.sub_xy = xy
        self.sub_kv = np.asarray(subs["kv"], dtype=float)
        self.plant_xy = np.asarray([f["geometry"]["coordinates"] for f in plants], dtype=float)
        self.plant_mw = np.asarray([f["properties"]["mw"] for f in plants], dtype=float)
        big = [p for p in places if p["kind"] == "city" and p["pop"] >= 100_000]
        self.city_xy = np.asarray([[p["lon"], p["lat"]] for p in big], dtype=float)

        # Counties (for the queue) and utility territories (for the price). Same lookups as the app.
        from shapely.geometry import Point, shape
        from shapely.strtree import STRtree
        self._Point = Point
        counties = json.loads((d / "counties.json").read_text())["features"]
        self.county_geoms = [shape(f["geometry"]) for f in counties]
        self.county_keys = [f"{f['properties']['name']}|{f['properties']['state']}" for f in counties]
        self.county_tree = STRtree(self.county_geoms)
        q = json.loads((d / "queue.json").read_text()) if (d / "queue.json").exists() else {"fields": ["mw"], "counties": {}}
        self.queue_mw = {k: v[q["fields"].index("mw")] for k, v in q["counties"].items()}
        utils = json.loads((d / "utilities.json").read_text())["features"] if (d / "utilities.json").exists() else []
        self.util_geoms = [shape(f["geometry"]) for f in utils]
        self.util_props = [f["properties"] for f in utils]
        self.util_tree = STRtree(self.util_geoms) if utils else None

        self.urban_rings = []
        for f in urban:
            g = f["geometry"]
            polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            for poly in polys:
                rings = [np.asarray(r, dtype=float)[:, :2] for r in poly]
                allp = rings[0]
                self.urban_rings.append((allp[:, 0].min(), allp[:, 1].min(), allp[:, 0].max(), allp[:, 1].max(), rings))

    @staticmethod
    def _index(parts):
        bbox = np.asarray([[p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()] for p in parts])
        return _Lines(parts, bbox)

    @staticmethod
    def _nearest_line(idx: _Lines, lon: float, lat: float) -> float:
        kx = math.cos(lat * math.pi / 180)
        dx = np.maximum.reduce([idx.bbox[:, 0] - lon, np.zeros(len(idx.bbox)), lon - idx.bbox[:, 2]]) * kx
        dy = np.maximum.reduce([idx.bbox[:, 1] - lat, np.zeros(len(idx.bbox)), lat - idx.bbox[:, 3]])
        lower = np.hypot(dx, dy) * MI_PER_DEG
        best = math.inf
        for i in np.argsort(lower):
            if lower[i] > best:
                break
            best = min(best, _nearest_on_segments(idx.parts[i], lon, lat))
        return best

    @staticmethod
    def _in_ring(ring: np.ndarray, x: float, y: float) -> bool:
        xi, yi = ring[:, 0], ring[:, 1]
        xj, yj = np.roll(xi, 1), np.roll(yi, 1)
        cross = ((yi > y) != (yj > y)) & (x < (xj - xi) * (y - yi) / np.where(yj - yi == 0, 1e-12, yj - yi) + xi)
        return bool(cross.sum() % 2)

    def in_urban(self, lon: float, lat: float) -> bool:
        for x0, y0, x1, y1, rings in self.urban_rings:
            if x0 <= lon <= x1 and y0 <= lat <= y1 and self._in_ring(rings[0], lon, lat):
                if not any(self._in_ring(h, lon, lat) for h in rings[1:]):
                    return True
        return False

    def county(self, lon: float, lat: float) -> str | None:
        p = self._Point(lon, lat)
        for i in self.county_tree.query(p):
            if self.county_geoms[i].contains(p):
                return self.county_keys[i]
        return None

    def price(self, lon: float, lat: float) -> float:
        """Smallest territory around the site wins, like utilityAt in lib/grid-context.ts."""
        if self.util_tree is None:
            return DEFAULT_PRICE
        p = self._Point(lon, lat)
        hits = [self.util_props[i] for i in self.util_tree.query(p) if self.util_geoms[i].contains(p)]
        hits.sort(key=lambda h: h["area"])
        return float(hits[0]["cents"]) if hits and hits[0].get("cents") is not None else DEFAULT_PRICE

    def features(self, lon: float, lat: float) -> dict:
        sd = miles_between(lon, lat, self.sub_xy[:, 0], self.sub_xy[:, 1])
        near5 = sd <= 5
        kv5 = self.sub_kv[near5]
        kv5 = kv5[kv5 > 0]
        pd25 = miles_between(lon, lat, self.plant_xy[:, 0], self.plant_xy[:, 1]) <= 25
        cd = miles_between(lon, lat, self.city_xy[:, 0], self.city_xy[:, 1])
        return {
            "sub_mi": min(float(sd.min()), CAP_MI),
            "sub_kv5": float(kv5.max()) if len(kv5) else 0.0,
            "sub_n5": float(near5.sum()),
            "hv220_mi": min(self._nearest_line(self.lines[220], lon, lat), CAP_MI),
            "hv345_mi": min(self._nearest_line(self.lines[345], lon, lat), CAP_MI),
            "gen_mw25": float(math.log1p(self.plant_mw[pd25].sum())),
            "hwy_mi": min(self._nearest_line(self.highways, lon, lat), CAP_MI),
            "city_mi": min(float(cd.min()), 150.0),
            "urban": 1.0 if self.in_urban(lon, lat) else 0.0,
            "queue_gw": float(math.log1p(self.queue_mw.get(self.county(lon, lat) or "", 0) / 1000)),
            "price": self.price(lon, lat),
            "rail_mi": min(self._nearest_line(self.rail, lon, lat), CAP_MI) if self.rail else CAP_MI,
        }


def rule_score(f: dict) -> float:
    """The app's hand-written power readiness score (lib/score.ts), for comparison."""
    c = lambda v: max(0.0, min(1.0, v))
    kv = f["sub_kv5"]
    kvp = 20 if kv >= 345 else 16 if kv >= 220 else 12 if kv >= 138 else 10 if kv >= 115 else 6 if kv >= 69 else 3 if kv > 0 else (2 if f["sub_n5"] else 0)
    return (25 * c(1 - (f["sub_mi"] - 1) / 9) + kvp + 30 * c(1 - (f["hv220_mi"] - 0.5) / 14.5)
            + 25 * c(math.log10(1 + math.expm1(f["gen_mw25"])) / math.log10(4001)))


class States:
    """Lower 48 state outlines from public/data/states.json, for point lookups."""

    def __init__(self, data_dir: str | Path):
        self.items = []
        for f in json.loads((Path(data_dir) / "states.json").read_text())["features"]:
            g = f["geometry"]
            polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            for poly in polys:
                r = np.asarray(poly[0], dtype=float)[:, :2]
                self.items.append((f["properties"]["abbr"], r[:, 0].min(), r[:, 1].min(), r[:, 0].max(), r[:, 1].max(), r))

    def at(self, lon: float, lat: float) -> str | None:
        for abbr, x0, y0, x1, y1, ring in self.items:
            if abbr and x0 <= lon <= x1 and y0 <= lat <= y1 and Atlas._in_ring(ring, lon, lat):
                return abbr
        return None
