"""Downloads what scripts/build_land.py and scripts/build_buildings.py read, for the lower 48. About 15 GB on disk
when done, in data/raw/land.

  cover   ESA WorldCover 2021, read at 40 m from its built in overviews    (CC BY 4.0)
  height  Terrain Tiles on AWS, zoom 10, whole meters
  use     Overture Maps land use and airports over about 15 hectares       (ODbL)
  buildings  the box around every Overture building over about 5,000 square meters  (ODbL)
  outlines   the walls, height, name and use of every Overture building over about 50,000 square feet  (ODbL)
  addresses  the street addresses within about 60 m of one of those, so run it after buildings
  streets    the named streets around the buildings in data/buildings.db, so run it after build_buildings.py (ODbL)

Usage (from the repo root):  python scripts/data/fetch_land.py            all of them
                             python scripts/data/fetch_land.py cover      just one
"""

from __future__ import annotations

import io
import json
import math
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "raw" / "land"
COVER = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N{lat}W{lon:03d}_Map.tif"
HEIGHT = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
OVERTURE = "overturemaps-us-west-2/release/2026-12-16.0"
ZOOM = 10


def fetch_cover():
    import rasterio
    from rasterio.env import Env

    (OUT / "wc").mkdir(parents=True, exist_ok=True)

    def tile(spot):
        lat, lon = spot
        out = OUT / "wc" / f"N{lat}W{-lon:03d}.npy"
        if out.exists():
            return "had"
        for attempt in range(4):
            try:
                with (
                    Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4"),
                    rasterio.open("/vsicurl/" + COVER.format(lat=lat, lon=-lon)) as r,
                ):
                    np.save(out, r.read(1, out_shape=(9000, 9000)))
                return "new"
            except rasterio.errors.RasterioIOError as e:
                if "404" in str(e) or "does not exist" in str(e):
                    return "sea"  # no tile there, it's all ocean
                time.sleep(1 + attempt)
        return "failed"

    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(tile, [(lat, lon) for lat in range(24, 50, 3) for lon in range(-126, -63, 3)]))
    print("cover:", {k: got.count(k) for k in sorted(set(got))})


