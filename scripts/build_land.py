"""Finds real pieces of open, flat land next to the grid, for scripts/build_sites.py.

For every substation of 60 kV or more it looks two miles around for the biggest square of land
that is open (fields, grass, scrub or bare ground), nearly flat, and not a park, a base, a
neighborhood or an airport. Reads what scripts/data/fetch_land.py downloaded:
  land cover   ESA WorldCover 2021, at 40 m
  elevation    Terrain Tiles on AWS (USGS 3DEP in the US), zoom 10, about 120 m
  land use     Overture Maps, December 2026 (protected land, parks, homes, industrial areas)

It also shrinks the whole country to half mile cells, so the app can say something about the land
under any spot: how much is open, how steep it is, and whether it is protected or lived on.

Usage (from the repo root):  python scripts/build_land.py
  writes data/raw/land/pads.npz (for build_sites.py) and data/app/land.npz (for the app)
"""

from __future__ import annotations

import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LAND = ROOT / "data" / "raw" / "land"
APP = ROOT / "data" / "app"

TILE = 3  # WorldCover tiles are 3 degrees wide
PX = 9000  # pixels across a tile at 40 m
STEP = TILE / PX  # degrees per pixel
M_PER_DEG = 111_320.0
NORTH, SOUTH, WEST, EAST = 51, 24, -126, -66
MARGIN = 170  # pixels borrowed from the tiles next door, so edges aren't cut
REACH_M = 3200  # two miles
PADS_M = (1200, 800, 500)  # sides of the squares tried, largest first: 356, 158 and 62 acres
MIN_OPEN = 0.95
COARSE = 20  # pixels to a side of the app's coarse cells, about half a mile
MAX_SLOPE = 2.5  # percent
OPEN = (20, 30, 40, 60)  # scrub, grass, crops, bare ground
BLOCKED = {
    "protected",
    "military",
    "park",
    "golf",
    "cemetery",
    "recreation",
    "education",
    "residential",
    "aboriginal_land",
    "medical",
    "entertainment",
    "religious",
    "resource_extraction",
    "landfill",
    "campground",
    "airport",
    "transportation",
}


def tile_name(lat: int, lon: int) -> Path:
    return LAND / "wc" / f"N{lat}W{-lon:03d}.npy"


def mosaic(lat: int, lon: int) -> np.ndarray:
    """One tile plus a margin from its neighbors. Row 0 is the north edge."""
    n = PX + 2 * MARGIN
    out = np.zeros((n, n), np.uint8)
    for dlat in (1, 0, -1):
        for dlon in (-1, 0, 1):
            f = tile_name(lat + dlat * TILE, lon + dlon * TILE)
            if not f.exists():
                continue
            a = np.load(f, mmap_mode="r")
            r0, c0 = MARGIN - dlat * PX, MARGIN + dlon * PX
            rs, re = max(r0, 0), min(r0 + PX, n)
            cs, ce = max(c0, 0), min(c0 + PX, n)
            if rs < re and cs < ce:
                out[rs:re, cs:ce] = a[rs - r0 : re - r0, cs - c0 : ce - c0]
    return out


_USE = None


def polygons():
    """Overture polygons as two searchable sets: land that can't be built on, and industrial land."""
    global _USE
    if _USE is None:
        import pyarrow.parquet as pq
        import shapely

        blocked, industrial = [], []
        for name in ("use", "air"):
            t = pq.read_table(LAND / "ov" / f"{name}.parquet")
            geoms = shapely.from_wkb(t["geometry"].to_numpy(zero_copy_only=False))
            sub, cls = (t[k].to_numpy(zero_copy_only=False).astype(str) for k in ("subtype", "class"))
            poly = np.isin(shapely.get_type_id(geoms), (3, 6))
            blocked.append(geoms[poly & np.isin(sub, list(BLOCKED))])
            industrial.append(geoms[poly & np.isin(cls, ("industrial", "works", "warehouse"))])
        _USE = [shapely.STRtree(np.concatenate(g)) for g in (blocked, industrial)]
    return _USE


def land_use(lat: int, lon: int, shape, transform):
    """Two masks for one tile, from those polygons."""
    import shapely
    from rasterio.features import rasterize

    pad = MARGIN * STEP
    area = shapely.box(lon - pad, lat - pad, lon + TILE + pad, lat + TILE + pad)
    masks = []
    for tree in polygons():
        geoms = tree.geometries[tree.query(area, predicate="intersects")]
        masks.append(
            rasterize(geoms, shape, transform=transform, all_touched=True, dtype=np.uint8)
            if len(geoms)
            else np.zeros(shape, np.uint8)
        )
    return masks


