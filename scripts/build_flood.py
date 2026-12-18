"""Builds public/data/flood/<market>.json and index.json: FEMA 100 year flood zones.

Source: FEMA National Flood Hazard Layer, Flood Hazard Zones (layer 28 of FEMA's NFHL map
service), only the Special Flood Hazard Areas (SFHA_TF = 'T': zones A, AE, AH, AO, AR, A99, V
and VE), one file per preset market box (made by `python3 scripts/data/fetch.py flood`).

For each polygon the app keeps the zone and whether it is a floodway (ZONE_SUBTY says
"FLOODWAY"), the strictest part of the zone. Polygons are already simplified to about 20 m by
the download; they are stored as 1e-5 degree integers, delta encoded, like the zoning files.

Usage (from the repo root):  python/.venv/bin/python scripts/build_flood.py
"""
import json, re
from pathlib import Path

from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "flood"
OUT = ROOT / "public" / "data" / "flood"
SCALE = 1e5


def markets():
    """The map regions from lib/constants.ts, as (id, name, [west, south, east, north])."""
    text = (ROOT / "lib" / "constants.ts").read_text()
    return [(m.group(1), m.group(2), [float(x) for x in m.group(3).split(",")])
            for m in re.finditer(r'id: "(\w+)",\s*name: "([^"]+)".*?bounds: \[([^\]]+)\]', text, re.S)]


def encode_ring(coords):
    out, px, py = [], 0, 0
    for x, y in coords:
        ix, iy = round(x * SCALE), round(y * SCALE)
        if out and ix == px and iy == py:
            continue
        out += [ix - px, iy - py]
        px, py = ix, iy
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for key, name, box in markets():
        path = RAW / f"{key}.geojson"
        if not path.exists():
            print(f"{key}: no file, skipped (run fetch.py flood)")
            continue
        codes, ci, polys = [], {}, []
        for f in json.loads(path.read_text())["features"]:
            p, g = f["properties"], f.get("geometry")
            if not g:
                continue
            zone = (p.get("FLD_ZONE") or "").strip()
            floodway = 1 if "FLOODWAY" in (p.get("ZONE_SUBTY") or "").upper() else 0
            if (zone, floodway) not in ci:
                ci[(zone, floodway)] = len(codes)
                codes.append([zone, floodway])
            geom = shape(g)
            for part in getattr(geom, "geoms", [geom]):
                if part.geom_type != "Polygon":
                    continue
                rings = [encode_ring(part.exterior.coords)] + [encode_ring(h.coords) for h in part.interiors]
                rings = [r for r in rings if len(r) >= 6]
                if rings:
                    polys.append([ci[(zone, floodway)]] + rings)
        out = {"key": key, "name": name, "source": "FEMA National Flood Hazard Layer, 100 year flood zones",
               "url": "https://msc.fema.gov/portal/search", "asOf": "December 2026", "scale": SCALE, "codes": codes, "polys": polys}
        (OUT / f"{key}.json").write_text(json.dumps(out, separators=(",", ":")))
        size = (OUT / f"{key}.json").stat().st_size / 1e6
        print(f"{key}: {len(polys):,} polygons, zones {sorted(set(c[0] for c in codes))}, {size:.1f} MB")
        index.append({"key": key, "name": name, "bbox": box})
    (OUT / "index.json").write_text(json.dumps({"markets": index}, indent=1))
    print(f"index.json: {len(index)} markets")


if __name__ == "__main__":
    main()
