"""Downloads what scripts/build_land.py reads, for the lower 48. About 14 GB on disk when done, in data/raw/land.

  cover   ESA WorldCover 2021, read at 40 m from its built in overviews    (CC BY 4.0)
  height  Terrain Tiles on AWS, zoom 10, whole meters
  use     Overture Maps land use and airports over about 15 hectares       (ODbL)
  buildings  the box around every Overture building over about 5,000 square meters  (ODbL)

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


def fetch_buildings():
    """The box around every building over about 5,000 square meters, to tell which open land has been built on."""
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    import pyarrow.fs as fs

    (OUT / "ov").mkdir(parents=True, exist_ok=True)
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", proxy_options=os.environ.get("HTTPS_PROXY"))
    edge = lambda name: pc.field("bbox", name)
    here = (edge("xmin") > -125) & (edge("xmax") < -66.5) & (edge("ymin") > 24.3) & (edge("ymax") < 49.5)
    big = ((edge("xmax") - edge("xmin")) * (edge("ymax") - edge("ymin"))) > 5e-7
    edges = {k: edge(k) for k in ("xmin", "ymin", "xmax", "ymax")}

    def read(group):
        for attempt in range(4):
            try:
                t = group.to_table(columns=edges, filter=here & big)
                return np.stack([t[k].to_numpy() for k in edges], 1).astype("f4")
            except OSError:
                time.sleep(1 + attempt)
        raise SystemExit("Overture stopped answering. Run this step again.")

    files = ds.dataset(f"{OVERTURE}/theme=buildings/type=building/", filesystem=s3).get_fragments(filter=here)
    with ThreadPoolExecutor(12) as pool:
        groups = [g for f in pool.map(lambda f: f.split_by_row_group(filter=here), files) for g in f]
        boxes = np.concatenate(list(pool.map(read, groups)))
    np.save(OUT / "ov" / "buildings.npy", boxes)
    print(f"buildings: {len(boxes)} big ones")


STEPS = {"cover": fetch_cover, "height": fetch_height, "use": fetch_use, "buildings": fetch_buildings}
if __name__ == "__main__":
    for step in sys.argv[1:] or STEPS:
        STEPS[step]()
