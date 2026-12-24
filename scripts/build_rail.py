"""Builds data/app/rail.json: freight rail lines and rail to truck terminals.

Sources (made by `python3 scripts/data/fetch.py rail intermodal`):
- data/raw/rail/rail_lines.geojson: BTS/FRA North American Rail Network, every rail segment
  with its owner and the railroads that have trackage rights over it
- data/raw/rail/intermodal_terminals.geojson: BTS Intermodal Freight Facilities, the terminals
  where containers and trailers move between trains and trucks

Kept: US track in service, by the NET code in FRA's data dictionary: M main line, I major
industrial lead, O minor industrial lead, S passing siding, Y yard. Dropped: out of service (X),
abandoned (A, R), trails on old rail beds (T), transit and tourist lines (Z) and ferries (F).

Segments with the same type, owner and rights (a "group") are merged, simplified to about 30 m
and cut into pieces of at most 64 points, so each piece has a tight bounding box for lookups.
Pieces are stored group by group as 1e-4 degree integers, delta encoded as one long chain: the
first point of each piece is relative to the last point of the piece before it, which keeps the
file small. `runs` says how many pieces each group has. The terminals also go to
data/clean/intermodal_terminals.csv.

Usage (from the repo root):  python scripts/build_rail.py
"""

import csv, json
from collections import defaultdict
from pathlib import Path

from shapely.geometry import shape
from shapely.ops import linemerge

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "rail"
OUT = ROOT / "data" / "app" / "rail.json"
CLEAN = ROOT / "data" / "clean" / "intermodal_terminals.csv"

KINDS = {"M": "main line", "I": "industrial lead", "O": "industrial spur", "S": "siding", "Y": "yard"}
SIMPLIFY = 0.0003  # degrees, about 30 m
PIECE = 64  # points per stored line


def owners(p):
    """The owner, then up to three other railroads with rights to run trains on the segment."""
    own = (p.get("RROWNER1") or "").strip()
    rights = [(p.get(f"TRKRGHTS{i}") or "").strip() for i in range(1, 10)]
    rights = [r for r in rights if r and r != own and r != "XXXX"]
    return ("" if own == "XXXX" else own), tuple(dict.fromkeys(rights))[:3]


def zorder(x, y):
    """Z-order key of a point, so nearby lines end up next to each other in the file."""
    ix, iy = int((x + 180) * 100), int((y + 90) * 100)
    key = 0
    for b in range(16):
        key |= ((ix >> b) & 1) << (2 * b) | ((iy >> b) & 1) << (2 * b + 1)
    return key


def pieces(coords):
    """Cuts a long line into pieces of PIECE points that share their end points."""
    coords = list(coords)
    for i in range(0, max(len(coords) - 1, 1), PIECE - 1):
        yield coords[i : i + PIECE]


def main():
    fc = json.loads((RAW / "rail_lines.geojson").read_text())
    groups = defaultdict(list)
    dropped = defaultdict(float)
    for f in fc["features"]:
        p = f["properties"]
        net = (p.get("NET") or "").strip()
        if p.get("COUNTRY") != "US" or not f.get("geometry"):
            continue
        if net not in KINDS:
            dropped[net] += p.get("MILES") or 0
            continue
        own, rights = owners(p)
        groups[(net, own, rights)].append(shape(f["geometry"]))

    names, idx = [], {}

    def name_id(code):
        if code not in idx:
            idx[code] = len(names)
            names.append(code)
        return idx[code]

    out_groups, runs, chain = [], [], []
    px = py = 0
    for (net, own, rights), geoms in sorted(groups.items()):
        merged = linemerge(geoms) if len(geoms) > 1 else geoms[0]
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
            out_groups.append([net, name_id(own), [name_id(r) for r in rights]])
            runs.append(n)

    t_rows = []
    for f in json.loads((RAW / "intermodal_terminals.geojson").read_text())["features"]:
        p = f["properties"]
        lon, lat = p.get("LON"), p.get("LAT")
        if (lon is None or lat is None) and f.get("geometry"):
            lon, lat = f["geometry"]["coordinates"][:2]
        if lon is None or lat is None:
            continue
        t_rows.append(
            {
                "name": (p.get("TERMINAL") or "").strip(),
                "city": (p.get("CITY") or "").strip().title(),
                "state": (p.get("STATE") or "").strip(),
                "railroad": (p.get("RAIL_CO") or "").strip(),
                "lon": round(float(lon), 5),
                "lat": round(float(lat), 5),
            }
        )
    t_rows.sort(key=lambda r: (r["state"], r["city"], r["name"]))
    with CLEAN.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(t_rows[0]))
        w.writeheader()
        w.writerows(t_rows)

    out = {
        "source": "BTS/FRA North American Rail Network Lines; BTS Intermodal Freight Facilities (rail TOFC/COFC)",
        "asOf": "October 2026",
        "kinds": KINDS,
        "names": names,
        # [type, owner, [railroads with trackage rights]], indexes into names
        "groups": out_groups,
        "runs": runs,
        "c": chain,
        "terminals": [
            [round(r["lon"] * 1e4), round(r["lat"] * 1e4), r["name"], r["city"], r["state"], r["railroad"]]
            for r in t_rows
        ],
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    print(
        f"wrote {OUT.relative_to(ROOT)}: {len(chain):,} pieces in {len(runs):,} groups from {sum(len(g) for g in groups.values()):,} segments, "
        f"{len(names)} railroads, {len(t_rows)} terminals, {OUT.stat().st_size / 1e6:.1f} MB"
    )
    print("dropped miles by type:", {k: round(v) for k, v in sorted(dropped.items())})
    print(f"wrote {CLEAN.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
