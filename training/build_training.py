"""Builds the training table for the Pop Rocks site model.

Positives, three sets that train three separate models:
- data centers: real sites, kept only where the coordinates are exact (not a city center).
  Data centers (c) Ringmast4r - Global-Data-Center-Map, a credit that has to go wherever they are shown:
  https://github.com/Ringmast4r/Global-Data-Center-Map
- warehouses and depots: EPA Facility Registry sites with warehousing (NAICS 493) or
  trucking (NAICS 484) codes, the best free national list of real logistics sites
- factories: EPA Facility Registry sites with manufacturing codes (NAICS 31 to 33)
For the two EPA sets, at most PER_STATE sites are drawn from each state, so California
(a fifth of the list) or any one metro can't dominate: the models learn what a site looks
like nationally. Points that repeat (zip code or city center geocodes) are dropped.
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

import store as db

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from poprocks.atlas import FEATURES, Atlas, States

HERE = Path(__file__).resolve().parent
APP_DATA = HERE.parent / "data" / "app"
RAW = HERE / "raw"
SOURCE_URL = "https://raw.githubusercontent.com/Ringmast4r/Global-Data-Center-Map/main/datacenters.geojson"
FRS_CSV = HERE.parent / "data" / "clean" / "frs_industrial_facilities.csv"  # scripts/data/fetch.py frs
PER_STATE = 50
SEED = 7
STATE_ABBR = {
    "Alabama": "AL",
    "Arizona": "AZ",
    "Arkansas": "AR",
    "California": "CA",
    "Colorado": "CO",
    "Connecticut": "CT",
    "Delaware": "DE",
    "Florida": "FL",
    "Georgia": "GA",
    "Idaho": "ID",
    "Illinois": "IL",
    "Indiana": "IN",
    "Iowa": "IA",
    "Kansas": "KS",
    "Kentucky": "KY",
    "Louisiana": "LA",
    "Maine": "ME",
    "Maryland": "MD",
    "Massachusetts": "MA",
    "Michigan": "MI",
    "Minnesota": "MN",
    "Mississippi": "MS",
    "Missouri": "MO",
    "Montana": "MT",
    "Nebraska": "NE",
    "Nevada": "NV",
    "New Hampshire": "NH",
    "New Jersey": "NJ",
    "New Mexico": "NM",
    "New York": "NY",
    "North Carolina": "NC",
    "North Dakota": "ND",
    "Ohio": "OH",
    "Oklahoma": "OK",
    "Oregon": "OR",
    "Pennsylvania": "PA",
    "Rhode Island": "RI",
    "South Carolina": "SC",
    "South Dakota": "SD",
    "Tennessee": "TN",
    "Texas": "TX",
    "Utah": "UT",
    "Vermont": "VT",
    "Virginia": "VA",
    "Washington": "WA",
    "West Virginia": "WV",
    "Wisconsin": "WI",
    "Wyoming": "WY",
}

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
    feats = [
        f
        for f in json.loads(path.read_text())["features"]
        if f["properties"].get("country") in ("United States", "USA", "US")
    ]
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
        rows.append(
            {
                "lon": lon,
                "lat": lat,
                "label": 1,
                "kind": "data center",
                "state": st,
                "name": p.get("name") or "",
                "company": p.get("company") or "",
            }
        )
    return pd.DataFrame(rows)


def load_frs(states: States, kind: str) -> pd.DataFrame:
    """Warehouses and trucking depots, or factories, from EPA's Facility Registry."""
    if not FRS_CSV.exists():
        raise SystemExit(f"missing {FRS_CSV}. Run: python3 scripts/data/fetch.py frs")
    d = pd.read_csv(FRS_CSV, dtype=str, keep_default_na=False)
    d["lat"] = pd.to_numeric(d["LATITUDE83"], errors="coerce")
    d["lon"] = pd.to_numeric(d["LONGITUDE83"], errors="coerce")
    d = d.dropna(subset=["lat", "lon"])
    d = d[d.STATE_CODE.isin(STATE_ABBR.values())]
    codes = d["NAICS_CODES"].str.replace(" ", "").str.split(",")
    if kind == "warehouse":
        keep = codes.map(lambda cs: any(c[:3] in ("493", "484") for c in cs))
    else:
        keep = codes.map(
            lambda cs: any(c[:2] in ("31", "32", "33") for c in cs) and not any(c[:3] in ("493", "484") for c in cs)
        )
    d = d[keep]
    # Geocodes to a zip or city center repeat many times and carry few decimals.
    cell = d.lon.round(4).astype(str) + "," + d.lat.round(4).astype(str)
    d = d[cell.map(cell.value_counts()) <= 2]
    d = d[d.lon.map(decimals).clip(upper=d.lat.map(decimals)) >= 4]
    # Shuffle, then keep a few times PER_STATE candidates per state; the loop below keeps PER_STATE.
    d = d.sample(frac=1, random_state=SEED).groupby("STATE_CODE").head(PER_STATE * 3)
    rows, cells = [], set()
    per_state = Counter()
    for r in d.itertuples():
        c = (round(r.lon / 0.004), round(r.lat / 0.004))
        st = r.STATE_CODE
        if c in cells or per_state[st] >= PER_STATE:
            continue
        if states.at(r.lon, r.lat) != st:
            continue  # bad geocode
        cells.add(c)
        per_state[st] += 1
        rows.append(
            {
                "lon": r.lon,
                "lat": r.lat,
                "label": 1,
                "kind": kind,
                "state": st,
                "name": r.PRIMARY_NAME.title(),
                "company": "",
            }
        )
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
                rows.append(
                    {
                        "lon": lon,
                        "lat": lat,
                        "label": 0,
                        "kind": "nearby land",
                        "state": st,
                        "name": "",
                        "company": "",
                        "near": r.kind,
                    }
                )
                made += 1
    target = int(len(pos) * national_share)
    while target:
        lon, lat = rnd.uniform(-124.7, -67), rnd.uniform(25, 49)
        st = states.at(lon, lat)
        if st:
            rows.append(
                {
                    "lon": lon,
                    "lat": lat,
                    "label": 0,
                    "kind": "random land",
                    "state": st,
                    "name": "",
                    "company": "",
                    "near": "",
                }
            )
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
        wh = load_frs(states, "warehouse")
        fac = load_frs(states, "factory")
        sites = pd.concat([pos, wh, fac], ignore_index=True)
        bg = sample_background(sites, states, national_share=1.0)
        sites["near"] = ""
        df = pd.concat([sites, bg], ignore_index=True)
        print(
            f"{len(pos)} data center sites, {len(wh)} warehouses and depots, {len(fac)} factories, "
            f"{len(bg)} background points; measuring features..."
        )
    with Pool(initializer=_init) as pool:
        feats = pool.map(_feat, list(zip(df.lon, df.lat)), chunksize=64)
    df = pd.concat([df, pd.DataFrame(feats)[FEATURES]], axis=1)
    df["lon"], df["lat"] = df.lon.round(5), df.lat.round(5)
    db.save_sites(df)
    df.to_csv(HERE / "data" / "training_sites.csv", index=False)
    print(df.groupby("kind")[FEATURES].median().round(2).T)
    print(df[df.label == 1].groupby("kind").state.nunique().rename("states"))
    print(
        "saved",
        len(df),
        "rows to",
        db.DEFAULT_URL if "POP_ROCKS_DB" not in __import__("os").environ else "POP_ROCKS_DB",
    )


if __name__ == "__main__":
    sys.exit(main())
