"""Runs the site model that training/train.py exported as plain trees, so the app needs no
machine learning library. The model learned what sets real factory sites apart from the land around
them; the number it gives here is the share of nearby land a site beats."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from poprocks.atlas import APP_DATA


class SiteModel:
    def __init__(self, path: Path = APP_DATA / "factory_model.json"):
        m = json.loads(Path(path).read_bytes())
        self.features, self.trees = m["features"], m["trees"]
        self.test, self.mean, self.base = m["test"], m["agg"] == "mean", m["base"]
        self.percentiles, self.info = (
            np.asarray(m["nearbyPercentiles"]),
            {k: m[k] for k in ("algo", "trained", "metrics", "importance", "training")},
        )

    def percentile(self, rows: list[dict]) -> np.ndarray:
        """0 to 100 for each site: how much of the land near real factories it beats."""
        x = np.asarray([[r[f] for f in self.features] for r in rows], dtype=float)
        if self.test != "le":  # XGBoost and scikit-learn compare in 32 bit floats, LightGBM in 64
            x = x.astype(np.float32)
        total = np.zeros(len(x))
        for tree in self.trees:
            self._add(tree, x, np.arange(len(x)), total)
        p = total / len(self.trees) if self.mean else 1 / (1 + np.exp(-(self.base + total)))
        return np.round(np.searchsorted(self.percentiles, p, side="right") / len(self.percentiles) * 100).astype(int)

    def _add(self, node, x, rows, total):
        if not isinstance(node, list):
            total[rows] += node
        elif len(rows):
            feature, cut, yes, no = node
            goes = x[rows, feature] < cut if self.test == "lt32" else x[rows, feature] <= cut
            self._add(yes, x, rows[goes], total)
            self._add(no, x, rows[~goes], total)
