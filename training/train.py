"""Trains the Pop Rocks site models and exports the winner for the app.

Three models, one per kind of site (see build_training.py):
  python train.py --target datacenter   data center sites   -> models/datacenter.json
  python train.py --target warehouse    warehouses, depots  -> models/warehouse.json
  python train.py --target factory      factories           -> data/app/factory_model.json, the one the app uses
  python train.py --all                 all three, plus models/benchmark.json for the README

For each target it benchmarks XGBoost, LightGBM and a random forest on the same features and
the same split: train on some regions of the country, test on a region the model never saw
(leave one Census division out, nine folds). All three follow the same direction rules
(MONOTONE in poprocks/atlas.py, for example a closer substation never lowers the score). The
model with the best held-out AUC is exported as plain trees that poprocks/model.py runs.

Reads the training table through SQLAlchemy (see poprocks/db.py).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import LeaveOneGroupOut

import store as db

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from poprocks.atlas import FEATURES, LABELS, MONOTONE, rule_score

HERE = Path(__file__).resolve().parent
APP = HERE.parent / "data" / "app"
TARGETS = {
    "datacenter": {
        "kind": "data center",
        "name": "Pop Rocks data center model",
        "file": HERE / "models" / "datacenter.json",
        "monotone": {},
    },
    # Warehouses and factories don't need big generation or the high voltage backbone,
    # so those features are free to go either way.
    "warehouse": {
        "kind": "warehouse",
        "name": "Pop Rocks warehouse and depot model",
        "file": HERE / "models" / "warehouse.json",
        "monotone": {"gen_mw25": 0, "hv220_mi": 0, "hv345_mi": 0},
    },
    "factory": {
        "kind": "factory",
        "name": "Pop Rocks factory model",
        "file": APP / "factory_model.json",
        "monotone": {"gen_mw25": 0, "hv345_mi": 0},
    },
}

# Census divisions: the model is always tested on a part of the country it did not train on.
DIVISION = {
    **dict.fromkeys(["CT", "ME", "MA", "NH", "RI", "VT"], "New England"),
    **dict.fromkeys(["NJ", "NY", "PA"], "Mid-Atlantic"),
    **dict.fromkeys(["IL", "IN", "MI", "OH", "WI"], "East North Central"),
    **dict.fromkeys(["IA", "KS", "MN", "MO", "NE", "ND", "SD"], "West North Central"),
    **dict.fromkeys(["DE", "DC", "FL", "GA", "MD", "NC", "SC", "VA", "WV"], "South Atlantic"),
    **dict.fromkeys(["AL", "KY", "MS", "TN"], "East South Central"),
    **dict.fromkeys(["AR", "LA", "OK", "TX"], "West South Central"),
    **dict.fromkeys(["AZ", "CO", "ID", "MT", "NV", "NM", "UT", "WY"], "Mountain"),
    **dict.fromkeys(["CA", "OR", "WA"], "Pacific"),
}


def mono(cfg):
    m = {**MONOTONE, **cfg["monotone"]}
    return [m[f] for f in FEATURES]


def make(name: str, cfg: dict):
    if name == "xgboost":
        return xgb.XGBClassifier(
            n_estimators=300,
            max_depth=3,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            min_child_weight=5,
            monotone_constraints=tuple(mono(cfg)),
            eval_metric="auc",
            random_state=7,
        )
    if name == "lightgbm":
        return lgb.LGBMClassifier(
            n_estimators=300,
            num_leaves=8,
            max_depth=3,
            learning_rate=0.05,
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.8,
            min_child_samples=20,
            monotone_constraints=mono(cfg),
            random_state=7,
            verbose=-1,
        )
    return RandomForestClassifier(
        n_estimators=150,
        max_depth=8,
        min_samples_leaf=20,
        max_features=0.5,
        n_jobs=-1,
        random_state=7,
        monotonic_cst=mono(cfg),
    )


MODELS = ["xgboost", "lightgbm", "random forest"]


# ---------- export to plain trees ----------
# A tree is a leaf value, or [feature index, threshold, yes, no]. The app goes "yes" when the
# value passes the test: float32(x) < t for XGBoost ("lt32"), x <= t for LightGBM ("le") and
# float32(x) <= t for the forest ("le32"), each matching how its library compares.


def xgb_trees(m) -> tuple[list, float]:
    booster = m.get_booster()
    names = booster.feature_names

    def walk(node):
        if "leaf" in node:
            return round(node["leaf"], 6)
        kids = {c["nodeid"]: c for c in node["children"]}
        # The dump prints thresholds in decimal (9.42000008), but XGBoost compares against the
        # float32 value (9.420000076...). Store that exact value so a site priced at exactly
        # 9.42 goes the same way here and in the app.
        t = float(np.float32(node["split_condition"]))
        return [names.index(node["split"]), t, walk(kids[node["yes"]]), walk(kids[node["no"]])]

    trees = [walk(json.loads(t)) for t in booster.get_dump(dump_format="json")]
    return trees, 0.0


def lgb_trees(m) -> tuple[list, float]:
    dump = m.booster_.dump_model()

    def walk(node):
        if "leaf_value" in node:
            return round(node["leaf_value"], 6)
        return [node["split_feature"], node["threshold"], walk(node["left_child"]), walk(node["right_child"])]

    return [walk(t["tree_structure"]) for t in dump["tree_info"]], 0.0


def rf_trees(m) -> tuple[list, float]:
    out = []
    for est in m.estimators_:
        t = est.tree_

        def walk(i):
            if t.children_left[i] == -1:
                v = t.value[i][0]
                return round(float(v[1] / v.sum()), 5)
            return [int(t.feature[i]), float(t.threshold[i]), walk(t.children_left[i]), walk(t.children_right[i])]

        out.append(walk(0))
    return out, 0.0


def run(trees, x, test, agg, base):
    vals = []
    for t in trees:
        while isinstance(t, list):
            v = float(np.float32(x[t[0]])) if test in ("lt32", "le32") else x[t[0]]
            t = t[2] if (v < t[1] if test == "lt32" else v <= t[1]) else t[3]
        vals.append(t)
    return float(np.mean(vals)) if agg == "mean" else base + float(np.sum(vals))


def export(name, m, X):
    """Trees plus how to read them; checked against the library's own predictions."""
    if name == "xgboost":
        trees, _ = xgb_trees(m)
        margin = m.get_booster().predict(xgb.DMatrix(X.iloc[:50]), output_margin=True)
        leaves = np.array([run(trees, r, "lt32", "sum", 0) for r in X.iloc[:50].to_numpy()])
        base = float(np.median(margin - leaves))
        out = {"algo": "xgboost", "test": "lt32", "agg": "sum", "base": round(base, 6), "trees": trees}
        check = np.array([run(trees, r, "lt32", "sum", base) for r in X.iloc[:200].to_numpy()])
        want = m.get_booster().predict(xgb.DMatrix(X.iloc[:200]), output_margin=True)
    elif name == "lightgbm":
        trees, _ = lgb_trees(m)
        out = {"algo": "lightgbm", "test": "le", "agg": "sum", "base": 0.0, "trees": trees}
        check = np.array([run(trees, r, "le", "sum", 0) for r in X.iloc[:200].to_numpy()])
        want = m.predict_proba(X.iloc[:200], raw_score=True)
    else:
        trees, _ = rf_trees(m)
        out = {"algo": "random forest", "test": "le32", "agg": "mean", "base": 0.0, "trees": trees}
        # sklearn compares float32 values with float64 thresholds
        check = np.array([run(trees, r, "le32", "mean", 0) for r in X.iloc[:200].to_numpy()])
        want = m.predict_proba(X.iloc[:200].astype(np.float32))[:, 1]
    assert np.allclose(check, want, atol=1e-3), f"{name} tree export does not match the library"
    return out


