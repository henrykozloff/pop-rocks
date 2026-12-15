"""Builds public/data/brownfields.json and data/clean/epa_brownfields.csv.

Source: EPA brownfield properties (ACRES records in EPA's Facility Registry Service), made by
`python3 scripts/data/fetch.py brownfields` into data/raw/brownfields/acres.geojson. Each one is
a property that was assessed or cleaned up with an EPA brownfield grant.

Records are kept once per FRS registry id, inside the lower 48 states. The app file is compact:
names, cities and states as lists, and the points as one delta chain of 1e-5 degree integers,
sorted so nearby points sit next to each other.

Usage (from the repo root):  python3 scripts/build_brownfields.py
"""
import csv, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "raw" / "brownfields" / "acres.geojson"
OUT = ROOT / "public" / "data" / "brownfields.json"
CLEAN = ROOT / "data" / "clean" / "epa_brownfields.csv"
LOWER48 = (-125.0, 24.4, -66.8, 49.5)
SMALL_WORDS = {"of", "and", "the", "for", "at", "in", "on"}


def nice_name(name):
    """SEARS TIRE AND BATTERY LOT 5 -> Sears Tire and Battery Lot 5, keeping LLC, USA and the like."""
    out = []
    for i, w in enumerate(str(name or "").split()):
        letters = re.sub(r"[^A-Za-z]", "", w)
        if letters and len(letters) <= 4 and not re.search(r"[AEIOUY]", letters.upper()):
            out.append(w.upper())
        elif i and w.lower() in SMALL_WORDS:
            out.append(w.lower())
        else:
            out.append("-".join(p[:1].upper() + p[1:].lower() for p in w.split("-")))
    return " ".join(out)


def zorder(x, y):
    ix, iy = int((x + 180) * 100), int((y + 90) * 100)
    key = 0
    for b in range(16):
        key |= ((ix >> b) & 1) << (2 * b) | ((iy >> b) & 1) << (2 * b + 1)
    return key


def main():
    rows, seen = [], set()
    for f in json.loads(SRC.read_text())["features"]:
        p = f["properties"]
        rid = p.get("REGISTRY_ID")
        lat, lon = p.get("LATITUDE83"), p.get("LONGITUDE83")
        if not rid or rid in seen or lat is None or lon is None:
            continue
        if not (LOWER48[0] <= lon <= LOWER48[2] and LOWER48[1] <= lat <= LOWER48[3]):
            continue
        seen.add(rid)
        rows.append({"registry_id": rid, "acres_id": p.get("PGM_SYS_ID") or "", "name": nice_name(p.get("PRIMARY_NAME"))[:70],
                     "address": (p.get("LOCATION_ADDRESS") or "").strip(), "city": nice_name(p.get("CITY_NAME")),
                     "county": nice_name(p.get("COUNTY_NAME")), "state": p.get("STATE_CODE") or "", "zip": p.get("POSTAL_CODE") or "",
                     "lat": round(lat, 5), "lon": round(lon, 5)})
    rows.sort(key=lambda r: zorder(r["lon"], r["lat"]))

    with CLEAN.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    xy, px, py = [], 0, 0
    for r in rows:
        ix, iy = round(r["lon"] * 1e5), round(r["lat"] * 1e5)
        xy += [ix - px, iy - py]
        px, py = ix, iy
    out = {"source": "EPA brownfield properties (ACRES, Facility Registry Service)", "asOf": "December 2026",
           "xy": xy, "name": [r["name"] for r in rows], "city": [r["city"] for r in rows], "st": [r["state"] for r in rows]}
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    print(f"wrote {OUT.relative_to(ROOT)}: {len(rows):,} brownfields, {OUT.stat().st_size / 1e6:.1f} MB")
    print(f"wrote {CLEAN.relative_to(ROOT)} ({CLEAN.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
