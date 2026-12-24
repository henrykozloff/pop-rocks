"""Finds a place from what people type: a town, county, state, ZIP code or coordinates. It all comes
from files in data/app, so it works offline."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

from poprocks import names
from poprocks.atlas import APP_DATA

SAME = ((r"\bsaint\b", "st"), (r"\bfort\b", "ft"), (r"\bmount\b", "mt"))

REGIONS = {
    "Southeast": ["AL", "FL", "GA", "KY", "MS", "NC", "SC", "TN", "VA", "WV"],
    "Midwest": ["IA", "IL", "IN", "MI", "MN", "MO", "OH", "WI"],
    "Great Plains": ["KS", "ND", "NE", "OK", "SD"],
    "Northeast": ["CT", "DE", "MA", "MD", "ME", "NH", "NJ", "NY", "PA", "RI", "VT"],
    "Southwest": ["AZ", "NM", "NV", "OK", "TX"],
    "Gulf Coast": ["AL", "FL", "LA", "MS", "TX"],
    "Mountain West": ["CO", "ID", "MT", "NV", "UT", "WY"],
    "West Coast": ["CA", "OR", "WA"],
}


def plain(text: str) -> str:
    """ "St. Louis", "Saint Louis" and "st louis" all read the same."""
    t = re.sub(r"[.'’]", "", text.lower())
    t = re.sub(r"[-,\s]+", " ", t).strip()
    for a, b in SAME:
        t = re.sub(a, b, t)
    return t


def coordinates(q: str) -> tuple[float, float] | None:
    """ "40.73, -73.92", latitude first. Turned around if it only makes sense the other way."""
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
        self.towns = [
            (plain(n), n, t["states"][s], float(x), float(y), p)
            for n, s, (x, y), p in zip(t["names"], t["st"], xy, t["pop"])
        ]
        self.states = []
        for f in read("states")["features"]:
            pts = np.asarray(_points(f["geometry"]["coordinates"]))
            self.states.append(
                {
                    "id": f["properties"]["abbr"],
                    "name": f["properties"]["name"],
                    "box": [*pts.min(0).tolist(), *pts.max(0).tolist()],
                }
            )
        self.counties = []
        for f in read("counties")["features"]:
            p, pts = f["properties"], np.asarray(_points(f["geometry"]["coordinates"]))
            self.counties.append((plain(p["name"]), p["name"], p["state"], *((pts.min(0) + pts.max(0)) / 2).tolist()))
        z = read("zips")
        self.zips = {
            z["zip"][5 * i : 5 * i + 5]: (z["cities"][c], z["xy"][2 * i] / 1000, z["xy"][2 * i + 1] / 1000)
            for i, c in enumerate(z["city"])
        }

    def search(self, query: str, limit: int = 6) -> list[dict]:
        if c := coordinates(query):
            return [
                {"kind": "spot", "label": f"{c[1]:.4f}, {c[0]:.4f}", "sub": "Coordinates", "lon": c[0], "lat": c[1]}
            ]
        q = plain(query)
        if q in ("alaska", "ak", "hawaii", "hi", "puerto rico", "pr"):
            return []  # not covered, and Hawaiian Gardens in California isn't what they meant
        if re.fullmatch(r"\d{3,5}", q):
            hits = [k for k in self.zips if k.startswith(q)][:limit]
            return [
                {"kind": "zip", "label": k, "sub": self.zips[k][0], "lon": self.zips[k][1], "lat": self.zips[k][2]}
                for k in hits
            ]
        if len(q) < 2:
            return []
        if several := self._states_in(query):
            return [
                self._area(
                    "states", " and ".join(", ".join(s["name"] for s in several).rsplit(", ", 1)), "States", several
                )
            ]
        out = [
            self._area("region", name, f"{len(ids)} states", [s for s in self.states if s["id"] in ids])
            for name, ids in REGIONS.items()
            if len(q) > 2 and plain(name).startswith(q)
        ]
        out += [
            self._area("state", s["name"], "State", [s])
            for s in self.states
            if s["id"].lower() == q or (len(q) > 2 and plain(s["name"]).startswith(q))
        ]
        name, state = self._split_state(q)
        county = name.removesuffix(" county").removesuffix(" parish")
        if county == name:
            found = []
            for key, label, st, lon, lat, pop in self.towns:
                if state and st != state:
                    continue
                # An exact name counts for more, but a tiny one shouldn't push a big city off the top
                weight = (
                    20
                    if key == name
                    else 1
                    if key.startswith(name)
                    else 0.02
                    if len(name) > 3 and f" {name}" in key
                    else 0
                )
                if weight:
                    found.append(
                        (
                            weight * (pop + 1),
                            {
                                "kind": "town",
                                "label": f"{label}, {st}",
                                "sub": f"{pop:,} people",
                                "lon": lon,
                                "lat": lat,
                            },
                        )
                    )
            out += [f for _, f in sorted(found, key=lambda f: -f[0])[:limit]]
        if len(county) > 2:
            out += [
                {"kind": "county", "label": names.county(f"{label}|{st}"), "sub": "County", "lon": lon, "lat": lat}
                for key, label, st, lon, lat in self.counties
                if key.startswith(county) and (not state or st == state)
            ][: limit if county != name else 2]
        return out[:limit]

    def town_in(self, address: str) -> list[dict]:
        """The town an address is in, for when the building itself isn't on the map: the longest ending that is
        exactly a ZIP code, or a town with its state."""
        words = plain(address).split()
        for i in range(1, len(words)):
            tail = " ".join(words[i:])
            name, state = self._split_state(tail)
            if words[i:] == words[-1:] and tail in self.zips:
                return self.search(tail)[:1]
            if state and any(key == name and st == state for key, _, st, *_ in self.towns):
                return [{**self.search(tail)[0], "sub": "Address not mapped"}]
        return []

    @staticmethod
    def _area(kind: str, label: str, sub: str, states: list[dict]) -> dict:
        boxes = np.array([s["box"] for s in states])
        west, south, east, north = *boxes[:, :2].min(0), *boxes[:, 2:].max(0)
        return {
            "kind": kind,
            "label": label,
            "sub": sub,
            "states": [s["id"] for s in states],
            "lon": float(west + east) / 2,
            "lat": float(south + north) / 2,
        }

    def _states_in(self, query: str) -> list[dict]:
        """ "OH, IN and Kentucky" is three states. One word that isn't a state and it's something else."""
        words = [plain(w) for w in re.split(r",|;|/|&|\band\b|\bor\b", query) if w.strip()]
        found = [next((s for s in self.states if w in (s["id"].lower(), plain(s["name"]))), None) for w in words]
        return found if len(found) > 1 and all(found) else []

    def _split_state(self, q: str) -> tuple[str, str | None]:
        """ "ashburn va" and "ashburn virginia" are both Ashburn in Virginia."""
        for s in self.states:
            for tail in (plain(s["name"]), s["id"].lower()):
                if q.endswith(f" {tail}"):
                    return q[: -len(tail) - 1], s["id"]
        return q, None


def _points(c) -> list:
    return [c] if isinstance(c[0], (int, float)) else [p for part in c for p in _points(part)]
