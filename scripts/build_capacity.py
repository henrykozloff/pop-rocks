"""Builds data/app/capacity.json: MW of new load each stretch of line can take, for every
utility that publishes it.

Every utility's numbers go into one schema first, data/clean/load_capacity_<utility>.csv:
  utility, lon, lat, mw, circuit, kv, substation, substation_kv
where mw is megawatts of new load the line can take without upgrades (the "load" or "charging"
capacity, not the solar hosting capacity). Then all of them are merged into one compact file.

Inputs, one per utility (any that are missing are skipped):
  SCE          data/raw/sce_ica/ica_small_*.csv, made from SCE's "ICA - Circuit Segments" shapefile
               with tools/shrink_ica.py. The load column is ica_over_2 ("ICA Overall Load (MW)": SCE's
               export cuts names to 10 letters). If the raw export is not on this machine, the SCE
               CSV already in data/clean is used as is.
  Con Edison   data/raw/utilities/coned_nyc.geojson (fetch.py utilities). SC_SECTION is MW of new
               load per 3 phase feeder section.
  National Grid NY  data/raw/utilities/nationalgrid_ny_load.geojson. load_capacity_headroom is MW.
  National Grid MA  data/raw/utilities/nationalgrid_ma_feeders.geojson. Feeder rating (SN__MVA_) minus
               this year's peak with the load already waiting to connect (MVA_LOAD_IN_QUEUE2, which is
               the peak plus queued load), 3 phase feeders only.
  Rhode Island Energy  data/raw/utilities/nationalgrid_ri_feeders.geojson. Potential_Load, which the
               utility computes the same way: summer rating minus this year's peak.

MA and RI publish MVA, not MW. They are converted at a 0.9 power factor (MW = MVA x 0.9), a
common planning value for commercial and industrial load, so every number in the app is MW.

Output is compact: points on a ~300 m grid, one per circuit, keeping the highest value. A few points claim more
than any line of their voltage carries (105 MW at 12 kV), so those are left out.

Usage (from the repo root):  python3 scripts/build_capacity.py
"""

import glob, json, math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
RAW = ROOT / "data" / "raw" / "utilities"
OUT = ROOT / "data" / "app" / "capacity.json"
STEP = 0.003
COLS = ["utility", "lon", "lat", "mw", "circuit", "kv", "substation", "substation_kv"]

# Shown in the app next to each number. `eia` is the utility's EIA number, which says whose customers the line is for.
SOURCES = {
    "SCE": {
        "eia": 17609,
        "name": "Southern California Edison",
        "source": "SCE Integration Capacity Analysis (DRPEP), June 2026 refresh",
        "url": "https://drpep.sce.com/drpep/",
    },
    "Con Edison": {
        "eia": 4226,
        "name": "Con Edison",
        "source": "Con Edison EV and storage load capacity map, 3 phase feeder sections",
        "url": "https://www.coned.com/en/business-partners/hosting-capacity",
    },
    "National Grid": {
        "eia": 13573,
        "name": "National Grid (upstate New York)",
        "source": "National Grid NY System Data Portal, EV load serving capacity",
        "url": "https://systemdataportal.nationalgrid.com/NY/",
    },
    "National Grid MA": {
        "eia": 11804,
        "name": "National Grid (Massachusetts)",
        "source": "National Grid MA System Data Portal, feeder rating minus peak and queued load, MVA shown as MW at 0.9 power factor",
        "url": "https://systemdataportal.nationalgrid.com/MA/",
    },
    "Rhode Island Energy": {
        "eia": 13214,
        "name": "Rhode Island Energy",
        "source": "Rhode Island System Data Portal, potential load per feeder, MVA shown as MW at 0.9 power factor",
        "url": "https://systemdataportal.nationalgrid.com/",
    },
}
POWER_FACTOR = 0.9  # MW = MVA x 0.9
AMPS = 1200  # the most a street line is built to carry


def num(s):
    return pd.to_numeric(s, errors="coerce")


def sce():
    files = sorted(glob.glob(str(ROOT / "data/raw/sce_ica/ica_small_*.csv")))
    if not files:
        return None
    d = pd.concat([pd.read_csv(f, low_memory=False) for f in files], ignore_index=True)
    return pd.DataFrame(
        {
            "utility": "SCE",
            "lon": d["lon"],
            "lat": d["lat"],
            "mw": num(d["ica_over_2"]),
            "circuit": d["circuit_na"],
            "kv": num(d["circuit_vo"]),
            "substation": d["substation"],
            "substation_kv": d["substati_1"],
        }
    )


def line_points(path):
    """Points every ~300 m along each line, each with the line's properties, so a site anywhere
    along a feeder finds it (a feeder can run for miles)."""
    rows = []
    for f in json.loads(path.read_text())["features"]:
        g = f.get("geometry")
        if not g:
            continue
        parts = (
            [g["coordinates"]]
            if g["type"] == "LineString"
            else g["coordinates"]
            if g["type"] == "MultiLineString"
            else []
        )
        props = {k.lower(): v for k, v in f["properties"].items()}
        seen = set()
        for part in parts:
            for (x0, y0, *_), (x1, y1, *_) in zip(part, part[1:] or part):
                n = max(1, int(math.hypot(x1 - x0, y1 - y0) / STEP))
                for i in range(n + 1):
                    x, y = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
                    cell = (round(x / STEP), round(y / STEP))
                    if cell not in seen:
                        seen.add(cell)
                        rows.append({**props, "lon": x, "lat": y})
    return pd.DataFrame(rows)


