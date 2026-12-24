"""Finds a place from what people type: a town, county, state, ZIP code or coordinates. It all comes
from files in data/app, so it works offline."""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

from poprocks.atlas import APP_DATA

SAME = ((r"\bsaint\b", "st"), (r"\bfort\b", "ft"), (r"\bmount\b", "mt"))


def plain(text: str) -> str:
    """"St. Louis", "Saint Louis" and "st louis" all read the same."""
    t = re.sub(r"[.'’]", "", text.lower())
    t = re.sub(r"[-,\s]+", " ", t).strip()
    for a, b in SAME:
        t = re.sub(a, b, t)
    return t


def coordinates(q: str) -> tuple[float, float] | None:
    """"40.73, -73.92", latitude first. Turned around if it only makes sense the other way."""
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)[,\s]+(-?\d+(?:\.\d+)?)\s*", q)
    if not m:
        return None
    lat, lon = float(m[1]), float(m[2])
    if abs(lat) > 50 or lon > 0:
        lat, lon = lon, lat
    return (lon, lat) if 24 <= lat <= 50 and -125.5 <= lon <= -66 else None


class Places:
    def __init__(self, data_dir: Path = APP_DATA):
        read = lambda name: json.loads((Path(data_dir) / f"{name}.json").read_text())
        t = read("towns")
        xy = np.asarray(t["xy"], float).reshape(-1, 2) / 1e4
        self.towns = [(plain(n), n, t["states"][s], float(x), float(y), p) for n, s, (x, y), p in zip(t["names"], t["st"], xy, t["pop"])]
        self.states = []
        for f in read("states")["features"]:
            pts = np.asarray(_points(f["geometry"]["coordinates"]))
            self.states.append({"id": f["properties"]["abbr"], "name": f["properties"]["name"], "box": [*pts.min(0).tolist(), *pts.max(0).tolist()]})
        self.counties = []
        for f in read("counties")["features"]:
            p, pts = f["properties"], np.asarray(_points(f["geometry"]["coordinates"]))
            self.counties.append((plain(p["name"]), p["name"], p["state"], *((pts.min(0) + pts.max(0)) / 2).tolist()))
        z = read("zips")
        self.zips = {z["zip"][5 * i:5 * i + 5]: (z["cities"][c], z["xy"][2 * i] / 1000, z["xy"][2 * i + 1] / 1000) for i, c in enumerate(z["city"])}

    def search(self, query: str, limit: int = 6) -> list[dict]:
        if c := coordinates(query):
            return [{"kind": "spot", "label": f"{c[1]:.4f}, {c[0]:.4f}", "sub": "Coordinates", "lon": c[0], "lat": c[1]}]
        q = plain(query)
        if re.fullmatch(r"\d{3,5}", q):
            hits = [k for k in self.zips if k.startswith(q)][:limit]
            return [{"kind": "zip", "label": k, "sub": self.zips[k][0], "lon": self.zips[k][1], "lat": self.zips[k][2]} for k in hits]
        if len(q) < 2:
            return []
        out = [{"kind": "state", "label": s["name"], "sub": "State", "state": s["id"], "box": s["box"], "lon": (s["box"][0] + s["box"][2]) / 2, "lat": (s["box"][1] + s["box"][3]) / 2}
               for s in self.states if s["id"].lower() == q or (len(q) > 2 and plain(s["name"]).startswith(q))]
        name, state = self._split_state(q)
        county = name.removesuffix(" county").removesuffix(" parish")
        if county == name:
            found = []
            for key, label, st, lon, lat, pop in self.towns:
                if state and st != state:
                    continue
                # An exact name counts for more, but a tiny one shouldn't push a big city off the top
                weight = 20 if key == name else 1 if key.startswith(name) else 0.02 if len(name) > 3 and f" {name}" in key else 0
                if weight:
                    found.append((weight * (pop + 1), {"kind": "town", "label": f"{label}, {st}", "sub": f"{pop:,} people", "lon": lon, "lat": lat}))
            out += [f for _, f in sorted(found, key=lambda f: -f[0])[:limit]]
        if len(county) > 2:
            out += [{"kind": "county", "label": f"{label} {'Parish' if st == 'LA' else 'County'}, {st}", "sub": "County", "lon": lon, "lat": lat}
                    for key, label, st, lon, lat in self.counties if key.startswith(county) and (not state or st == state)][:limit if county != name else 2]
        return out[:limit]

    def _split_state(self, q: str) -> tuple[str, str | None]:
        """"ashburn va" and "ashburn virginia" are both Ashburn in Virginia."""
        for s in self.states:
            for tail in (plain(s["name"]), s["id"].lower()):
                if q.endswith(f" {tail}"):
                    return q[:-len(tail) - 1], s["id"]
        return q, None


def _points(c) -> list:
    return [c] if isinstance(c[0], (int, float)) else [p for part in c for p in _points(part)]
