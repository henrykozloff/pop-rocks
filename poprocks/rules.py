"""What the land around a site is zoned for, and whether it floods. Pop Rocks holds these maps for ten
big markets, each city's own zoning file and FEMA's flood layer. Anywhere else it says it has none."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from poprocks.atlas import APP_DATA

VERDICTS = {"a": "Allowed", "c": "Needs a permit", "n": "Not allowed", "u": "Needs rezoning", "?": "Check the code"}
FACTORY = 2  # which letter of a district's verdicts is about factories
HOUSTON = (-95.95, 29.4, -94.9, 30.2)


class Areas:
    """Polygons with a box around each. Rows are [code, outline, hole, hole...] in whole number steps."""

    def __init__(self, path: Path):
        self.file = f = json.loads(path.read_text())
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
    return json.loads((APP_DATA / folder / "index.json").read_text())["markets"]


def _in_box(b, lon, lat) -> bool:
    return b[0] <= lon <= b[2] and b[1] <= lat <= b[3]


def zoning(lon: float, lat: float, state: str | None) -> dict:
    for m in _markets("zoning"):
        if _in_box(m["bbox"], lon, lat) and (hits := _areas("zoning", m["key"]).at(lon, lat)):
            code, meaning, cls, verdicts, checked = hits[0]
            return {
                "known": True,
                "verdict": VERDICTS[verdicts[FACTORY]],
                "good": verdicts[FACTORY] in "ac",
                "source": m["source"],
                "url": m["url"],
                "text": f"{code}{f' ({meaning})' if meaning and meaning != code else ''}, {cls}."
                + (
                    ""
                    if checked
                    else " This is Pop Rocks' reading of the district, so check it against the city's code."
                ),
            }
    if _in_box(HOUSTON, lon, lat):
        return {
            "known": True,
            "verdict": "No zoning",
            "good": True,
            "source": "City of Houston",
            "url": "https://www.houstontx.gov/planning/DevelopRegs/",
            "text": "Houston has no zoning. Deed restrictions and city development rules apply instead.",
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


def flood(lon: float, lat: float) -> dict:
    for m in _markets("flood"):
        if not _in_box(m["bbox"], lon, lat):
            continue
        a = _areas("flood", m["key"])
        hits = a.at(lon, lat)
        known = {"known": True, "source": a.file["source"], "url": a.file["url"]}
        if not hits:
            return {
                **known,
                "good": True,
                "verdict": "Outside the flood zone",
                "text": "FEMA doesn't map this spot in the 100 year flood zone.",
            }
        zone, floodway = max(hits, key=lambda h: h[1])
        if floodway:
            return {
                **known,
                "good": False,
                "verdict": "Floodway",
                "text": "This land must stay open for flood water. Building here is very restricted.",
            }
        return {
            **known,
            "good": False,
            "verdict": f"Flood zone {zone}",
            "text": "FEMA maps this spot in the 100 year flood zone, so a new building must be raised or flood proofed.",
        }
    return {
        "known": False,
        "text": "Pop Rocks has no flood map here. FEMA's map service center has one for most counties.",
    }
