"""Builds data/app/mix.json: what the power plants in each part of the grid burn or catch, from EPA's eGRID for 2023.

EPA splits the country into 27 eGRID subregions, drawn so that little power crosses their borders, and adds up a year of
every plant in each one. A building sits in one of them.

Sources (made by `python3 scripts/data/fetch.py egrid`): data/raw/egrid/egrid2023.xlsx, sheet SRL23, and
data/raw/egrid/subregions.zip, the borders. Needs openpyxl and pyshp.

Usage (from the repo root):  python scripts/build_mix.py
"""

import json
from pathlib import Path

import numpy as np
import openpyxl
import shapefile
import shapely
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw" / "egrid", ROOT / "data" / "app" / "mix.json"
YEAR = 2023
SCALE = 1000  # steps to a degree
SIMPLIFY = 0.01  # degrees, about a kilometer. The borders are EPA's own best guess to begin with
# EPA's columns, in our words. Whatever is left is oil, wood, waste, steam out of the ground and the unknown
FUELS = {"coal": "SRCLPR", "gas": "SRGSPR", "nuclear": "SRNCPR", "hydro": "SRHYPR", "wind": "SRWIPR", "solar": "SRSOPR"}
# EPA names them after the councils that keep the grid reliable. These say where they are. Alaska, Hawaii and Puerto
# Rico are outside the lower 48
PLACES = {
    "AZNM": "the Southwest",
    "CAMX": "California",
    "ERCT": "Texas",
    "FRCC": "Florida",
    "MROE": "eastern Wisconsin",
    "MROW": "the upper Midwest",
    "NEWE": "New England",
    "NWPP": "the Northwest, Nevada and Utah",
    "NYCW": "New York City and Westchester",
    "NYLI": "Long Island",
    "NYUP": "upstate New York",
    "RFCE": "the Mid-Atlantic",
    "RFCM": "Michigan",
    "RFCW": "Chicago and the Ohio Valley",
    "RMPA": "the Rockies",
    "SPNO": "Kansas and western Missouri",
    "SPSO": "the southern Plains",
    "SRMV": "the lower Mississippi Valley",
    "SRMW": "Illinois and eastern Missouri",
    "SRSO": "Georgia and Alabama",
    "SRTV": "the Tennessee Valley",
    "SRVC": "Virginia and the Carolinas",
}


def main():
    sheet = openpyxl.load_workbook(RAW / "egrid2023.xlsx", read_only=True)["SRL23"].iter_rows(values_only=True)
    next(sheet)  # the long names, then the short ones
    head = next(sheet)
    rows = {r["SUBRGN"]: r for r in (dict(zip(head, row)) for row in sheet)}
    codes, polys = [], []
    for r in shapefile.Reader(str(RAW / "subregions.zip")).shapeRecords():
        if (key := r.record["Subregion"]) not in PLACES:
            continue
        made = {fuel: round(rows[key][column], 3) for fuel, column in FUELS.items()}
        land = shapely.set_precision(shapely.make_valid(shape(r.shape)).simplify(SIMPLIFY), 1 / SCALE)
        for piece in shapely.get_parts(land):
            if piece.geom_type == "Polygon" and piece.area > 0.001:
                polys.append([len(codes), *map(steps, (piece.exterior, *piece.interiors))])
        codes.append([key, PLACES[key], made])
    assert len(codes) == len(PLACES)
    OUT.write_text(json.dumps({"year": YEAR, "scale": SCALE, "codes": codes, "polys": polys}, separators=(",", ":")))
    print(f"{len(codes)} parts of the grid, {OUT.stat().st_size / 1e6:.1f} MB")


def steps(ring) -> list[int]:
    """A border as whole number steps from each corner to the next, the way rules.Areas reads it."""
    xy = np.rint(np.asarray(ring.coords[:-1]) * SCALE).astype(int)
    return np.diff(xy, axis=0, prepend=[[0, 0]]).ravel().tolist()


if __name__ == "__main__":
    main()