def coned():
    path = RAW / "coned_nyc.geojson"
    if not path.exists():
        return None
    d = line_points(path)
    return pd.DataFrame(
        {
            "utility": "Con Edison",
            "lon": d["lon"],
            "lat": d["lat"],
            "mw": num(d["sc_section"]),
            "circuit": d["feeder_id"],
            "kv": num(d["voltage_kv"]),
            "substation": d["substation"].str.title(),
            "substation_kv": None,
        }
    )


def nationalgrid():
    path = RAW / "nationalgrid_ny_load.geojson"
    if not path.exists():
        return None
    d = line_points(path)
    return pd.DataFrame(
        {
            "utility": "National Grid",
            "lon": d["lon"],
            "lat": d["lat"],
            "mw": num(d["load_capacity_headroom"]),
            "circuit": d["master_cdf"],
            "kv": num(d["feeder_voltage"]),
            "substation": d["substation_bank_name"].str.title(),
            "substation_kv": None,
        }
    )


def nationalgrid_ma():
    path = RAW / "nationalgrid_ma_feeders.geojson"
    if not path.exists():
        return None
    d = line_points(path)
    d = d[num(d["phases"]) == 3]  # a factory or depot needs a 3 phase line
    peak = pd.concat([num(d["peak_mva_current_year"]), num(d["mva_load_in_queue2"])], axis=1).max(axis=1)
    room = num(d["sn__mva_"]) - peak
    return pd.DataFrame(
        {
            "utility": "National Grid MA",
            "lon": d["lon"],
            "lat": d["lat"],
            "mw": room * POWER_FACTOR,
            "circuit": d["master_cdf"],
            "kv": num(d["voltage__kv_"]),
            "substation": d["substation"].str.replace(r"\s+", " ", regex=True).str.strip().str.title(),
            "substation_kv": None,
        }
    )


def rhode_island():
    path = RAW / "nationalgrid_ri_feeders.geojson"
    if not path.exists():
        return None
    d = line_points(path)
    return pd.DataFrame(
        {
            "utility": "Rhode Island Energy",
            "lon": d["lon"],
            "lat": d["lat"],
            "mw": num(d["potential_load"]) * POWER_FACTOR,
            "circuit": d["master_cdf"],
            "kv": num(d["voltage"]),
            "substation": d["substation"].str.title(),
            "substation_kv": None,
        }
    )


def main():
    CLEAN.mkdir(parents=True, exist_ok=True)
    for key, fn in (
        ("sce", sce),
        ("coned", coned),
        ("nationalgrid_ny", nationalgrid),
        ("nationalgrid_ma", nationalgrid_ma),
        ("rhode_island", rhode_island),
    ):
        d = fn()
        out = CLEAN / f"load_capacity_{key}.csv"
        if d is None:
            print(f"{key}: no raw file, {'keeping ' + out.name if out.exists() else 'skipped'}")
            continue
        d = d.dropna(subset=["mw", "lon", "lat"])
        d["mw"] = d["mw"].clip(lower=0).round(2)
        d["lon"], d["lat"] = d["lon"].round(5), d["lat"].round(5)
        d[COLS].to_csv(out, index=False)
        print(f"{key}: wrote {out.relative_to(ROOT)} ({len(d)} line points)")

    frames = [
        pd.read_csv(f, dtype={"circuit": str, "substation": str, "substation_kv": str})
        for f in sorted(CLEAN.glob("load_capacity_*.csv"))
    ]
    d = pd.concat(frames, ignore_index=True)
    too_much = d["mw"] > 3**0.5 * d["kv"] * AMPS / 1000
    print(f"left out {too_much.sum()} line points with more room than their voltage can carry")
    d = d[~too_much].copy()
    d["circuit"] = d["circuit"].fillna("unnamed").astype(str)
    d["substation"] = d["substation"].fillna("").astype(str)
    d["substation_kv"] = d["substation_kv"].fillna("").astype(str)
    d["key"] = d["utility"] + "|" + d["circuit"]
    d["gx"] = (d["lon"] / STEP).round().astype(int)
    d["gy"] = (d["lat"] / STEP).round().astype(int)
    g = d.groupby(["gx", "gy", "key"], as_index=False).agg(mw=("mw", "max")).sort_values(["gy", "gx"])

    utils = sorted(d["utility"].unique())
    info = d.groupby("key").agg(
        utility=("utility", "first"),
        circuit=("circuit", "first"),
        kv=("kv", "first"),
        sub=("substation", "first"),
        subkv=("substation_kv", "first"),
    )
    keys = sorted(info.index)
    ki = {k: i for i, k in enumerate(keys)}
    subs = sorted(info["sub"].unique())
    si = {s: i for i, s in enumerate(subs)}
    kv = lambda v: 0 if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)
    out = {
        "utilities": [{"id": u, **SOURCES.get(u, {"name": u, "source": u, "url": ""})} for u in utils],
        "step": STEP,
        # name, kV, substation index, substation kV text, utility index
        "circuits": [
            [
                info.loc[k, "circuit"],
                kv(info.loc[k, "kv"]),
                si[info.loc[k, "sub"]],
                info.loc[k, "subkv"],
                utils.index(info.loc[k, "utility"]),
            ]
            for k in keys
        ],
        "subs": subs,
        # x, y in grid steps; mw in tenths; c = circuit index
        "x": g["gx"].tolist(),
        "y": g["gy"].tolist(),
        "mw": (g["mw"] * 10).round().astype(int).tolist(),
        "c": [ki[k] for k in g["key"]],
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    print(f"capacity.json: {len(g)} points, {len(keys)} circuits, {OUT.stat().st_size / 1e6:.2f} MB")
    for u in utils:
        part = d[d.utility == u]
        print(
            f"  {u}: {len(part)} line points, median {part.mw.median():.1f} MW, 90th percentile {part.mw.quantile(0.9):.1f} MW"
        )


if __name__ == "__main__":
    main()
