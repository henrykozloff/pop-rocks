"""Builds the training table for the Pop Rocks site model.

Positives, two sets that train two separate models:
- data centers: real sites from a public GitHub data center list, kept only where
  the coordinates are exact (not a city center)
- warehouses: Amazon fulfillment centers in the lower 48, from a public GitHub
  gist that geocoded Amazon's published addresses (about 2014). A site is kept
  only when its point falls in the state its address names.
Background: random land points. Most are 3 to 25 miles from a real site, so the
model learns what sets the chosen parcel apart from the land around it; the rest
are spread across the lower 48 states.

Usage:  python build_training.py            (downloads the list if needed)
        python build_training.py --refresh  (keeps the saved points in data/training_sites.csv
                                             and measures their features again, for when the
                                             map data changes)
"""
from __future__ import annotations

import json
import math
import random
import sys
import urllib.request
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

from poprocks import db
from poprocks.atlas import FEATURES, Atlas, States

HERE = Path(__file__).resolve().parent
APP_DATA = HERE.parent / "public" / "data"
RAW = HERE / "raw"
SOURCE_URL = "https://raw.githubusercontent.com/Ringmast4r/Global-Data-Center-Map/main/datacenters.geojson"
WAREHOUSE_URL = "https://gist.github.com/alexwoolford/13c12ab92d8d63cb225e"
WAREHOUSE_CSV = HERE / "data" / "amazon_fc_us.csv"   # code, address, sqft, lat, lon (pulled from the gist's map markers)
SEED = 7
STATE_ABBR = {"Alabama": "AL", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
    "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME",
    "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS",
    "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH",
    "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC", "North Dakota": "ND",
    "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI",
    "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT",
    "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI",
    "Wyoming": "WY"}

_atlas: Atlas | None = None


def _init():
    global _atlas
    _atlas = Atlas(APP_DATA)


def _feat(row):
    return _atlas.features(row[0], row[1])


def decimals(v: float) -> int:
    s = repr(float(v))
    return len(s.split(".")[1]) if "." in s else 0


def load_positives(states: States) -> pd.DataFrame:
    RAW.mkdir(exist_ok=True)
    path = RAW / "datacenters.geojson"
    if not path.exists():
        print("downloading", SOURCE_URL)
        urllib.request.urlretrieve(SOURCE_URL, path)
    feats = [f for f in json.loads(path.read_text())["features"]
             if f["properties"].get("country") in ("United States", "USA", "US")]
    # City-center geocodes repeat the same point many times and have few decimals.
    seen = Counter(tuple(round(v, 4) for v in f["geometry"]["coordinates"]) for f in feats)
    rows, cells = [], set()
    for f in feats:
        lon, lat = f["geometry"]["coordinates"][:2]
        if min(decimals(lon), decimals(lat)) < 5 or seen[(round(lon, 4), round(lat, 4))] > 2:
            continue
        cell = (round(lon / 0.004), round(lat / 0.004))  # one site per ~400 m
        if cell in cells:
            continue
        st = states.at(lon, lat)
        if not st:
            continue
        cells.add(cell)
        p = f["properties"]
        rows.append({"lon": lon, "lat": lat, "label": 1, "kind": "data center", "state": st,
                     "name": p.get("name") or "", "company": p.get("company") or ""})
    return pd.DataFrame(rows)


def load_warehouses(states: States) -> pd.DataFrame:
    if not WAREHOUSE_CSV.exists():
        print("missing", WAREHOUSE_CSV, "- see", WAREHOUSE_URL)
        return pd.DataFrame(columns=["lon", "lat", "label", "kind", "state", "name", "company"])
    rows, cells = [], set()
    for r in pd.read_csv(WAREHOUSE_CSV).itertuples():
        st = states.at(r.lon, r.lat)
        named = next((a for n, a in STATE_ABBR.items() if n in r.address), None)
        cell = (round(r.lon / 0.004), round(r.lat / 0.004))
        if not st or st != named or cell in cells:
            continue  # bad geocode or a repeat
        cells.add(cell)
        rows.append({"lon": r.lon, "lat": r.lat, "label": 1, "kind": "warehouse", "state": st,
                     "name": r.code, "company": "Amazon"})
    return pd.DataFrame(rows)


def sample_background(pos: pd.DataFrame, states: States, local_per_site=3, national_share=1.0) -> pd.DataFrame:
    rnd = random.Random(SEED)
    rows = []
    for r in pos.itertuples():
        made = 0
        while made < local_per_site:
            d = rnd.uniform(3, 25) / 69.0
            a = rnd.uniform(0, 2 * math.pi)
            lon = r.lon + d * math.cos(a) / math.cos(math.radians(r.lat))
            lat = r.lat + d * math.sin(a)
            st = states.at(lon, lat)
            if st:
                rows.append({"lon": lon, "lat": lat, "label": 0, "kind": "nearby land", "state": st, "name": "", "company": "",
                             "near": r.kind})
                made += 1
    target = int(len(pos) * national_share)
    while target:
        lon, lat = rnd.uniform(-124.7, -67), rnd.uniform(25, 49)
        st = states.at(lon, lat)
        if st:
            rows.append({"lon": lon, "lat": lat, "label": 0, "kind": "random land", "state": st, "name": "", "company": "",
                         "near": ""})
            target -= 1
    return pd.DataFrame(rows)


def main():
    if "--refresh" in sys.argv:
        df = pd.read_csv(HERE / "data" / "training_sites.csv", keep_default_na=False)
        df = df.drop(columns=[c for c in FEATURES if c in df])
        print(f"{len(df)} saved points; measuring features again...")
    else:
        states = States(APP_DATA)
        pos = load_positives(states)
        wh = load_warehouses(states)
        bg = sample_background(pd.concat([pos, wh], ignore_index=True), states, national_share=1.0)
        pos["near"], wh["near"] = "", ""
        df = pd.concat([pos, wh, bg], ignore_index=True)
        print(f"{len(pos)} data center sites, {len(wh)} warehouses, {len(bg)} background points; measuring features...")
    with Pool(initializer=_init) as pool:
        feats = pool.map(_feat, list(zip(df.lon, df.lat)), chunksize=64)
    df = pd.concat([df, pd.DataFrame(feats)[FEATURES]], axis=1)
    df["lon"], df["lat"] = df.lon.round(5), df.lat.round(5)
    db.save_sites(df)
    df.to_csv(HERE / "data" / "training_sites.csv", index=False)
    print(df.groupby("kind")[FEATURES].median().round(2).T)
    print("saved", len(df), "rows to", db.DEFAULT_URL if "POP_ROCKS_DB" not in __import__("os").environ else "POP_ROCKS_DB")


if __name__ == "__main__":
    sys.exit(main())
