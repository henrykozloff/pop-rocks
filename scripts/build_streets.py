"""Builds data/app/streets.npz: the named streets around every building in data/buildings.db, for the map up close and
the ground under the blueprint. A building with no address or name also gets the closest street to be called by. Reads data/raw/land/ov/streets.parquet, which `python scripts/data/fetch_land.py
streets` downloads from Overture Maps.

Pieces of one street that touch are joined, cut to within about 5 m of the real line, and stored as whole steps of a
hundred thousandth of a degree, about a meter. poprocks/streets.py reads it.

Usage (from the repo root):  python scripts/build_streets.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import shapely
from sqlalchemy import bindparam, select, update

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks.around import M_PER_DEG  # noqa: E402
from poprocks.buildings import Buildings, buildings, unpack  # noqa: E402
from poprocks.atlas import miles_between  # noqa: E402
from poprocks.scout import compass  # noqa: E402
from poprocks.streets import FILE, KINDS, STEP  # noqa: E402

CELL = 0.05  # degrees: only pieces in the same square are joined, so none of them grows across a county
KIND = {
    "motorway": "freeway",
    "trunk": "main",
    "primary": "main",
    "secondary": "main",
    "tertiary": "street",
}


def beside(geo: np.ndarray) -> np.ndarray:
    """Which pieces run along a building, give or take its parking lot. Side streets further off would only add noise."""
    b = Buildings()
    squash = np.cos(np.radians(39))  # near enough for picking neighbors
    flat = lambda g: shapely.transform(g, lambda p: p * (squash, 1))
    half = np.sqrt(b.sqft / 10.7639) / 2
    reach = shapely.buffer(shapely.points(b.lon * squash, b.lat), (half * 1.3 + 90) / M_PER_DEG, quad_segs=2)
    found = np.zeros(len(geo), bool)
    found[np.unique(shapely.STRtree(reach).query(flat(geo), predicate="intersects")[0])] = True
    return found


def call(geo: np.ndarray, names: np.ndarray) -> int:
    """Notes how to find every building that has no address and no name: the street it stands on, or how far it is from
    the closest one, as in "0.4 miles north of Augusta Road"."""
    b = Buildings()
    with b.engine.begin() as conn:
        c = buildings.c
        rows = conn.execute(select(buildings).where(c.address == "", c.name == "")).mappings().all()
        walls = []
        for r in rows:
            xy = unpack(r["shape"]) / M_PER_DEG
            squash = np.cos(np.radians(r["lat"]))
            walls.append(shapely.Polygon(xy * (1 / squash, -1) + (r["lon"], r["lat"])))
        which, street = shapely.STRtree(geo).query_nearest(walls, max_distance=5000 / M_PER_DEG, all_matches=False)
        told = []
        for w, s in zip(which, street):
            r, line = rows[w], geo[s]
            spot = shapely.get_point(shapely.shortest_line(line, walls[w]), 0)
            mi = float(miles_between(r["lon"], r["lat"], spot.x, spot.y))
            name = str(names[s])
            far = shapely.distance(line, walls[w]) * M_PER_DEG > 250
            told.append(
                (r["id"], f"{mi:.1f} miles {compass(spot.x, spot.y, r['lon'], r['lat'])} of {name}" if far else name)
            )
        conn.execute(update(buildings).values(street=None))
        conn.execute(
            update(buildings).where(c.id == bindparam("one")).values(street=bindparam("called")),
            [{"one": one, "called": s} for one, s in told],
        )
    return len(told)


def main():
    t = pq.read_table(ROOT / "data" / "raw" / "land" / "ov" / "streets.parquet")
    geo = shapely.from_wkb(t["geometry"].to_numpy(zero_copy_only=False))
    kind = np.array([KINDS.index(KIND.get(c, "small")) for c in t["class"].to_pylist()])
    keep = (kind < KINDS.index("small")) | beside(geo)
    geo, kind, t = geo[keep], kind[keep], t.filter(keep)
    names, name = np.unique(np.array(t["name"].to_pylist(), object).astype(str), return_inverse=True)
    local = kind > 0  # nobody's address is on a freeway
    print(f"{call(geo[local], names[name][local]):,} buildings called by their street")
    print(f"{len(geo):,} pieces of {len(names):,} street names")

    mid = shapely.get_coordinates(shapely.line_interpolate_point(geo, 0.5, normalized=True))
    cell = np.floor(mid / CELL).astype(np.int64)
    _, group = np.unique(np.column_stack([cell, kind, name]), axis=0, return_inverse=True)
    order = np.argsort(group.ravel(), kind="stable")
    first = order[np.r_[True, np.diff(group.ravel()[order]) > 0]]
    joined = shapely.line_merge(shapely.multilinestrings(geo[order], indices=group.ravel()[order]))
    parts, of = shapely.get_parts(shapely.simplify(joined, 5e-5), return_index=True)
    xy, line = shapely.get_coordinates(parts, return_index=True)
    points = np.round(xy / STEP).astype(np.int32)
    count = np.bincount(line)
    np.savez_compressed(
        FILE,
        steps=np.diff(points, axis=0, prepend=0).astype(np.int32),
        count=count.astype(np.uint16),
        name=name[first][of].astype(np.int32),
        kind=kind[first][of].astype(np.uint8),
        names=np.frombuffer("\n".join(names).encode(), np.uint8),
    )
    print(f"{len(count):,} streets, {len(points):,} corners, {FILE.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
