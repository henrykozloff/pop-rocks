"""Pop Rocks model explorer (Streamlit).

    pip install -r requirements.txt
    streamlit run explorer.py

Shows what the site model learned, how well it does on states it never saw,
and lets you score any point in the lower 48 states.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st
import xgboost as xgb

from poprocks import db
from poprocks.atlas import FEATURES, LABELS, Atlas, rule_score

HERE = Path(__file__).resolve().parent
APP_DATA = HERE.parent / "public" / "data"

st.set_page_config(page_title="Pop Rocks model explorer", page_icon=str(HERE.parent / "brand" / "logo.png"), layout="wide")


@st.cache_resource
def load_model():
    m = xgb.XGBClassifier()
    m.load_model(HERE / "models" / "site_model.json")
    return m


@st.cache_resource
def load_atlas():
    return Atlas(APP_DATA)


@st.cache_data
def load_sites():
    return db.load_sites()


meta = json.loads((APP_DATA / "model.json").read_text())
model, sites = load_model(), load_sites()

st.title("Pop Rocks site model")
st.caption(f"XGBoost, trained {meta['trained']} on public data. Stored with SQLAlchemy at {db.engine().url.render_as_string(hide_password=True)}")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Real data center sites", f"{meta['training']['dataCenters']:,}")
c2.metric("Background land points", f"{meta['training']['nearbyLand'] + meta['training']['randomLand']:,}")
c3.metric("AUC on unseen states", meta["metrics"]["aucModel"], f"{meta['metrics']['aucModel'] - meta['metrics']['aucRules']:+.3f} vs rules")
c4.metric("AUC vs nearby land only", meta["metrics"]["aucNearby"], f"{meta['metrics']['aucNearby'] - meta['metrics']['aucNearbyRules']:+.3f} vs rules")

left, right = st.columns([1, 1])
with left:
    st.subheader("What the model leans on")
    imp = pd.DataFrame(meta["importance"]).set_index("label")["share"]
    st.bar_chart(imp, horizontal=True)
with right:
    st.subheader("Typical values")
    st.dataframe(sites.groupby("kind")[FEATURES].median().T.rename(index=LABELS).round(2), width="stretch")

st.subheader("Training sites")
kind = st.multiselect("Show", sorted(sites["kind"].unique()), default=["data center"])
view = sites[sites["kind"].isin(kind)]
st.map(view.rename(columns={"lat": "latitude", "lon": "longitude"}), size=200)
st.caption("Data center sites come from the ATLAS data center list (github.com/Ringmast4r/Global-Data-Center-Map), "
           "kept only where the coordinates are exact.")

st.subheader("Score a point")
a, b = st.columns(2)
lat = a.number_input("Latitude", value=32.8985, format="%.5f")
lon = b.number_input("Longitude", value=-97.2757, format="%.5f")
if st.button("Score it", type="primary"):
    f = load_atlas().features(lon, lat)
    p = float(model.predict_proba(pd.DataFrame([f])[FEATURES])[:, 1][0])
    pct = sum(q <= p for q in meta["nearbyPercentiles"]) / len(meta["nearbyPercentiles"]) * 100
    m1, m2 = st.columns(2)
    m1.metric("Site model", f"{pct:.0f}", "share of nearby land it beats")
    m2.metric("Rule score", f"{rule_score(f):.0f} / 100")
    st.dataframe(pd.DataFrame({"measure": [LABELS[k] for k in FEATURES], "value": [round(f[k], 2) for k in FEATURES]}), hide_index=True)

st.subheader("Training runs")
st.dataframe(db.runs(), hide_index=True, width="stretch")
