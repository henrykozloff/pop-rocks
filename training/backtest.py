"""Blind test: would the site models have found real sites they never saw?

For each model (data centers, warehouses and depots, factories) and each of the nine Census
divisions, the model that ships in the app is trained again without that division, then asked
to score the division's real sites and the land 3 to 25 miles around them. Nothing from the
hidden division is used in training, so this is the same position an analyst is in when they
open a market Pop Rocks has never seen.

Three numbers come out, all in plain words for the app and the README:
  head to head   shown one real site and one spot of nearby land, how often the model rates the
                 real site higher (the AUC against nearby land, as a count out of 100)
  top picks      the model's ten highest rated spots in each hidden division: how many of the
                 ten are real sites, against what picking at random would get
  top fifth      share of real sites that score in the top fifth of the nearby land (20% by chance)

Why by region and not by year: none of the public site lists carry opening dates, and today's
grid was partly built to serve the sites already there, so a split by year would flatter the model.
Hiding a whole region is the harder and fairer test.

Usage:  python backtest.py      writes data/app/backtest.json and models/backtest.json
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

import store as db
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from poprocks.atlas import FEATURES
from train import APP, DIVISION, TARGETS, make, select

HERE = Path(__file__).resolve().parent
TOP = 10  # picks per hidden region


def shipped_algo(target: str) -> str:
    """The algorithm the app runs for this target (the benchmark winner)."""
    model = json.loads((APP / TARGETS[target]["app"]).read_text())
    return model.get("algo", "xgboost")


def blind_test(target: str) -> dict:
    cfg = TARGETS[target]
    kind = cfg["kind"]
    algo = shipped_algo(target)
    sites = db.load_sites()
    if "near" not in sites:
        sites["near"] = ""
    df = select(sites, kind)
    df["division"] = df.state.map(DIVISION).fillna("other")
    X, y = df[FEATURES].astype(float), df["label"].astype(int)

    # Score every point with a model that never saw its division
    score = np.zeros(len(df))
    for div in sorted(df.division.unique()):
        hide = (df.division == div).to_numpy()
        m = make(algo, cfg).fit(X[~hide], y[~hide])
        score[hide] = m.predict_proba(X[hide])[:, 1]
    df["score"] = score

    # Only real sites and the land around them: the choice a site team actually faces
    local = df[df.kind.isin([kind, "nearby land"])]
    pairs = roc_auc_score(local.label, local.score)

    regions, hits, chance, top_fifth, n_real = [], 0, 0.0, 0, 0
    for div, g in local.groupby("division"):
        real, land = g[g.label == 1], g[g.label == 0]
        if len(real) < 3 or len(g) < TOP:
            continue
        picks = g.nlargest(TOP, "score")
        got = int(picks.label.sum())
        expect = TOP * len(real) / len(g)
        bar = np.quantile(land.score, 0.8)
        fifth = int((real.score > bar).sum())
        regions.append({"region": div, "realSites": len(real), "topPicksReal": got, "chance": round(expect, 1),
                        "topFifth": round(fifth / len(real), 3)})
        hits += got
        chance += expect
        top_fifth += fifth
        n_real += len(real)
    k = len(regions)
    out = {
        "target": target,
        "kind": kind,
        "algo": algo,
        "pairs": round(pairs * 100),  # times in 100
        "picks": TOP * k,  # the top ten picks in every hidden region, added up
        "picksReal": hits,  # how many of those picks are real sites
        "picksChance": round(chance),  # how many picking at random would get
        "topFifth": round(top_fifth / n_real * 100),  # percent of real sites
        "realSites": n_real,
        "regions": k,
        "byRegion": regions,
    }
    print(f"  {kind:12} {algo:14} head to head {out['pairs']} in 100, {out['picksReal']} of {out['picks']} top picks real "
          f"(chance {out['picksChance']}), top fifth {out['topFifth']}% of {n_real} real sites in {k} regions")
    return out


def main():
    results = []
    for t in TARGETS:
        print(f"== {t}")
        results.append(blind_test(t))
    payload = {"tested": date.today().isoformat(), "split": "leave one Census division out", "top": TOP, "targets": results}
    (APP / "backtest.json").write_text(json.dumps(payload, separators=(",", ":")))
    (HERE / "models").mkdir(exist_ok=True)
    (HERE / "models" / "backtest.json").write_text(json.dumps(payload, indent=1))
    print("wrote data/app/backtest.json and models/backtest.json")


if __name__ == "__main__":
    main()
