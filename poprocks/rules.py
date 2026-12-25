"""What the land around a site is zoned for, and whether it floods. Pop Rocks holds these maps for ten
big markets, each city's own zoning file and FEMA's flood layer. Anywhere else it says it has none."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely

from poprocks.around import Local
from poprocks.atlas import APP_DATA

VERDICTS = {
    "a": "Allowed",
    "c": "Needs a permit",
    "n": "Not allowed",
    "u": "Needs rezoning",
    "?": "Check the code",
    "z": "No zoning",
}
FACTORY = 2  # which letter of a district's verdicts is about factories
TOUCH, ALL = 0.01, 0.975  # under this much of a building is a slip of the map's lines, and over this much is all of it


class Areas:
    """Polygons with a box around each. Rows are [code, outline, hole, hole...] in whole number steps."""

    def __init__(self, path: Path):
        self.file = f = json.loads(path.read_bytes())
        scale = f.get("scale", 1e5)
        ring = lambda d: np.cumsum(np.asarray(d, dtype=np.int64).reshape(-1, 2), axis=0) / scale
        self.rings = [[ring(r) for r in row[1:]] for row in f["polys"]]
        self.code = [row[0] for row in f["polys"]]
        self.box = np.asarray([[*r[0].min(0), *r[0].max(0)] for r in self.rings])

    def at(self, lon: float, lat: float) -> list:
        b = self.box
        near = np.nonzero((b[:, 0] <= lon) & (b[:, 2] >= lon) & (b[:, 1] <= lat) & (b[:, 3] >= lat))[0]
        return [
            self.file["codes"][self.code[i]]
            for i in near
            if _inside(self.rings[i][0], lon, lat) and not any(_inside(h, lon, lat) for h in self.rings[i][1:])
        ]

    def closest(self, lon: float, lat: float) -> list:
        """The area whose border comes nearest, for a spot that falls just outside all of them. A border can run straight
        for many miles, so this measures to the line itself and not to its corners."""
        flat = lambda ring: shapely.LinearRing(ring * (np.cos(np.radians(lat)), 1))
        borders = [shapely.MultiLineString([flat(r) for r in rings]) for rings in self.rings]
        off = shapely.distance(borders, shapely.Point(lon * np.cos(np.radians(lat)), lat))
        return self.file["codes"][self.code[int(np.argmin(off))]]

    def under(self, walls: shapely.Polygon) -> list:
        """What a whole building stands on: each area's code, and how much of the building is inside it."""
        west, south, east, north = walls.bounds
        b = self.box
        near = np.nonzero((b[:, 0] <= east) & (b[:, 2] >= west) & (b[:, 1] <= north) & (b[:, 3] >= south))[0]
        area = lambda i: shapely.make_valid(shapely.Polygon(self.rings[i][0], self.rings[i][1:]))
        return [(self.file["codes"][self.code[i]], area(i).intersection(walls).area / walls.area) for i in near]


def _inside(ring: np.ndarray, x: float, y: float) -> bool:
    xi, yi = ring[:, 0], ring[:, 1]
    xj, yj = np.roll(xi, 1), np.roll(yi, 1)
    cross = (yi > y) != (yj > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        return bool(np.count_nonzero(cross & (x < (xj - xi) * (y - yi) / (yj - yi) + xi)) % 2)


@lru_cache(maxsize=6)
def _areas(folder: str, key: str) -> Areas:
    return Areas(APP_DATA / folder / f"{key}.json")


@lru_cache
def _markets(folder: str) -> list[dict]:
    return json.loads((APP_DATA / folder / "index.json").read_bytes())["markets"]


def _in_box(b, lon, lat) -> bool:
    return b[0] <= lon <= b[2] and b[1] <= lat <= b[3]


def zoning(lon: float, lat: float, state: str | None) -> dict:
    for m in _markets("zoning"):
        if _in_box(m["bbox"], lon, lat) and (hits := _areas("zoning", m["key"]).at(lon, lat)):
            says = hits[0][3][FACTORY]
            return {
                "known": True,
                "verdict": VERDICTS[says],
                "good": says in "acz",
                "source": m["source"],
                "url": m["url"],
                "text": _district(*hits[0])
                if says != "z"
                else f"{hits[0][0]} has no zoning. Deed restrictions and city development rules apply instead.",
            }
    if state == "TX":
        return {
            "known": False,
            "text": "Texas counties can't zone, so land outside city limits is usually unzoned. Inside a city, check that city's map.",
        }
    return {
        "known": False,
        "text": "Pop Rocks has no zoning map here. Ask the city or county planning office what this land is zoned for.",
    }


def _district(code: str, meaning: str, cls: str, verdicts: str, checked: bool) -> str:
    named = f"{code} ({meaning})" if meaning and meaning != code else code
    reading = "" if checked else " This is Pop Rocks' reading of the district, so check it against the city's code."
    return f"{named}, {cls}.{reading}"


def flood(lon: float, lat: float, walls: shapely.Polygon | None = None) -> dict:
    """`walls` is a building's outline, in meters east and south of the spot. Open land goes by the spot alone."""
    for m in _markets("flood"):
        if not _in_box(m["bbox"], lon, lat):
            continue
        a = _areas("flood", m["key"])
        if walls:
            degrees = lambda p: np.column_stack(Local(lon, lat).back(*p.T))
            zones = a.under(shapely.transform(walls, degrees))
        else:
            zones = [(code, 1.0) for code in a.at(lon, lat)]
        return {"known": True, "source": a.file["source"], "url": a.file["url"], **_flooded(zones)}
    return {
        "known": False,
        "text": "Pop Rocks has no flood map here. FEMA's map service center has one for most counties.",
    }


def _flooded(zones: list) -> dict:
    """The answer for a building or a spot, from the zones under it and how much of it each one takes."""
    share, floodway = sum(s for _, s in zones), sum(s for (_, way), s in zones if way)
    if share < TOUCH:
        return {
            "good": True,
            "verdict": "Outside the flood zone",
            "text": "FEMA doesn't map this spot in the 100 year flood zone.",
        }
    if floodway > ALL:
        return {
            "good": False,
            "verdict": "Floodway",
            "text": "This land must stay open for flood water. Building here is very restricted.",
        }
    zone = max(zones, key=lambda z: z[1])[0][0]
    if share > ALL and floodway < TOUCH:
        return {
            "good": False,
            "verdict": f"Flood zone {zone}",
            "text": "FEMA maps this spot in the 100 year flood zone, so a new building must be raised or flood proofed.",
        }
    text = f"FEMA maps {_much(share)} of the building in the 100 year flood zone."
    if floodway < TOUCH:
        return {"good": False, "verdict": f"Partly in flood zone {zone}", "text": text}
    text += f" The floodway, which must stay open for flood water, takes {_much(floodway)}."
    return {"good": False, "verdict": "Partly in a floodway", "text": text}


def _much(share: float) -> str:
    """To the nearest 5%, because the map's own lines are only good to about 20 meters."""
    return "all" if share > ALL else f"about {5 * round(20 * share)}%" if share >= 0.05 else "under 5%"
