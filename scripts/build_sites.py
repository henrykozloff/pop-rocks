"""Builds data/sites.db: a national list of open land near the grid that could hold a factory.

Takes the pads scripts/build_land.py found next to substations, drops the ones somebody has built on
since the satellite passed, measures the rest the way the app does (power, price, workers, roads,
rail, the site model), and keeps the best of every neighborhood.

Usage (from the repo root):
    python scripts/build_sites.py              the whole list, which needs the satellite tiles
    python scripts/build_sites.py --again      only measures the sites on the list again, after a grid or zoning file changed
"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from build_land import LAND, M_PER_DEG, PX, STEP, TILE, merc, slope_grid, tile_name  # noqa: E402
from poprocks import db, ground, names, power, rules, scout  # noqa: E402
from poprocks.atlas import Atlas  # noqa: E402
from poprocks.model import SiteModel  # noqa: E402

M_PER_MI = 1609.34
APART_MI = 2.5  # one site to a neighborhood
KEEP = 9000
COVER = {20: "scrub", 30: "grassland", 40: "cropland", 60: "bare ground"}
# Typical asks the shortlist has to be good at: MW and square feet
TYPICAL = ((4, 400_000), (20, 1_000_000), (77, 2_000_000), (170, 4_000_000))

_atlas: Atlas | None = None


def _start():
    global _atlas
    _atlas = Atlas()


def _measure(p):
    lon, lat = p
    county = _atlas.county(lon, lat)
    if county is None:
        return None
    g = _atlas.grid_facts(lon, lat)
    slim = lambda s: s and {k: round(s[k], 2) for k in ("mi", "kv")}
    g = {
        "subs": {k: slim(s) for k, s in g["subs"].items()},
        "second": {k: slim(s) for k, s in g["second"].items()},
        "line220": slim(g["line220"]),
        "line345": slim(g["line345"]),
        "gen_mw": round(g["gen_mw"]),
        "spare": g["spare"] and {k: g["spare"][k] for k in ("mw", "utility")},
    }
    flood, zoning = rules.flood(lon, lat), rules.zoning(lon, lat, county[-2:])
    bad = lambda r: r["verdict"] if r["known"] and not r["good"] else None
    return (
        county,
        _atlas.place(lon, lat, county[-2:]),
        g,
        _atlas.features(lon, lat),
        _atlas.workers(lon, lat),
        bad(flood),
        bad(zoning),
    )


def built_on(rows: list[dict], boxes: np.ndarray) -> np.ndarray:
    """Which pads have a big building on them. The satellite picture is from 2021, and factories went up since."""
    from shapely import STRtree, box

    tree = STRtree(box(*boxes.T.astype(float)))
    half = np.array([r["side"] / 2 for r in rows]) / M_PER_DEG
    lon, lat = np.array([r["lon"] for r in rows]), np.array([r["lat"] for r in rows])
    hx = half / np.cos(np.radians(lat))
    hit = np.zeros(len(rows), bool)
    hit[np.unique(tree.query(box(lon - hx, lat - half, lon + hx, lat + half))[0])] = True
    return hit


def apart(rows: list[dict], order, miles: float, keep: int) -> list[dict]:
    """Goes down the list in order and skips anything too close to a site already kept."""
    cell, kept, taken = miles / 69, [], {}
    for i in order:
        r = rows[i]
        kx = np.cos(np.radians(r["lat"]))
        cx, cy = int(r["lon"] * kx // cell), int(r["lat"] // cell)
        near = [q for dx in (-1, 0, 1) for dy in (-1, 0, 1) for q in taken.get((cx + dx, cy + dy), ())]
        if any(np.hypot((q["lon"] - r["lon"]) * kx, q["lat"] - r["lat"]) < cell for q in near):
            continue
        taken.setdefault((cx, cy), []).append(r)
        kept.append(r)
        if len(kept) == keep:
            break
    return kept


def ground_reader():
    """Land cover and heights around a point, for poprocks/ground.py to pack."""
    H, meta = slope_grid()
    tiles = {}

    def cover_at(lats, lons):
        out = np.zeros((len(lats), len(lons)), np.uint8)
        for tlat in np.unique(lats // TILE * TILE).astype(int):
            for tlon in np.unique(lons // TILE * TILE).astype(int):
                f = tile_name(tlat, tlon)
                if not f.exists():
                    continue
                a = tiles.setdefault(f, np.load(f, mmap_mode="r"))
                iy, ix = np.nonzero(lats // TILE * TILE == tlat)[0], np.nonzero(lons // TILE * TILE == tlon)[0]
                r = ((tlat + TILE - lats[iy]) / STEP).astype(int).clip(0, PX - 1)
                c = ((lons[ix] - tlon) / STEP).astype(int).clip(0, PX - 1)
                out[np.ix_(iy, ix)] = a[r][:, c]
        return out

    def read(lon, lat):
        half = ground.SIZE_M / 2
        my, mx = M_PER_DEG, M_PER_DEG * np.cos(np.radians(lat))
        at = (np.arange(ground.CELLS) + 0.5) / ground.CELLS * 2 - 1
        cover = cover_at(lat - at * half / my, lon + at * half / mx)
        e = np.linspace(-1, 1, ground.HEIGHTS)
        y, _ = merc(lat - e * half / my, lon, meta)
        _, x = merc(lat, lon + e * half / mx, meta)
        return ground.pack(cover, H[y.astype(int)][:, x.astype(int)])

    return read


def measure(rows: list[dict]) -> list[dict]:
    """Adds what the app would say about each place, and drops the ones in a floodway."""
    with ProcessPoolExecutor(4, initializer=_start) as pool:
        found = list(pool.map(_measure, [(r["lon"], r["lat"]) for r in rows], chunksize=100))
    rows = [{**r, "found": f} for r, f in zip(rows, found) if f and f[5] != "Floodway"]
    record = SiteModel().percentile([r["found"][3] for r in rows])
    for r, pct in zip(rows, record):
        county, name, grid, f, people, flood, zoning = r.pop("found")
        r.update(
            name=name,
            county=names.county(county),
            people=people,
            flood=flood,
            zoning=zoning,
            state=county[-2:],
            grid=grid,
            record=int(pct),
            cents=round(f["price"], 2),
            highway_mi=round(f["hwy_mi"], 2),
            rail_mi=round(f["rail_mi"], 2),
        )
    return rows


def again():
    """The same sites, measured with today's files. The land under them only comes from the satellite tiles."""
    engine = db.open_db(db.SITES_DB, db.national)
    with engine.connect() as conn:
        old = [dict(r._mapping) for r in conn.execute(db.sites.select())]
    new = measure([dict(r) for r in old])
    changed = {k: sum(a[k] != b[k] for a, b in zip(old, new)) for k in old[0]} if len(old) == len(new) else {}
    save(new)
    print(f"{len(old)} sites, now {len(new)}. Changed: {changed}")


