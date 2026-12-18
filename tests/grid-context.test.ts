import { test } from "node:test";
import assert from "node:assert/strict";
import { indexUtilities, queueAt, tidyUtilityName, utilityAt, type QueueFile, type Utilities } from "../lib/grid-context";
import { zoningLine } from "../lib/zoning";
import { capLine, facts } from "../lib/summary";
import { modelFor } from "../lib/model";
import { analyzeSite } from "../lib/score";
import { makeAtlas } from "./fixtures";

const box = (w: number, s: number, e: number, n: number) => ({
  type: "Polygon" as const,
  coordinates: [[[w, s], [e, s], [e, n], [w, n], [w, s]]],
});

// A big co-op territory with a small city utility inside it.
const utilities: Utilities = {
  type: "FeatureCollection",
  meta: { source: "test", priceYear: "2025" },
  features: [
    { type: "Feature", properties: { id: 1, name: "Big Co-op", type: "Cooperative", state: "TS", holding: null, cents: 9.1, basis: "u", area: 100 }, geometry: box(-101, 39, -99, 41) },
    { type: "Feature", properties: { id: 2, name: "City Power", type: "Municipal", state: "TS", holding: null, cents: 6.4, basis: "s", area: 1 }, geometry: box(-100.1, 39.9, -99.9, 40.1) },
  ],
};

test("the smallest territory around a site is its utility, and the bigger one is listed as nearby", () => {
  const u = utilityAt(indexUtilities(utilities), -100, 40)!;
  assert.equal(u.name, "City Power");
  assert.equal(u.cents, 6.4);
  assert.equal(u.basis, "s");
  assert.deepEqual(u.others, ["Big Co-op"]);
  assert.equal(utilityAt(indexUtilities(utilities), -100.5, 40.5)!.name, "Big Co-op");
  assert.equal(utilityAt(indexUtilities(utilities), -90, 40), null);
});

const queue: QueueFile = {
  source: "test",
  asOf: "end of 2025",
  fields: ["mw", "n", "solar", "storage", "wind", "gas", "other", "ia"],
  counties: { "Test|TS": [1200, 7, 800, 300, 0, 100, 0, 150] },
};

test("the county queue is read from the county name", () => {
  const q = queueAt(queue, "Test County, TS")!;
  assert.equal(q.mw, 1200);
  assert.equal(q.projects, 7);
  assert.equal(q.signedMw, 150);
  // A county with no active projects still gets a row of zeros, so the app can say so.
  assert.equal(queueAt(queue, "Other County, TS")!.projects, 0);
  assert.equal(queueAt(queue, null), null);
});

test("zoning facts say when the reading is not yet checked", () => {
  const line = zoningLine({
    status: "district", market: "Test", source: "Test City zoning", url: "", code: "M2", meaning: "General industrial",
    cls: "industrial", verdicts: { warehouse: "allowed", fleet: "allowed", factory: "allowed", heavy: "conditional" }, verified: false,
  });
  assert.match(line, /district M2 \(General industrial\)/);
  assert.match(line, /heavy plant needs a permit/);
  assert.match(line, /not yet checked/);
  assert.match(zoningLine({ status: "none", note: "No zoning file here." }), /No zoning file here/);
});

test("a site with no published line capacity says so instead of guessing", () => {
  const report = analyzeSite(makeAtlas(), -100, 40, 25);
  assert.equal(report.capacity, null);
  assert.match(capLine(report), /not published/);
  assert.match(facts(report, null), /not published/);
});

test("each building type uses its own model when the data has one", () => {
  const data = makeAtlas();
  assert.equal(modelFor(data, "heavy"), data.model);
  assert.equal(modelFor(data, "factory"), data.model);
  data.factoryModel = { ...data.model, kind: "factory" };
  assert.equal(modelFor(data, "factory"), data.factoryModel);
  assert.equal(modelFor(data, "warehouse"), data.model);
});

test("utility names read cleanly in the report", () => {
  assert.equal(tidyUtilityName("City Of Garland - (Tx)"), "City of Garland");
  assert.equal(tidyUtilityName("Central Lincoln People'S Ut Dt"), "Central Lincoln People's Utility District");
  assert.equal(tidyUtilityName("Gulf Coast Electric Coop, Inc"), "Gulf Coast Electric Cooperative");
  assert.equal(tidyUtilityName("Consolidated Edison Co-Ny Inc"), "Consolidated Edison");
  assert.equal(tidyUtilityName("Big Electric Co-Op"), "Big Electric Co-Op");
  assert.equal(tidyUtilityName("Oncor Electric Delivery Company LLC"), "Oncor Electric Delivery Company");
  assert.equal(tidyUtilityName("Southern California Edison Co"), "Southern California Edison Co");
});
