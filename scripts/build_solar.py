"""Builds data/clean/roof_solar.csv: the solar that is already on the roofs of the app's buildings, one row a roof.

  New Jersey   the state's own drawings of every array of about a megawatt and up behind a customer's meter
  the survey   the US Geological Survey and Berkeley Lab's list of arrays of a megawatt and up, drawn from aerial photos

An array goes to the roof that at least half of it lies on, so a field or a parking lot next door never counts.

Usage (from the repo root):  python scripts/data/fetch.py solar
                             python scripts/build_solar.py
"""

from __future__ import annotations

import csv
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
import shapely

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks.buildings import M_PER_DEG, Buildings  # noqa: E402
from poprocks.records import spot  # noqa: E402

RAW, OUT = ROOT / "data" / "raw" / "solar", ROOT / "data" / "clean" / "roof_solar.csv"
FAR = 1200  # meters from an array's middle to the middle of the biggest roof it could be on
HALF = 0.5
# Watts of panels a square foot. A roof covered edge to edge gets about 20, so more is on the ground beside it as well
FULL = 20


def new_jersey():
    for f in json.loads((RAW / "new_jersey.geojson").read_bytes())["features"]:
        p = f["properties"]
        yield {
            "shape": shapely.geometry.shape(f["geometry"]),
            "source": "New Jersey",
            "number": p["PROJECTNUM"],
            "name": (p["COMPNAME"] or "").strip(),
            "kw": p["SYSTEMSIZE"],
            "year": p["YEAR"],
            "feeds": "building",
        }


def survey():
    with zipfile.ZipFile(RAW / "survey.zip") as z:
        file = next(n for n in z.namelist() if n.endswith(".geojson"))
        found = json.loads(z.read(file))["features"]
    for f in found:
        p = f["properties"]
        if p["p_sys_type"] == "rooftop":
            yield {
                "shape": shapely.geometry.shape(f["geometry"]),
                "source": "survey",
                "number": p["case_id"],
                "name": p["p_name"],
                "kw": p["p_cap_dc"] * 1000,
                "year": p["p_year"],
                "feeds": "neighbors" if p["p_comm"] == "community solar" else "",
            }


def under(b: Buildings, array) -> dict | None:
    """The roof an array lies on."""
    lon, lat = array.centroid.x, array.centroid.y
    flat = shapely.transform(
        array,
        lambda at: (at - (lon, lat)) * (M_PER_DEG * math.cos(math.radians(lat)), -M_PER_DEG),
    ).buffer(0)
    for row in b.get(b.near(lon, lat, FAR)[:150]):
        walls = b.outline(row, lon, lat)
        if walls.intersects(flat) and walls.intersection(flat).area >= HALF * flat.area:
            return row
    return None


def main():
    b, roofs = Buildings(), {}
    for source in (survey, new_jersey):  # New Jersey last, since it knows whose meter an array is behind
        found, seen = {}, 0
        for a in source():
            seen += 1
            if row := under(b, a["shape"]):
                found.setdefault(row["id"], (row, []))[1].append(a)
        for id, (row, arrays) in found.items():
            kw = sum(a["kw"] for a in arrays)
            if kw * 1000 <= FULL * row["sqft"]:
                last = max(arrays, key=lambda a: a["year"] or 0)
                roofs[id] = {**last, "kw": round(kw), "building": spot(row["lon"], row["lat"]), "sqft": row["sqft"]}
        print(f"{source.__name__}: {len(found):,} roofs under {seen:,} arrays")
    columns = "building,source,number,name,kw,year,feeds".split(",")
    rows = sorted(roofs.values(), key=lambda r: (r["source"], r["building"]))
    with OUT.open("w", newline="", encoding="utf-8") as f:
        out = csv.DictWriter(f, columns, extrasaction="ignore", lineterminator="\n")
        out.writeheader()
        out.writerows(rows)
    dense = np.array([r["kw"] * 1000 / r["sqft"] for r in rows])
    print(f"{OUT.relative_to(ROOT)}: {len(rows):,} roofs, {np.median(dense):.1f} watts a square foot in the middle")


if __name__ == "__main__":
    main()
