"""Builds public/data/water/<state>.json: which community water system serves each place.

Source: EPA Office of Research and Development, Community Water System Service Area Boundaries,
version 3 (made by `python3 scripts/data/fetch.py water`), layer CWS of
data/raw/water/pws_boundaries/3_0/Service_Areas_V_3_0.gpkg. About 25,000 boundaries come from the
water systems or states themselves ("System Sourced") and about 19,000 are modeled by EPA from
census places, parcels and other data ("Modeled"). The app says which kind it shows.

One file per state (lower 48 and DC), so the app only loads the state a site is in. Systems
filed under an EPA region instead of a state (mostly tribal systems) go to the state their center
falls in. Polygons are simplified to about 100 m (service area edges are rougher than that, most of
all the modeled ones) and stored as 1e-4 degree integers, delta encoded.

Usage (from the repo root):  python/.venv/bin/python scripts/build_water.py
"""
import json, re
from collections import defaultdict
from pathlib import Path

import pyogrio
from shapely.geometry import shape
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "raw" / "water" / "pws_boundaries" / "3_0" / "Service_Areas_V_3_0.gpkg"
OUT = ROOT / "public" / "data" / "water"
TOL = 0.001
SMALL_WORDS = {"of", "and", "the", "for", "at", "in", "on"}


def nice_name(name):
    """ALBERT CITY MUNI WATER SUPPLY -> Albert City Muni Water Supply, keeping MWD, PUD and the like."""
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


def encode_ring(coords):
    out, px, py = [], 0, 0
    for x, y in coords:
        ix, iy = round(x * 1e4), round(y * 1e4)
        if out and ix == px and iy == py:
            continue
        out += [ix - px, iy - py]
        px, py = ix, iy
    return out


def main():
    states_fc = json.loads((ROOT / "public" / "data" / "states.json").read_text())["features"]
    state_geoms = [shape(f["geometry"]) for f in states_fc]
    state_codes = [f["properties"].get("abbr") or f["properties"].get("state") or f["properties"].get("code") for f in states_fc]
    lower48 = set(state_codes)
    tree = STRtree(state_geoms)

    df = pyogrio.read_dataframe(SRC, layer="CWS", columns=["PWSID", "PWS_Name", "Primacy_Agency", "Population_Served_Count", "Symbology_Field"])
    by_state = defaultdict(lambda: {"systems": [], "polys": []})
    skipped = 0
    for r in df.itertuples():
        g = r.geometry
        if g is None or g.is_empty:
            continue
        st = str(r.Primacy_Agency or "")
        if st not in lower48:
            c = g.representative_point()
            hits = [state_codes[i] for i in tree.query(c) if state_geoms[i].contains(c)]
            if not hits:
                skipped += 1  # Alaska, Hawaii, territories
                continue
            st = hits[0]
        g = g.simplify(TOL, preserve_topology=True)
        if g.is_empty:
            continue
        f = by_state[st]
        si = len(f["systems"])
        pop = int(r.Population_Served_Count) if r.Population_Served_Count == r.Population_Served_Count else 0
        f["systems"].append([r.PWSID, nice_name(r.PWS_Name), pop, 1 if str(r.Symbology_Field).lower().startswith("model") else 0])
        for part in getattr(g, "geoms", [g]):
            if part.geom_type != "Polygon":
                continue
            rings = [encode_ring(part.exterior.coords)] + [encode_ring(h.coords) for h in part.interiors]
            rings = [x for x in rings if len(x) >= 6]
            if rings:
                f["polys"].append([si] + rings)

    OUT.mkdir(parents=True, exist_ok=True)
    index = {}
    for st, f in sorted(by_state.items()):
        out = {"state": st, "source": "EPA Community Water System Service Area Boundaries, version 3", "asOf": "March 2026",
               "url": "https://www.epa.gov/ground-water-and-drinking-water/community-water-system-service-area-boundaries",
               "scale": 1e4, "systems": f["systems"], "polys": f["polys"]}
        path = OUT / f"{st}.json"
        path.write_text(json.dumps(out, separators=(",", ":")))
        index[st] = len(f["systems"])
    (OUT / "index.json").write_text(json.dumps({"states": index}, indent=1))
    total = sum(p.stat().st_size for p in OUT.glob("*.json")) / 1e6
    print(f"wrote {len(index)} state files, {sum(index.values()):,} systems, {total:.1f} MB; skipped {skipped} outside the lower 48")


if __name__ == "__main__":
    main()
