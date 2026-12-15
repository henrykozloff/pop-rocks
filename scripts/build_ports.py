"""Builds public/data/ports.json: the 150 principal US ports and the area each one covers.

Source (made by `python3 scripts/data/fetch.py ports`): data/raw/ports/principal_ports.geojson,
the U.S. Army Corps of Engineers Principal Ports layer. Each port is the statistical area the
Corps counts cargo in (often a whole harbor or a stretch of river), ranked by total tons of
cargo in calendar year 2023, with domestic and foreign tons and imports and exports.

Outlines are simplified to about 200 m and stored as rows of [port index, ring, ring, ...]
(outline then holes), each ring delta encoded as 1e-4 degree integers, the way
lib/polygons.ts reads them. The app measures how far a site is from the edge of each port area.

Usage (from the repo root):  python/.venv/bin/python scripts/build_ports.py
"""
import json
from pathlib import Path

from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "raw" / "ports" / "principal_ports.geojson"
OUT = ROOT / "public" / "data" / "ports.json"
SIMPLIFY = 0.002  # degrees, about 200 m


def port_name(name):
    """'South Louisiana, LA, Port of' or 'Pittsburgh, PA Port of' -> 'Port of South Louisiana, LA'."""
    name = " ".join((name or "").split())
    for tail in (", Port of", " Port of"):
        if name.endswith(tail):
            return "Port of " + name[: -len(tail)]
    return name


def ring(coords):
    d, px, py = [], 0, 0
    for x, y in coords:
        ix, iy = round(x * 1e4), round(y * 1e4)
        if d and ix == px and iy == py:
            continue
        d += [ix - px, iy - py]
        px, py = ix, iy
    return d


def main():
    ports, shapes = [], []
    for f in json.loads(SRC.read_text())["features"]:
        p = f["properties"]
        if not f.get("geometry"):
            continue
        i = len(ports)
        ports.append([int(p["RANK"]), port_name(p["PORTNAME"]), p["TYPE"], int(p["TOTAL"] or 0), int(p["FOREIGN_"] or 0),
                      int(p["IMPORTS"] or 0), int(p["EXPORTS"] or 0)])
        g = shape(f["geometry"]).buffer(0).simplify(SIMPLIFY, preserve_topology=True)
        for part in (g.geoms if hasattr(g, "geoms") else [g]):
            if part.is_empty or part.geom_type != "Polygon":
                continue
            rings = [ring(part.exterior.coords)] + [ring(h.coords) for h in part.interiors if h.length > SIMPLIFY * 10]
            if len(rings[0]) >= 8:
                shapes.append([i] + rings)
    out = {
        "source": "U.S. Army Corps of Engineers, Principal Ports of the United States",
        "url": "https://www.iwr.usace.army.mil/About/Technical-Centers/WCSC-Waterborne-Commerce-Statistics-Center/",
        "asOf": "2023",
        # [rank, name, type, total tons, foreign tons, import tons, export tons]
        "ports": ports,
        "shapes": shapes,
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    print(f"wrote {OUT.relative_to(ROOT)}: {len(ports)} ports, {len(shapes)} outlines, {OUT.stat().st_size / 1e3:.0f} KB")


if __name__ == "__main__":
    main()
