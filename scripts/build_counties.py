"""Builds data/app/counties.json: the outline of every county in the lower 48. The county a building stands in says
which state's prices and rules it goes by, so a river that is a state line has to run on the right side of it.

Source: the Census Bureau's county outlines at 1:500,000, saved as data/raw/census/cb_2021_us_county_500k.zip, from
https://www2.census.gov/geo/tiger/GENZ2021/shp/cb_2021_us_county_500k.zip
The 2021 file is the last one with Connecticut's eight counties. Later ones have its planning regions instead.

Usage (from the repo root):  pip install -r scripts/data/requirements.txt && python scripts/build_counties.py
"""

import json
from pathlib import Path

import pyogrio
import shapely

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "census" / "cb_2021_us_county_500k.zip"
OUT = ROOT / "data" / "app" / "counties.json"
SKIP = {"AK", "HI", "PR", "AS", "GU", "MP", "VI"}
FINE = 0.005  # degrees. Against the full outlines this puts 9 of 222,674 buildings in the wrong state


def main():
    d = pyogrio.read_dataframe(RAW)
    d = d[~d["STUSPS"].isin(SKIP)].sort_values("GEOID")
    # Simplified all together, so neighbors keep one line between them and no gap opens up
    shapes = shapely.coverage_simplify(d.geometry.to_numpy(), FINE)
    corners = lambda g: json.loads(shapely.to_geojson(g), parse_float=lambda v: round(float(v), 4))
    features = [
        {"type": "Feature", "properties": {"name": name, "state": state}, "geometry": corners(g)}
        for name, state, g in zip(d["NAME"], d["STUSPS"], shapes)
    ]
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))
    print(f"counties.json: {len(features)} counties, {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
