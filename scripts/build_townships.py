"""Builds data/app/townships.json: the townships that have big buildings in them, each at the middle of its own.

The post office doesn't know townships, so neither do the building map and GeoNames. But Franklin Township, New Jersey,
has more warehouses than most cities, and that is what its brokers call it.

    python3 scripts/data/fetch.py gazetteer
    python3 scripts/build_townships.py"""

import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapefile
from shapely import points
from shapely.geometry import shape
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "data" / "app"
OUT = APP / "townships.json"
SOURCE = ROOT / "data" / "raw" / "towns" / "cb_2024_us_cousub_500k.zip"
sys.path.insert(0, str(ROOT))
from poprocks.atlas import miles_between  # noqa: E402
from poprocks.places import Places, plain  # noqa: E402

TOWNSHIP, TOWN = {"44", "49"}, {"43"}  # the Census Bureau's own codes
# Townships run things here. In the Carolinas and Arkansas they are only lines on a map
STATES = set("IA IL IN KS MI MN MO ND NE NJ OH PA SD".split())
SAME_MI = 10.0  # a town of that name this close is the same place


def main():
    if not OUT.exists():
        OUT.write_text('{"townships": []}')  # what Places reads
    rows = sqlite3.connect(ROOT / "data" / "buildings.db").execute("select lon, lat from buildings").fetchall()
    at, places, found = np.array(rows), Places(APP), []
    every = [
        r
        for r in shapefile.Reader(str(SOURCE)).iterShapeRecords()
        if r.record["LSAD"] in TOWN or r.record["LSAD"] in TOWNSHIP and r.record["STUSPS"] in STATES
    ]
    inside = defaultdict(list)
    which, where = STRtree([shape(r.shape.__geo_interface__) for r in every]).query(points(at), predicate="within")
    for building, i in zip(which, where):
        inside[i].append(building)
    for i, its in inside.items():
        r = every[i].record
        lon, lat = np.median(at[its], axis=0)
        near = [t for t in places.named(plain(r["NAME"]), r["STUSPS"]) if miles_between(lon, lat, t[3], t[4]) < SAME_MI]
        if not near:
            name = r["NAME"] + " Township" * (r["LSAD"] in TOWNSHIP)
            found.append((len(its), name, r["STUSPS"], r["NAMELSADCO"], round(lon, 3), round(lat, 3)))
    found.sort(key=lambda t: (-t[0], t[1:]))
    out = {
        "source": "US Census Bureau, county subdivisions, 2024",
        "fields": ["buildings", "name", "state", "county", "lon", "lat"],
        "townships": found,
    }
    OUT.write_text(json.dumps(out, separators=(",", ":"), default=float))
    print(f"townships.json: {len(found):,} of {len(inside):,} with buildings, the rest are on the map as a town")
    print(*found[:12], sep="\n")


if __name__ == "__main__":
    main()
