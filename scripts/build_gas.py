"""Builds data/app/gas.json: natural gas transmission pipelines and who runs them.

Source (made by `python3 scripts/data/fetch.py gas`): data/raw/gas/pipelines.geojson, EIA's map
of interstate and intrastate natural gas pipelines as hosted by USDOT (2020 vintage). These are
the big transmission lines, not the local gas company's distribution mains, so a site far from
one can still have gas service. HIFLD's gas utility territories, compressor stations and hubs
are not on a server this Mac can reach (see MANIFEST), so they are not here.

Lines with the same type and operator are merged, simplified to about 50 m and stored the way
scripts/build_rail.py stores rail: pieces of at most 64 points as 1e-4 degree integers, one
long delta chain, with `runs` saying how many pieces each group has.

Usage (from the repo root):  python scripts/build_gas.py
"""

import json, re
from collections import defaultdict
from pathlib import Path

from shapely.geometry import box, shape
from shapely.ops import linemerge

from build_rail import pieces, zorder

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "raw" / "gas" / "pipelines.geojson"
OUT = ROOT / "data" / "app" / "gas.json"

KINDS = {"Interstate": "interstate pipeline", "Intrastate": "intrastate pipeline", "Gathering": "gathering line"}
SIMPLIFY = 0.0005  # degrees, about 50 m
LOWER48 = box(-125, 24, -66.5, 49.5)


def operator(name):
    """EIA's short names in plain words: 'Algonquin Gas Trans Co' -> 'Algonquin Gas Transmission Co'."""
    n = " ".join((name or "").split())
    for short, full in (
        (r"\bTrans\b", "Transmission"),
        (r"\bPL\b", "Pipeline"),
        (r"\bNat\b", "Natural"),
        (r"\bSys\b", "System"),
    ):
        n = re.sub(short, full, n)
    return n or "Operator not listed"


def main():
    groups = defaultdict(list)
    for f in json.loads(SRC.read_text())["features"]:
        if not f.get("geometry"):
            continue
        g = shape(f["geometry"])
        if not g.intersects(LOWER48):
            continue
        p = f["properties"]
        groups[(p.get("typepipe") or "Interstate", operator(p.get("operator")))].append(g)

    names, idx = [], {}

    def name_id(n):
        if n not in idx:
            idx[n] = len(names)
            names.append(n)
        return idx[n]

    out_groups, runs, chain = [], [], []
    px = py = 0
    for (kind, op), geoms in sorted(groups.items()):
        flat = []
        for g in geoms:
            flat += list(g.geoms) if hasattr(g, "geoms") else [g]
        merged = linemerge(flat) if len(flat) > 1 else flat[0]
        parts = list(merged.geoms) if hasattr(merged, "geoms") else [merged]
        parts = [g.simplify(SIMPLIFY, preserve_topology=False) for g in parts]
        parts.sort(key=lambda g: zorder(*g.coords[0]))
        n = 0
        for g in parts:
            for chunk in pieces(g.coords):
                d = []
                for x, y in chunk:
                    ix, iy = round(x * 1e4), round(y * 1e4)
                    if len(d) and ix == px and iy == py:
                        continue
                    d += [ix - px, iy - py]
                    px, py = ix, iy
                if len(d) >= 4:
                    chain.append(d)
                    n += 1
                elif d:  # a one point piece: step back so the next piece starts from the right place
                    px, py = px - d[0], py - d[1]
        if n:
            out_groups.append([kind, name_id(op)])
            runs.append(n)

    out = {
        "source": "EIA natural gas interstate and intrastate pipelines, as hosted by USDOT",
        "asOf": "2020",
        "url": "https://www.eia.gov/naturalgas/data.php",
        "kinds": KINDS,
        "names": names,
        "groups": out_groups,  # [type, operator index]
        "runs": runs,
        "c": chain,
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    print(
        f"wrote {OUT.relative_to(ROOT)}: {len(chain):,} pieces in {len(runs):,} groups, {len(names)} operators, "
        f"{OUT.stat().st_size / 1e6:.1f} MB"
    )


if __name__ == "__main__":
    main()
