import { test } from "node:test";
import assert from "node:assert/strict";
import { runModel, type SiteModel } from "../lib/model";
import { TINY_MODEL } from "./fixtures";

// The same one feature, read the way each library compares a value with a split.
const at = (sub_mi: number) => ({ sub_mi });

test("XGBoost trees go left only when the value is below the split", () => {
  const m: SiteModel = { ...TINY_MODEL, algo: "xgboost", test: "lt32", agg: "sum", base: 0, trees: [[0, 2, 1, -1]] };
  assert.ok(runModel(m, at(1.9)).probability > 0.5);
  assert.ok(runModel(m, at(2)).probability < 0.5);
});

test("LightGBM trees go left when the value is at or below the split", () => {
  const m: SiteModel = { ...TINY_MODEL, algo: "lightgbm", test: "le", agg: "sum", base: 0, trees: [[0, 2, 1, -1]] };
  assert.ok(runModel(m, at(2)).probability > 0.5);
  assert.ok(runModel(m, at(2.1)).probability < 0.5);
});

test("a random forest averages its trees' probabilities", () => {
  const m: SiteModel = {
    ...TINY_MODEL,
    algo: "random forest",
    test: "le32",
    agg: "mean",
    base: 0,
    trees: [
      [0, 2, 0.9, 0.1],
      [0, 3, 0.7, 0.3],
    ],
  };
  assert.equal(runModel(m, at(2)).probability, 0.8);
  assert.equal(runModel(m, at(2.5)).probability, (0.1 + 0.7) / 2);
  assert.equal(runModel(m, at(4)).probability, 0.2);
  // Effects are in probability for a forest: moving 4 mi to the typical 5 mi changes nothing.
  assert.equal(runModel(m, at(4)).factors[0].effect, 0);
});

test("the percentile is the share of nearby land a site beats", () => {
  const m: SiteModel = { ...TINY_MODEL, test: "le32", agg: "mean", trees: [[0, 2, 0.9, 0.1]], nearbyPercentiles: [0.05, 0.2, 0.5, 0.95] };
  assert.equal(runModel(m, at(1)).percentile, 75);
  assert.equal(runModel(m, at(3)).percentile, 25);
});