def save(rows: list[dict]):
    db.SITES_DB.unlink(missing_ok=True)
    engine = db.open_db(db.SITES_DB, db.national)
    with engine.begin() as conn:
        conn.execute(db.sites.insert(), sorted(rows, key=lambda r: r["id"]))


def main():
    pads = np.load(LAND / "pads.npz")["pads"]
    rows = [
        {
            "lon": float(p["lon"]),
            "lat": float(p["lat"]),
            "side": int(p["side"]),
            "slope": float(p["slope"]),
            "industrial_mi": float(p["industrial_m"]) / M_PER_MI,
            "cover": COVER.get(int(p["cover"]), "open land"),
        }
        for p in pads
    ]
    taken = built_on(rows, np.load(LAND / "ov" / "buildings.npy"))
    print(f"{len(rows)} pads, {taken.sum()} of them built on since")
    rows = [r for r, t in zip(rows, taken) if not t]
    # Substations sit in clusters, so many pads are the same field. Biggest and flattest first.
    rows = apart(rows, sorted(range(len(rows)), key=lambda i: (-rows[i]["side"], rows[i]["slope"])), 1.0, len(rows))
    t = time.time()
    print(f"{len(rows)} different places. Measuring each one...", flush=True)
    rows = measure(rows)
    print(f"  {time.time() - t:.0f} s", flush=True)
    for r in rows:
        r.update(
            acres=round(r.pop("side") ** 2 / 4046.86),
            slope=round(r["slope"], 2),
            industrial_mi=round(r["industrial_mi"], 2),
            lon=round(r["lon"], 5),
            lat=round(r["lat"], 5),
        )
        typical = [scout.score(r, mw, sqft) for mw, sqft in TYPICAL]
        r["rank"] = sum(s["score"] + 20 * power.RANK[s["answer"]["level"]] for s in typical)
    kept = apart(rows, sorted(range(len(rows)), key=lambda i: -rows[i]["rank"]), APART_MI, KEEP)
    read = ground_reader()
    for r in sorted(kept, key=lambda r: (r["lat"] // TILE, r["lon"] // TILE)):
        r.pop("rank")
        r["ground"] = read(r["lon"], r["lat"])
        r["id"] = db.site_id(r["lon"], r["lat"])
    save(kept)
    states = {}
    for r in kept:
        states[r["state"]] = states.get(r["state"], 0) + 1
    print(
        f"kept {len(kept)} sites in {len(states)} states, {db.SITES_DB.stat().st_size / 1e6:.0f} MB, {time.time() - t:.0f} s"
    )
    print(json.dumps(dict(sorted(states.items(), key=lambda s: -s[1]))))


if __name__ == "__main__":
    again() if "--again" in sys.argv else main()
