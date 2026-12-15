"""Builds public/data/parcels.json: industrial parcels where the county or state publishes them.

Sources (made by `python3 scripts/data/fetch.py parcels`):
- New Jersey: data/raw/parcels/nj_industrial.geojson, the NJ Office of GIS statewide parcel
  composite filtered to property tax class 4B (industrial), the whole state.
- Allegheny County (Pittsburgh): data/raw/parcels/allegheny_assessments.csv, the county's
  assessments with CLASSDESC INDUSTRIAL, placed with WPRDC's parcel centroids
  (allegheny_parcel_centroids.csv) by parcel id.

Each parcel becomes one point with its acreage, address, town and use. New Jersey's tax class
doesn't say the use, so those read "Industrial property"; Allegheny's say warehouse, light
manufacturing, vacant industrial land and so on. Assessed values are left out: the app screens
land, it doesn't price it. Points are 1e-5 degree integers in one delta chain, sorted so nearby
parcels sit next to each other.

Usage (from the repo root):  python/.venv/bin/python scripts/build_parcels.py
"""
import csv, json
from pathlib import Path

from shapely.geometry import shape

from build_brownfields import nice_name, zorder

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "parcels"
OUT = ROOT / "public" / "data" / "parcels.json"
SQFT_PER_ACRE = 43560


SUFFIXES = {"ST", "RD", "BLVD", "HWY", "PKWY", "DR", "LN", "CT", "PL", "TPKE", "CIR", "SQ", "TER", "XING", "PLZ", "EXPY", "FWY", "TRL", "WY"}


def street(number, name):
    """'3040 BIGELOW BLVD' -> '3040 Bigelow Blvd'."""
    number = str(number or "").strip()
    number = "" if number in ("0", "") else number
    words = nice_name(f"{number} {name or ''}".strip()).split()
    return " ".join(w.capitalize() if w.upper() in SUFFIXES else w for w in words)


def new_jersey():
    out = []
    for f in json.loads((RAW / "nj_industrial.geojson").read_text())["features"]:
        if not f.get("geometry"):
            continue
        pt = shape(f["geometry"]).representative_point()
        p = f["properties"]
        out.append({"lon": pt.x, "lat": pt.y, "acres": float(p.get("CALC_ACRE") or 0), "use": "Industrial property",
                    "address": street("", p.get("PROP_LOC")), "town": nice_name(p.get("MUN_NAME") or "").replace(" TWP", " Township"), "area": "New Jersey"})
    return out


def allegheny():
    where = {}
    with open(RAW / "allegheny_parcel_centroids.csv", newline="") as fh:
        for r in csv.DictReader(fh):
            try:
                where[r["PIN"]] = (float(r["LONG"]), float(r["LAT"]), r.get("MUNI_LABEL") or r.get("MUNI_NAME") or "")
            except ValueError:
                continue
    out, missing = [], 0
    with open(RAW / "allegheny_assessments.csv", newline="", encoding="utf-8", errors="replace") as fh:
        for r in csv.DictReader(fh):
            if r.get("CLASSDESC") != "INDUSTRIAL":
                continue
            loc = where.get(r["PARID"])
            if not loc:
                missing += 1
                continue
            lot = float(r.get("LOTAREA") or 0)
            out.append({"lon": loc[0], "lat": loc[1], "acres": lot / SQFT_PER_ACRE, "use": (r.get("USEDESC") or "Industrial").capitalize(),
                        "address": street(r.get("PROPERTYHOUSENUM"), r.get("PROPERTYADDRESS")), "town": loc[2], "area": "Allegheny County"})
    print(f"  Allegheny: {len(out):,} industrial parcels placed, {missing} without a centroid")
    return out


def main():
    rows = new_jersey() + allegheny()
    rows.sort(key=lambda r: zorder(r["lon"], r["lat"]))
    uses = sorted({r["use"] for r in rows})
    towns = sorted({r["town"] for r in rows})
    xy, px, py = [], 0, 0
    for r in rows:
        ix, iy = round(r["lon"] * 1e5), round(r["lat"] * 1e5)
        xy += [ix - px, iy - py]
        px, py = ix, iy
    out = {
        "source": "NJ Office of GIS parcel composite (tax class 4B); Allegheny County assessments and WPRDC parcel centroids",
        "asOf": "December 2026",
        # Where the file is complete: the app says "not published here" everywhere else.
        "covers": {"states": ["NJ"], "counties": ["Allegheny County, PA"]},
        "uses": uses,
        "towns": towns,
        "xy": xy,
        "acres": [round(r["acres"], 1) for r in rows],
        "use": [uses.index(r["use"]) for r in rows],
        "town": [towns.index(r["town"]) for r in rows],
        "address": [r["address"] for r in rows],
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    nj = sum(1 for r in rows if r["area"] == "New Jersey")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(rows):,} parcels ({nj:,} New Jersey, {len(rows) - nj:,} Allegheny), "
          f"{OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
