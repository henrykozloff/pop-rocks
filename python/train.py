"""Trains the Pop Rocks site model with XGBoost and exports it for the app.

Reads the training table through SQLAlchemy (see poprocks/db.py), checks the
model on states it never saw, then writes:
  models/site_model.json      the XGBoost model, for Python and Streamlit
  ../public/data/model.json   the same trees in a small format the app reads

  python train.py                    data center model (default)
  python train.py --target warehouse warehouse model, from Amazon fulfillment
                                     centers, written as warehouse_model.json
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from poprocks import db
from poprocks.atlas import FEATURES, LABELS, MONOTONE, rule_score

HERE = Path(__file__).resolve().parent
TARGETS = {
    "datacenter": {"kind": "data center", "name": "Pop Rocks site model", "app": "model.json",
                   "model": "site_model.json", "monotone": {}},
    # Warehouses don't need big generation or the high voltage backbone, so those two
    # features are free to go either way.
    "warehouse": {"kind": "warehouse", "name": "Pop Rocks warehouse model", "app": "warehouse_model.json",
                  "model": "warehouse_model.json", "monotone": {"gen_mw25": 0, "hv220_mi": 0, "hv345_mi": 0}},
}

PARAMS = {
    "n_estimators": 300,
    "max_depth": 3,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "min_child_weight": 5,
    "monotone_constraints": tuple(MONOTONE[f] for f in FEATURES),
    "eval_metric": "auc",
    "random_state": 7,
}


def model(monotone: dict | None = None) -> xgb.XGBClassifier:
    mono = {**MONOTONE, **(monotone or {})}
    return xgb.XGBClassifier(**{**PARAMS, "monotone_constraints": tuple(mono[f] for f in FEATURES)})


def compact_tree(node: dict, names: list[str]) -> list:
    """Leaf -> number. Split -> [feature index, threshold, yes, no].

    XGBoost compares in 32 bit floats: x goes "yes" when float32(x) < threshold.
    """
    if "leaf" in node:
        return round(node["leaf"], 6)
    kids = {c["nodeid"]: c for c in node["children"]}
    return [names.index(node["split"]), node["split_condition"],
            compact_tree(kids[node["yes"]], names), compact_tree(kids[node["no"]], names)]


def run_tree(t, x):
    while isinstance(t, list):
        t = t[2] if x[t[0]] < t[1] else t[3]
    return t


def select(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    """The positives of one kind, the land around them, and as many random points."""
    if "near" not in df:
        df["near"] = ""
    pos = df[df.kind == kind]
    land = df[df.kind == "nearby land"]
    near = land[land.near.fillna("") == kind]
    rand = df[df.kind == "random land"]
    if kind != "data center":
        rand = rand.sample(n=min(len(rand), len(pos)), random_state=7)
    return pd.concat([pos, near, rand], ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=TARGETS, default="datacenter")
    cfg = TARGETS[ap.parse_args().target]
    out_app = HERE.parent / "public" / "data" / cfg["app"]
    out_model = HERE / "models" / cfg["model"]
    kind = cfg["kind"]
    df = select(db.load_sites(), kind)
    X, y = df[FEATURES].astype(float), df["label"].astype(int)

    # Spatial check: hold out whole states, so the score is tested on places it never saw.
    oof = np.zeros(len(df))
    for tr, te in GroupKFold(n_splits=5).split(X, y, groups=df["state"]):
        m = model(cfg["monotone"]).fit(X.iloc[tr], y.iloc[tr])
        oof[te] = m.predict_proba(X.iloc[te])[:, 1]
    rules = df[FEATURES].apply(lambda r: rule_score(r.to_dict()), axis=1)
    auc_model, auc_rules = roc_auc_score(y, oof), roc_auc_score(y, rules)
    local = df["kind"].isin([kind, "nearby land"])
    auc_local = roc_auc_score(y[local], oof[local])
    auc_local_rules = roc_auc_score(y[local], rules[local])
    print(f"held-out states AUC  model {auc_model:.3f}  rules {auc_rules:.3f}")
    print(f"vs nearby land only  model {auc_local:.3f}  rules {auc_local_rules:.3f}")

    final = model(cfg["monotone"]).fit(X, y)
    out_model.parent.mkdir(exist_ok=True)
    final.save_model(out_model)
    booster = final.get_booster()
    names = booster.feature_names
    trees = [compact_tree(json.loads(t), names) for t in booster.get_dump(dump_format="json")]

    # The bias XGBoost adds on top of the trees, taken from the model itself.
    margin = booster.predict(xgb.DMatrix(X.iloc[:50]), output_margin=True)
    leaves = np.array([sum(run_tree(t, row) for t in trees) for row in X.iloc[:50].to_numpy().astype(np.float32)])
    base = float(np.median(margin - leaves))
    assert np.allclose(margin, leaves + base, atol=1e-3), "tree export does not match XGBoost"

    # Percentiles of the score on land 3 to 25 miles from real sites: "beats X% of nearby land".
    p_local = final.predict_proba(X[df["kind"] == "nearby land"])[:, 1]
    pct = np.quantile(p_local, np.linspace(0, 1, 101)).round(5).tolist()
    gain = booster.get_score(importance_type="total_gain")
    total = sum(gain.values())
    importance = sorted(({"feature": f, "label": LABELS[f], "share": round(gain.get(f, 0) / total, 4)} for f in FEATURES),
                        key=lambda r: -r["share"])
    medians = df[df.kind == "nearby land"][FEATURES].median().round(3).to_dict()
    counts = df["kind"].value_counts().to_dict()

    out = {
        "name": cfg["name"],
        "kind": kind,
        "version": 1,
        "trained": date.today().isoformat(),
        "features": FEATURES,
        "labels": LABELS,
        "base": round(base, 6),
        "trees": trees,
        "nearbyPercentiles": pct,
        "nearbyMedians": medians,
        "importance": importance,
        "metrics": {"aucModel": round(auc_model, 3), "aucRules": round(auc_rules, 3),
                    "aucNearby": round(auc_local, 3), "aucNearbyRules": round(auc_local_rules, 3)},
        "training": {"positives": int(counts.get(kind, 0)), "dataCenters": counts.get("data center", 0),
                     "warehouses": counts.get("warehouse", 0), "nearbyLand": counts.get("nearby land", 0),
                     "randomLand": counts.get("random land", 0), "states": int(df.state.nunique())},
        "params": {k: (list(v) if isinstance(v, tuple) else v) for k, v in model(cfg["monotone"]).get_params().items() if k in PARAMS},
    }
    out_app.write_text(json.dumps(out, separators=(",", ":")))
    print(f"wrote {out_app} ({out_app.stat().st_size / 1e3:.0f} KB), {len(trees)} trees")
    print(pd.DataFrame(importance).to_string(index=False))
    db.log_run(positives=int(y.sum()), background=int((1 - y).sum()), auc_model=float(auc_model), auc_rules=float(auc_rules),
               params=out["params"], notes=f"{kind} model, 5-fold spatial CV grouped by state")


if __name__ == "__main__":
    main()
