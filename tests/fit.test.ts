import { test } from "node:test";
import assert from "node:assert/strict";
import { assetFits, bestFit } from "../lib/fit";
import { analyzeSite } from "../lib/score";
import { east, makeAtlas, north } from "./fixtures";

const SITE: [number, number] = [-100, 40];
const [LON, LAT] = SITE;

function levels(fits: ReturnType<typeof assetFits>) {
  return Object.fromEntries(fits.map((f) => [f.id, f.level]));
}

// A city, a highway and a 500 kV substation all within a mile, with 2 GW of plants nearby.
const strongGrid = makeAtlas({
  subs: [{ at: north(SITE, 0.5), kv: 500 }],
  cities: [{ name: "Testville", state: "TS", at: north(SITE, 1) }],
  highways: [{ name: "I-70", path: [east(north(SITE, -1), -20), east(north(SITE, -1), 20)] }],
  plants: [{ at: north(SITE, 8), mw: 2000 }],
});

test("a strong grid fits every building type, and the headline is Heavy plant", () => {
  const fits = assetFits(analyzeSite(strongGrid, LON, LAT, 25));
  assert.deepEqual(levels(fits), { kitchen: "good", warehouse: "good", fleet: "good", factory: "good", heavy: "good" });
  const best = bestFit(fits)!;
  assert.equal(best.asset.id, "heavy");
  assert.equal(best.level, "good");
});

test("empty land fits nothing", () => {
  const fits = assetFits(analyzeSite(makeAtlas(), LON, LAT, 25));
  assert.ok(fits.every((f) => f.level === "poor"));
  assert.equal(bestFit(fits), null);
});

test("a 138 kV substation supports a factory but not a heavy plant", () => {
  const data = makeAtlas({ subs: [{ at: north(SITE, 1), kv: 138 }] });
  const fits = levels(assetFits(analyzeSite(data, LON, LAT, 25)));
  assert.equal(fits.factory, "good");
  assert.equal(fits.heavy, "poor");
});

test("full utility lines drop small uses a level, but not factories", () => {
  const report = analyzeSite(strongGrid, LON, LAT, 25);
  const utility = { id: "SCE", name: "Southern California Edison", source: "Test", url: "" };
  const full = { lon: LON, lat: LAT, mw: 0.3, circuit: "Test", kv: 12, sub: "Test", subKv: "66/12", mi: 0.1, utility };
  report.capacity = { nearest: full, best: full };
  const fits = assetFits(report);
  const warehouse = fits.find((f) => f.id === "warehouse")!;
  assert.equal(warehouse.level, "maybe");
  assert.match(warehouse.reason, /only 0\.3 MW/);
  assert.equal(levels(fits).factory, "good");
});