def fetch_height():
    import requests
    from PIL import Image
    from shapely.geometry import box, shape
    from shapely.ops import unary_union
    from shapely.prepared import prep

    (OUT / "el").mkdir(parents=True, exist_ok=True)
    n = 2**ZOOM
    lon_of = lambda x: x / n * 360 - 180
    lat_of = lambda y: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    col = lambda lon: int((lon + 180) / 360 * n)
    row = lambda lat: int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    x0, x1, y0, y1 = col(-125), col(-66.7), row(49.6), row(24.3)
    states = json.loads((ROOT / "data" / "app" / "states.json").read_text())["features"]
    land = prep(unary_union([shape(f["geometry"]).buffer(0.05) for f in states]))
    tiles = [
        (x, y)
        for y in range(y0, y1 + 1)
        for x in range(x0, x1 + 1)
        if land.intersects(box(lon_of(x), lat_of(y + 1), lon_of(x + 1), lat_of(y)))
    ]
    grid = np.full(((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256), -9999, np.int16)
    mine, failed = threading.local(), []

    def get(tile):
        x, y = tile
        if not hasattr(mine, "web"):
            mine.web = requests.Session()
        for attempt in range(4):
            try:
                r = mine.web.get(HEIGHT.format(z=ZOOM, x=x, y=y), timeout=20)
                r.raise_for_status()
                a = np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB")).astype(np.int32)
                grid[(y - y0) * 256 : (y - y0 + 1) * 256, (x - x0) * 256 : (x - x0 + 1) * 256] = np.round(
                    a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
                )
                return
            except (requests.RequestException, OSError):
                time.sleep(0.5 * (attempt + 1))
        failed.append(tile)

    with ThreadPoolExecutor(48) as pool:
        list(pool.map(get, tiles))
    np.save(OUT / "el" / "z10.npy", grid)
    (OUT / "el" / "z10.json").write_text(json.dumps({"x0": x0, "y0": y0, "z": ZOOM}))
    print(f"height: {len(tiles)} tiles, {len(failed)} failed")


def fetch_use():
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    import pyarrow.fs as fs
    import pyarrow.parquet as pq

    (OUT / "ov").mkdir(parents=True, exist_ok=True)
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", proxy_options=os.environ.get("HTTPS_PROXY"))
    edge = lambda name: pc.field("bbox", name)
    here = (edge("xmin") > -125) & (edge("xmax") < -66.5) & (edge("ymin") > 24.3) & (edge("ymax") < 49.5)
    big = ((edge("xmax") - edge("xmin")) * (edge("ymax") - edge("ymin"))) > 1.5e-5
    kinds = [
        "protected",
        "military",
        "park",
        "golf",
        "cemetery",
        "recreation",
        "education",
        "residential",
        "transportation",
        "aboriginal_land",
        "medical",
        "entertainment",
        "religious",
        "resource_extraction",
        "landfill",
        "campground",
    ]
    works = ["industrial", "works", "warehouse"]
    for name, theme, keep in (
        ("use", "land_use", pc.field("subtype").isin(kinds) | pc.field("class").isin(works)),
        ("air", "infrastructure", pc.field("subtype") == "airport"),
    ):
        rows = ds.dataset(f"{OVERTURE}/theme=base/type={theme}/", filesystem=s3).to_table(
            columns=["subtype", "class", "geometry"], filter=here & big & keep
        )
        pq.write_table(rows, OUT / "ov" / f"{name}.parquet")
        print(f"{name}: {rows.num_rows} areas")


def overture(theme: str, kind: str, keep=None):
    """Everything of one kind in the lower 48, as pieces that can be read side by side."""
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    import pyarrow.fs as fs

    (OUT / "ov").mkdir(parents=True, exist_ok=True)
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", proxy_options=os.environ.get("HTTPS_PROXY"))
    edge = lambda name: pc.field("bbox", name)
    here = (edge("xmin") > -125) & (edge("xmax") < -66.5) & (edge("ymin") > 24.3) & (edge("ymax") < 49.5)
    here = here if keep is None else here & keep
    files = ds.dataset(f"{OVERTURE}/theme={theme}/type={kind}/", filesystem=s3).get_fragments(filter=here)
    with ThreadPoolExecutor(12) as pool:
        groups = [g for f in pool.map(lambda f: f.split_by_row_group(filter=here), files) for g in f]

    def read(group, columns):
        for attempt in range(4):
            try:
                return group.to_table(columns=columns, filter=here)
            except OSError:
                time.sleep(1 + attempt)
        raise SystemExit("Overture stopped answering. Run this step again.")

    return groups, read


def big_buildings():
    """Buildings whose box is over about 5,000 square meters."""
    import pyarrow.compute as pc

    edge = lambda name: pc.field("bbox", name)
    return overture("buildings", "building", (edge("xmax") - edge("xmin")) * (edge("ymax") - edge("ymin")) > 5e-7)


def fetch_buildings():
    """The box around every big building, to tell which open land has been built on."""
    import pyarrow.compute as pc

    edges = {k: pc.field("bbox", k) for k in ("xmin", "ymin", "xmax", "ymax")}
    groups, read = big_buildings()
    with ThreadPoolExecutor(12) as pool:
        tables = pool.map(lambda g: read(g, edges), groups)
        boxes = np.concatenate([np.stack([t[k].to_numpy() for k in edges], 1).astype("f4") for t in tables])
    np.save(OUT / "ov" / "buildings.npy", boxes)
    print(f"buildings: {len(boxes)} big ones")


def fetch_outlines():
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    columns = {k: pc.field(k) for k in ("id", "geometry", "subtype", "class", "height", "num_floors")}
    columns["name"] = pc.field("names", "primary")
    groups, read = big_buildings()
    with ThreadPoolExecutor(12) as pool:
        rows = pa.concat_tables(pool.map(lambda g: read(g, columns), groups))
    pq.write_table(rows, OUT / "ov" / "outlines.parquet")
    print(f"outlines: {rows.num_rows} buildings")


def fetch_addresses():
    """There are over 100 million addresses, so only the ones in a small square that a big building touches stay."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    step, wide = 0.0006, 1_000_003
    square = lambda x, y: (x // step).astype(np.int64) * wide + (y // step).astype(np.int64)
    near = set()
    for x0, y0, x1, y1 in np.load(OUT / "ov" / "buildings.npy").astype(float):
        for i in range(int((x0 - step) // step), int((x1 + step) // step) + 1):
            for j in range(int((y0 - step) // step), int((y1 + step) // step) + 1):
                near.add(i * wide + j)
    near = np.sort(np.fromiter(near, np.int64))
    columns = {"x": pc.field("bbox", "xmin"), "y": pc.field("bbox", "ymin"), "levels": pc.field("address_levels")}
    columns |= {k: pc.field(k) for k in ("number", "street", "postcode")}
    groups, read = overture("addresses", "address", pc.field("country") == "US")

    def close(group):
        t = read(group, columns)
        spot = square(t["x"].to_numpy().astype(float), t["y"].to_numpy().astype(float))
        return t.filter(pa.array(near[np.searchsorted(near, spot).clip(0, len(near) - 1)] == spot))

    with ThreadPoolExecutor(6) as pool:
        rows = pa.concat_tables(pool.map(close, groups))
    pq.write_table(rows, OUT / "ov" / "addresses.parquet")
    print(f"addresses: {rows.num_rows} beside a big building")


ROADS = ["motorway", "trunk", "primary", "secondary", "tertiary", "residential", "unclassified", "living_street"]


def fetch_streets():
    """The named streets within about 300 m of a building in data/buildings.db."""
    import sqlite3

    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    import shapely

    step, wide = 0.003, 1_000_003
    square = lambda x, y: np.floor(x / step).astype(np.int64) * wide + np.floor(y / step).astype(np.int64)
    spots = sqlite3.connect(ROOT / "data" / "buildings.db").execute("select lon, lat from buildings").fetchall()
    lon, lat = np.array(spots).T
    near = np.unique(np.concatenate([square(lon + i * step, lat + j * step) for i in (-1, 0, 1) for j in (-1, 0, 1)]))
    columns = {"class": pc.field("class"), "name": pc.field("names", "primary"), "geometry": pc.field("geometry")}
    keep = (pc.field("subtype") == "road") & pc.field("class").isin(ROADS)
    groups, read = overture("transportation", "segment", keep)
    print(f"streets: {len(groups)} pieces to read", flush=True)

    def close(group):
        t = read(group, columns)
        t = t.filter(pc.is_valid(t["name"]))
        xy, of = shapely.get_coordinates(
            shapely.from_wkb(t["geometry"].to_numpy(zero_copy_only=False)), return_index=True
        )
        spot = square(xy[:, 0], xy[:, 1])
        hit = near[np.searchsorted(near, spot).clip(0, len(near) - 1)] == spot
        return t.take(pa.array(np.unique(of[hit])))

    with ThreadPoolExecutor(6) as pool:
        rows = pa.concat_tables(pool.map(close, groups))
    pq.write_table(rows, OUT / "ov" / "streets.parquet")
    print(f"streets: {rows.num_rows} pieces near a building")


STEPS = {
    "cover": fetch_cover,
    "height": fetch_height,
    "use": fetch_use,
    "buildings": fetch_buildings,
    "outlines": fetch_outlines,
    "addresses": fetch_addresses,
    "streets": fetch_streets,
}
if __name__ == "__main__":
    for step in sys.argv[1:] or STEPS:
        STEPS[step]()