def slope_grid():
    """Percent slope on the elevation tiles' own grid, plus how to look a point up in it."""
    meta = json.loads((LAND / "el" / "z10.json").read_text())
    return np.load(LAND / "el" / "z10.npy", mmap_mode="r"), meta


def merc(lat, lon, meta):
    n = 2 ** meta["z"] * 256
    x = (lon + 180) / 360 * n - meta["x0"] * 256
    r = np.radians(lat)
    y = (1 - np.arcsinh(np.tan(r)) / math.pi) / 2 * n - meta["y0"] * 256
    return y, x


def box_mean(a: np.ndarray, h: int, w: int) -> np.ndarray:
    """Mean of every h by w window, placed at the window's center."""
    s = np.zeros((a.shape[0] + 1, a.shape[1] + 1), np.float64)
    np.cumsum(np.cumsum(a, 0, dtype=np.float64), 1, out=s[1:, 1:])
    out = np.zeros(a.shape, np.float32)
    t = (s[h:, w:] - s[:-h, w:] - s[h:, :-w] + s[:-h, :-w]) / (h * w)
    r, c = h // 2, w // 2
    out[r : r + t.shape[0], c : c + t.shape[1]] = t
    return out


def work(args):
    lat, lon, subs = args
    from rasterio.transform import from_origin
    from scipy.ndimage import distance_transform_edt

    cover = mosaic(lat, lon)
    west, north = lon - MARGIN * STEP, lat + TILE + MARGIN * STEP
    transform = from_origin(west, north, STEP, STEP)
    blocked, industrial = land_use(lat, lon, cover.shape, transform)
    is_open = (np.isin(cover, OPEN) & (blocked == 0)).astype(np.uint8)

    mid = lat + TILE / 2
    my, mx = STEP * M_PER_DEG, STEP * M_PER_DEG * math.cos(math.radians(mid))

    # Slope, sampled onto the same pixels
    H, meta = slope_grid()
    rows = np.arange(cover.shape[0])
    cols = np.arange(cover.shape[1])
    lats, lons = north - (rows + 0.5) * STEP, west + (cols + 0.5) * STEP
    yi, _ = merc(lats, lons[0], meta)
    _, xi = merc(lats[0], lons, meta)
    y0, y1 = max(int(yi.min()) - 2, 0), min(int(yi.max()) + 3, H.shape[0])
    x0, x1 = max(int(xi.min()) - 2, 0), min(int(xi.max()) + 3, H.shape[1])
    h = np.asarray(H[y0:y1, x0:x1], np.float32)
    res = 40_075_017 / (2 ** meta["z"] * 256) * math.cos(math.radians(mid))
    gy, gx = np.gradient(h, res)
    slope = np.hypot(gx, gy) * 100
    slope[h < -400] = 99
    yy = np.clip(np.round(yi - y0).astype(int), 0, slope.shape[0] - 1)
    xx = np.clip(np.round(xi - x0).astype(int), 0, slope.shape[1] - 1)
    slope = slope[np.ix_(yy, xx)].astype(np.float32)

    # The coarse copy for the app. One byte a cell: open share in eighths, steepness in quarters, blocked or not
    k, inner = COARSE, np.s_[MARGIN : MARGIN + PX, MARGIN : MARGIN + PX]
    shrink = lambda a: a[inner].reshape(PX // k, k, PX // k, k).mean((1, 3), dtype=np.float32)
    open_share, steep_cell, block_share = shrink(np.isin(cover, OPEN)), shrink(np.minimum(slope, 20)), shrink(blocked)
    coarse = (
        np.minimum(open_share * 8, 7).astype(np.uint8)
        | (np.digitize(steep_cell, (2.5, 5, 10)).astype(np.uint8) << 3)
        | ((block_share > 0.5).astype(np.uint8) << 5)
        | ((shrink(cover == 80) > 0.5).astype(np.uint8) << 6)
    )

    # Distance to the nearest industrial land, on every fourth pixel to keep it light
    few = industrial[::4, ::4]
    ind_m = (
        distance_transform_edt(few == 0, sampling=(my * 4, mx * 4)).astype(np.float32)
        if few.any()
        else np.full(few.shape, 99_999, np.float32)
    )

    sizes = [(side, max(1, round(side / my)), max(1, round(side / mx))) for side in PADS_M]
    er, ec = sizes[0][1] // 2 + 1, sizes[0][2] // 2 + 1  # extra pixels so a pad at the edge of reach is whole
    rr, rc = int(REACH_M / my), int(REACH_M / mx)
    dy, dx = np.mgrid[-rr : rr + 1, -rc : rc + 1]
    dist = np.hypot(dy * my, dx * mx)

    out = []
    for i, slon, slat in subs:
        r, c = int((north - slat) / STEP), int((slon - west) / STEP)
        r0, r1, c0, c1 = r - rr - er, r + rr + er + 1, c - rc - ec, c + rc + ec + 1
        if r0 < 0 or c0 < 0 or r1 > cover.shape[0] or c1 > cover.shape[1]:
            continue
        o, sl = is_open[r0:r1, c0:c1], slope[r0:r1, c0:c1]
        ind = ind_m[
            np.ix_(
                (np.arange(r - rr, r + rr + 1) // 4).clip(0, ind_m.shape[0] - 1),
                (np.arange(c - rc, c + rc + 1) // 4).clip(0, ind_m.shape[1] - 1),
            )
        ]
        inner = np.s_[er:-er, ec:-ec]
        for side, ph, pw in sizes:
            share, steep = box_mean(o, ph, pw)[inner], box_mean(sl, ph, pw)[inner]
            # Open and flat, and clear of the substation itself and the lines that crowd in around it
            good = (share >= MIN_OPEN) & (steep <= MAX_SLOPE) & (dist <= REACH_M) & (dist >= side * 0.71 + 150)
            if not good.any():
                continue
            # Close to the wires, flat, and near land that is already industrial
            cost = np.where(good, dist + 350 * steep + 0.15 * np.minimum(ind, 8000), np.inf)
            k = np.unravel_index(int(cost.argmin()), cost.shape)
            pr, pc = r - rr + k[0], c - rc + k[1]
            kinds = np.bincount(cover[pr - 3 : pr + 4, pc - 3 : pc + 4].ravel(), minlength=100)
            out.append(
                (
                    i,
                    west + (pc + 0.5) * STEP,
                    north - (pr + 0.5) * STEP,
                    side,
                    float(share[k]),
                    float(steep[k]),
                    float(ind[k]),
                    int(kinds.argmax()),
                )
            )
            break
    return lat, lon, out, coarse


def main():
    s = json.loads((APP / "substations.json").read_text())
    xy = np.asarray(s["xy"], float).reshape(-1, 2) / 1e4
    kv, est = np.asarray(s["kv"], float), np.asarray(s["est"])
    keep = np.nonzero((kv >= 60) & (est == 0))[0]
    jobs: dict[tuple, list] = {}
    for i in keep:
        lon, lat = xy[i]
        jobs.setdefault((int(lat // TILE * TILE), int(lon // TILE * TILE)), []).append((int(i), lon, lat))
    tasks = [
        (lat, lon, subs)
        for (lat, lon), subs in sorted(jobs.items(), key=lambda j: -len(j[1]))
        if tile_name(lat, lon).exists()
    ]
    print(f"{len(keep)} substations in {len(tasks)} tiles", flush=True)
    per = PX // TILE // COARSE  # coarse cells to a degree
    coarse = np.zeros(((NORTH - SOUTH) * per, (EAST - WEST) * per), np.uint8)
    t, rows = time.time(), []
    with ProcessPoolExecutor(3, max_tasks_per_child=None) as pool:
        for n, (lat, lon, out, cells) in enumerate(pool.map(work, tasks)):
            rows += out
            r, c = (NORTH - TILE - lat) * per, (lon - WEST) * per
            coarse[r : r + cells.shape[0], c : c + cells.shape[1]] = cells
            if n % 10 == 0:
                print(f"  {n + 1}/{len(tasks)} tiles, {len(rows)} pads, {time.time() - t:.0f} s", flush=True)
    a = np.array(
        rows,
        dtype=[
            ("sub", int),
            ("lon", float),
            ("lat", float),
            ("side", int),
            ("open", float),
            ("slope", float),
            ("industrial_m", float),
            ("cover", int),
        ],
    )
    np.savez(LAND / "pads.npz", pads=a)
    np.savez_compressed(APP / "land.npz", cells=coarse, north=NORTH, west=WEST, per=per)
    print(f"{len(a)} pads: " + ", ".join(f"{(a['side'] == s).sum()} of {s} m" for s in PADS_M))


if __name__ == "__main__":
    main()
