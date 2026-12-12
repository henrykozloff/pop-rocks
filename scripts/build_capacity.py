"""Build public/data/capacity.json from SCE's Integration Capacity Analysis (ICA) map.

Input: python/raw/sce_ica/ica_small_*.csv, made from SCE's "ICA - Circuit Segments"
shapefile with tools/shrink_ica.py (segment midpoints plus circuit and capacity columns).

The column we use is ica_over_2, which we read as "ICA Overall Load (MW)": how much
new load each stretch of line can take without upgrades. SCE's export cuts column names
to 10 letters, so the reading comes from the field order and SCE's DRPEP guide (load, PV,
generation and the two "uniform" values).

Output is compact: points on a ~300 m grid, one per circuit, keeping the highest value.
"""
import glob, json, math, os
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
files = sorted(glob.glob(os.path.join(ROOT, "python/raw/sce_ica/ica_small_*.csv")))
d = pd.concat([pd.read_csv(f, low_memory=False) for f in files], ignore_index=True)
d["load"] = pd.to_numeric(d["ica_over_2"], errors="coerce")
d = d.dropna(subset=["load", "lon", "lat"])
d["load"] = d["load"].clip(lower=0)
step = 0.003
d["gx"] = (d["lon"] / step).round().astype(int)
d["gy"] = (d["lat"] / step).round().astype(int)
g = d.groupby(["gx", "gy", "circuit_na"], as_index=False).agg(load=("load", "max"), kv=("circuit_vo", "first"), sub=("substation", "first"), subkv=("substati_1", "first"))

circuits = sorted(g["circuit_na"].astype(str).unique())
ci = {c: i for i, c in enumerate(circuits)}
info = d.groupby("circuit_na").agg(kv=("circuit_vo", "first"), sub=("substation", "first"), subkv=("substati_1", "first"), peak=("load", "max"))
subs = sorted(info["sub"].astype(str).unique())
si = {s: i for i, s in enumerate(subs)}

g = g.sort_values(["gy", "gx"])
out = {
    "source": "SCE Integration Capacity Analysis, Circuit Segments (DRPEP), June 2026 refresh",
    "step": step,
    "circuits": [[c, float(info.loc[c, "kv"]) if not math.isnan(info.loc[c, "kv"]) else 0, si[str(info.loc[c, "sub"])], str(info.loc[c, "subkv"])] for c in circuits],
    "subs": subs,
    # x, y in grid steps; mw in tenths; c = circuit index
    "x": g["gx"].tolist(),
    "y": g["gy"].tolist(),
    "mw": (g["load"] * 10).round().astype(int).tolist(),
    "c": [ci[str(c)] for c in g["circuit_na"]],
}
path = os.path.join(ROOT, "public/data/capacity.json")
with open(path, "w") as f:
    json.dump(out, f, separators=(",", ":"))
print(len(d), "segments ->", len(g), "points,", len(circuits), "circuits,", len(subs), "substations,", round(os.path.getsize(path) / 1e6, 2), "MB")
print("load MW quantiles", g["load"].quantile([0.1, 0.25, 0.5, 0.75, 0.9, 0.99]).round(2).to_dict())
