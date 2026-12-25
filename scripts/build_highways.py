"""Builds data/app/highways.json: every interstate, freeway and expressway in the lower 48.

Source (made by `python3 scripts/data/fetch.py ports`, which also fetches roads):
data/raw/highways/nhs_freeways.geojson, the FHWA National Highway System as published by BTS,
functional classes 1 (interstates) and 2 (other freeways and expressways).

This replaces the Natural Earth roads Pop Rocks used before: those were a world map at small
scale that mixed freeways with two lane highways. The site models measure "miles to the
nearest freeway" from this file, so retrain them after rebuilding it (training/train.py --all).

Segments with the same route name and class are merged, simplified to about 50 m and stored the
way scripts/build_rail.py stores rail: pieces of at most 64 points as 1e-4 degree integers in
one delta chain, with `runs` saying how many pieces each route has.

Usage (from the repo root):  python scripts/build_highways.py
"""

import json, re
from collections import defaultdict
from pathlib import Path

from shapely.geometry import shape
from shapely.ops import linemerge

from build_rail import pieces, zorder

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "raw" / "highways" / "nhs_freeways.geojson"
OUT = ROOT / "data" / "app" / "highways.json"
SIMPLIFY = 0.0005  # degrees, about 50 m
LOWER48 = (-125.0, 24.0, -66.5, 49.5)
FIPS = {
    1: "AL",
    4: "AZ",
    5: "AR",
    6: "CA",
    8: "CO",
    9: "CT",
    10: "DE",
    11: "DC",
    12: "FL",
    13: "GA",
    16: "ID",
    17: "IL",
    18: "IN",
    19: "IA",
    20: "KS",
    21: "KY",
    22: "LA",
    23: "ME",
    24: "MD",
    25: "MA",
    26: "MI",
    27: "MN",
    28: "MS",
    29: "MO",
    30: "MT",
    31: "NE",
    32: "NV",
    33: "NH",
    34: "NJ",
    35: "NM",
    36: "NY",
    37: "NC",
    38: "ND",
    39: "OH",
    40: "OK",
    41: "OR",
    42: "PA",
    44: "RI",
    45: "SC",
    46: "SD",
    47: "TN",
    48: "TX",
    49: "UT",
    50: "VT",
    51: "VA",
    53: "WA",
    54: "WV",
    55: "WI",
    56: "WY",
}
WORDS = {
    "Thwy": "Thruway",
    "Tpk": "Turnpike",
    "Tpke": "Turnpike",
    "Expy": "Expressway",
    "Exwy": "Expressway",
    "Pkwy": "Parkway",
    "Fwy": "Freeway",
    "Frwy": "Freeway",
    "Hwy": "Highway",
    "Blvd": "Boulevard",
    "Mem": "Memorial",
    "Byp": "Bypass",
    "Brg": "Bridge",
}


def route_name(p):
    """'I-90, New York State Thruway', 'US 101', 'TX 288' or the local name alone."""
    kind, num = (p.get("SIGNT1") or "").strip(), (p.get("SIGNN1") or "").strip().lstrip("0")
    local = " ".join(WORDS.get(w, w) for w in (p.get("LNAME") or "").split() if w != "Unknown")
    st = FIPS.get(int(p.get("STFIPS") or 0), "")
    sign = (
        {"I": f"I-{num}", "U": f"US {num}", "S": f"{st} {num}".strip(), "C": f"County Road {num}"}.get(kind, "")
        if num
        else ""
    )
    sign = re.sub(r"\s+", " ", sign)
    return ", ".join(x for x in (sign, local) if x) or "Unnamed freeway"


def main():
    groups = defaultdict(list)
    for f in json.loads(SRC.read_text())["features"]:
        if not f.get("geometry"):
            continue
        g = shape(f["geometry"])
        x0, y0, x1, y1 = g.bounds
        if x1 < LOWER48[0] or x0 > LOWER48[2] or y1 < LOWER48[1] or y0 > LOWER48[3]:
            continue
        p = f["properties"]
        name = route_name(p).replace("Ponoma", "Pomona")  # their typing mistake
        groups[(int(p.get("FCLASS") or 2), name)].append(g)

    names, idx = [], {}

    def name_id(n):
        if n not in idx:
            idx[n] = len(names)
            names.append(n)
        return idx[n]

    out_groups, runs, chain = [], [], []
    px = py = 0
    for (fclass, name), geoms in sorted(groups.items()):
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
            out_groups.append([fclass, name_id(name)])
            runs.append(n)

    out = {
        "source": "FHWA National Highway System (BTS), interstates and other freeways and expressways",
        "url": "https://geodata.bts.gov/datasets/usdot::national-highway-system-nhs/about",
        "asOf": "2025",
        "classes": {"1": "interstate", "2": "freeway or expressway"},
        "names": names,
        "groups": out_groups,  # [functional class, route name index]
        "runs": runs,
        "c": chain,
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    print(
        f"wrote {OUT.relative_to(ROOT)}: {len(chain):,} pieces on {len(runs):,} routes, {OUT.stat().st_size / 1e6:.1f} MB"
    )


if __name__ == "__main__":
    main()
