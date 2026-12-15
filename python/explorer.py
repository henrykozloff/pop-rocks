"""Pop Rocks model explorer (Streamlit).

    pip install -r requirements.txt
    streamlit run explorer.py

Shows what each site model learned, how it did on regions it never saw, how XGBoost, LightGBM
and a random forest compared, and lets you score any point in the lower 48 states. It reads
the same model files the app ships, so a score here matches the app.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from poprocks import db
from poprocks.atlas import LABELS, Atlas, rule_score
from train import TARGETS, run

HERE = Path(__file__).resolve().parent
APP_DATA = HERE.parent / "public" / "data"

st.set_page_config(page_title="Pop Rocks model explorer", page_icon=str(HERE.parent / "brand" / "logo.png"), layout="wide")


@st.cache_resource
def load_atlas():
    return Atlas(APP_DATA)


@st.cache_data
def load_sites():
    return db.load_sites()


def probability(meta: dict, f: dict) -> float:
    x = [f[k] for k in meta["features"]]
    raw = run(meta["trees"], x, meta.get("test", "lt32"), meta.get("agg", "sum"), meta["base"])
    return raw if meta.get("agg") == "mean" else float(1 / (1 + np.exp(-raw)))


target = st.radio("Model", list(TARGETS), format_func=lambda t: TARGETS[t]["name"], horizontal=True)
meta = json.loads((APP_DATA / TARGETS[target]["app"]).read_text())
sites = load_sites()
kind = meta.get("kind", "data center")

st.title(meta["name"])
st.caption(f"{meta.get('algo', 'xgboost')}, trained {meta['trained']} on public data. "
           f"Stored with SQLAlchemy at {db.engine().url.render_as_string(hide_password=True)}")

tr, m = meta["training"], meta["metrics"]
c1, c2, c3, c4 = st.columns(4)
c1.metric(f"Real {kind} sites", f"{tr.get('positives', tr['dataCenters']):,}")
c2.metric("Background land points", f"{tr['nearbyLand'] + tr['randomLand']:,}")
c3.metric("AUC on unseen regions", m["aucModel"], f"{m['aucModel'] - m['aucRules']:+.3f} vs rules")
c4.metric("AUC vs nearby land only", m["aucNearby"], f"{m['aucNearby'] - m['aucNearbyRules']:+.3f} vs rules")

if meta.get("benchmark"):
    st.subheader("Benchmark, one Census division held out at a time")
    bench = pd.DataFrame(meta["benchmark"]).T.rename(columns={"auc": "AUC", "aucNearby": "AUC vs nearby land", "worstRegion": "Worst region AUC"})
    st.dataframe(bench, width="stretch")

left, right = st.columns([1, 1])
with left:
    st.subheader("What the model leans on")
    imp = pd.DataFrame(meta["importance"]).set_index("label")["share"]
    st.bar_chart(imp, horizontal=True)
with right:
    st.subheader("Typical values")
    feats = [f for f in meta["features"] if f in sites.columns]
    st.dataframe(sites.groupby("kind")[feats].median().T.rename(index=LABELS).round(2), width="stretch")

st.subheader("Training sites")
shown = st.multiselect("Show", sorted(sites["kind"].unique()), default=[kind])
view = sites[sites["kind"].isin(shown)]
st.map(view.rename(columns={"lat": "latitude", "lon": "longitude"}), size=200)
st.caption("Data center sites come from the ATLAS data center list (github.com/Ringmast4r/Global-Data-Center-Map). "
           "Factories and warehouses come from the EPA Facility Registry Service, kept only where the coordinates look surveyed.")

st.subheader("Score a point")
a, b = st.columns(2)
lat = a.number_input("Latitude", value=32.8985, format="%.5f")
lon = b.number_input("Longitude", value=-97.2757, format="%.5f")
if st.button("Score it", type="primary"):
    f = load_atlas().features(lon, lat)
    p = probability(meta, f)
    pct = sum(q <= p for q in meta["nearbyPercentiles"]) / len(meta["nearbyPercentiles"]) * 100
    m1, m2 = st.columns(2)
    m1.metric("Site model", f"{pct:.0f}", "share of nearby land it beats")
    m2.metric("Rule score", f"{rule_score(f):.0f} / 100")
    st.dataframe(pd.DataFrame({"measure": [LABELS[k] for k in meta["features"]], "value": [round(f[k], 2) for k in meta["features"]]}), hide_index=True)

st.subheader("Training runs")
st.dataframe(db.runs(), hide_index=True, width="stretch")