def score_of(exp, X):
    """Probability for each row, the way the app computes it."""
    rows = X.to_numpy()
    raw = np.array([run(exp["trees"], r, exp["test"], exp["agg"], exp["base"]) for r in rows])
    return raw if exp["agg"] == "mean" else 1 / (1 + np.exp(-raw))


# ---------- training ----------


def select(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    """The positives of one kind, the land around them, and up to as many random points."""
    pos = df[df.kind == kind]
    near = df[(df.kind == "nearby land") & (df.near.fillna("") == kind)]
    rand = df[df.kind == "random land"].sample(frac=1, random_state=7).head(len(pos))
    return pd.concat([pos, near, rand], ignore_index=True)


def train(target: str) -> dict:
    cfg = TARGETS[target]
    kind = cfg["kind"]
    sites = db.load_sites()
    if "near" not in sites:
        sites["near"] = ""
    df = select(sites, kind)
    df["division"] = df.state.map(DIVISION).fillna("other")
    X, y = df[FEATURES].astype(float), df["label"].astype(int)
    local = df["kind"].isin([kind, "nearby land"]).to_numpy()

    # Held-out regions: each Census division is tested by a model trained on the other eight.
    results = {}
    for name in MODELS:
        oof = np.zeros(len(df))
        for tr, te in LeaveOneGroupOut().split(X, y, groups=df["division"]):
            m = make(name, cfg).fit(X.iloc[tr], y.iloc[tr])
            oof[te] = m.predict_proba(X.iloc[te])[:, 1]
        per_region = {
            g: round(roc_auc_score(y[df.division == g], oof[df.division == g]), 3)
            for g in sorted(df.division.unique())
            if y[df.division == g].nunique() == 2
        }
        results[name] = {
            "auc": round(roc_auc_score(y, oof), 3),
            "aucNearby": round(roc_auc_score(y[local], oof[local]), 3),
            "worstRegion": min(per_region.values()),
            "byRegion": per_region,
        }
        print(
            f"  {name:14} held-out AUC {results[name]['auc']:.3f}  vs nearby land {results[name]['aucNearby']:.3f}  "
            f"worst region {results[name]['worstRegion']:.3f}"
        )
    rules = df[FEATURES].apply(lambda r: rule_score(r.to_dict()), axis=1).to_numpy()
    auc_rules, auc_rules_local = roc_auc_score(y, rules), roc_auc_score(y[local], rules[local])
    print(f"  {'rule score':14} AUC {auc_rules:.3f}  vs nearby land {auc_rules_local:.3f}")

    best = max(MODELS, key=lambda n: (results[n]["auc"], results[n]["aucNearby"]))
    final = make(best, cfg).fit(X, y)
    exp = export(best, final, X)

    # Percentiles of the score on land 3 to 25 miles from real sites: "beats X% of nearby land".
    nearby = df["kind"] == "nearby land"
    p_local = score_of(exp, X[nearby])
    pct = np.quantile(p_local, np.linspace(0, 1, 101)).round(5).tolist()
    if best == "xgboost":
        gain = final.get_booster().get_score(importance_type="total_gain")
        imp = {f: gain.get(f, 0) for f in FEATURES}
    elif best == "lightgbm":
        imp = dict(zip(FEATURES, final.booster_.feature_importance(importance_type="gain")))
    else:
        imp = dict(zip(FEATURES, final.feature_importances_))
    total = sum(imp.values()) or 1
    importance = sorted(
        ({"feature": f, "label": LABELS[f], "share": round(float(imp[f]) / total, 4)} for f in FEATURES),
        key=lambda r: -r["share"],
    )
    medians = df[nearby][FEATURES].median().round(3).to_dict()
    counts = df["kind"].value_counts().to_dict()
    out = {
        "name": cfg["name"],
        "kind": kind,
        "version": 2,
        "trained": date.today().isoformat(),
        "features": FEATURES,
        "labels": LABELS,
        **exp,
        "nearbyPercentiles": pct,
        "nearbyMedians": medians,
        "importance": importance,
        "metrics": {
            "aucModel": results[best]["auc"],
            "aucRules": round(auc_rules, 3),
            "aucNearby": results[best]["aucNearby"],
            "aucNearbyRules": round(auc_rules_local, 3),
            "worstRegion": results[best]["worstRegion"],
        },
        "benchmark": {n: {k: v for k, v in r.items() if k != "byRegion"} for n, r in results.items()},
        "training": {
            "positives": int(counts.get(kind, 0)),
            "dataCenters": int(counts.get("data center", 0)),
            "warehouses": int(counts.get("warehouse", 0)),
            "factories": int(counts.get("factory", 0)),
            "nearbyLand": int(counts.get("nearby land", 0)),
            "randomLand": int(counts.get("random land", 0)),
            "states": int(df.state.nunique()),
            "split": "leave one Census division out",
        },
    }
    path = cfg["file"]
    path.write_text(json.dumps(out, separators=(",", ":")))
    print(
        f"  best: {best}. wrote {path.relative_to(HERE.parent)} ({path.stat().st_size / 1e3:.0f} KB), {len(exp['trees'])} trees"
    )
    print(pd.DataFrame(importance)[["label", "share"]].to_string(index=False))
    db.log_run(
        positives=int(y.sum()),
        background=int((1 - y).sum()),
        auc_model=float(results[best]["auc"]),
        auc_rules=float(auc_rules),
        params={"algo": best, "benchmark": out["benchmark"]},
        notes=f"{kind} model, leave one Census division out",
    )
    return {
        "target": target,
        "kind": kind,
        "best": best,
        "results": results,
        "rules": round(auc_rules, 3),
        "importance": importance,
        "training": out["training"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=TARGETS, default="datacenter")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    targets = list(TARGETS) if a.all else [a.target]
    summary = []
    for t in targets:
        print(f"\n== {t}")
        summary.append(train(t))
    if a.all:
        (HERE / "models").mkdir(exist_ok=True)
        (HERE / "models" / "benchmark.json").write_text(
            json.dumps({"trained": date.today().isoformat(), "targets": summary}, indent=1)
        )
        print("\nwrote models/benchmark.json")


if __name__ == "__main__":
    main()
