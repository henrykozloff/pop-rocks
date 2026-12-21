import { test } from "node:test";
import assert from "node:assert/strict";
import { indexUtilities, queueAt, tidyUtilityName, utilityAt, type QueueFile, type ServingFile, type Utilities } from "../lib/grid-context";
import { knownAs } from "../lib/utility-names";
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

test("with no proof nearby, the smallest territory around a site is the pick, and it says it isn't sure", () => {
  const u = utilityAt(indexUtilities(utilities), -100, 40)!;
  assert.equal(u.name, "City Power");
  assert.equal(u.sure, false);
  assert.deepEqual(u.others, ["Big Co-op"]);
  const alone = utilityAt(indexUtilities(utilities), -100.5, 40.5)!;
  assert.equal(alone.name, "Big Co-op");
  assert.equal(alone.sure, true);
  assert.equal(utilityAt(indexUtilities(utilities), -90, 40), null);
});

// Two substations the co-op owns right by the site, and one of the city's 8 miles off
const serving: ServingFile = {
  source: "test",
  x: [-100_010, -99_990, -100_000],
  y: [40_000, 40_010, 40_115],
  u: [0, 0, 1],
  prices: { "1|TS": 8.8, "1|TX": 5.5 },
  averages: { TS: 7.7 },
};

test("a utility with its own substations around the site beats a smaller territory drawn over it", () => {
  const u = utilityAt(indexUtilities(utilities, serving), -100, 40, "TS")!;
  assert.equal(u.name, "Big Co-op");
  assert.equal(u.sure, true);
});

test("the price is the utility's own in the site's state, then that state's average", () => {
  const idx = indexUtilities(utilities, serving);
  assert.deepEqual([utilityAt(idx, -100, 40, "TS")!.cents, utilityAt(idx, -100, 40, "TX")!.cents], [8.8, 5.5]);
  // City Power has no price of its own on file, so its customers see the state average
  const city = utilityAt(indexUtilities(utilities, { ...serving, u: [1, 1, 1] }), -100, 40, "TS")!;
  assert.deepEqual([city.name, city.cents, city.basis], ["City Power", 7.7, "s"]);
});

test("a wholesale agency is never named as the one to call when a retail utility covers the spot", () => {
  const federal = { ...utilities, features: [...utilities.features, { ...utilities.features[1], properties: { ...utilities.features[1].properties, id: 3, name: "Dam Agency", type: "Federal", area: 0.1 } }] };
  const u = utilityAt(indexUtilities(federal), -100, 40)!;
  assert.equal(u.name, "City Power");
  assert.ok(!u.others.includes("Dam Agency"));
});

const queue: QueueFile = {
  source: "test",
  asOf: "end of 2025",
  fields: ["mw", "n", "solar", "storage", "wind", "gas", "other", "ia"],
  counties: { "Test|TS": [1200, 7, 800, 300, 0, 100, 0, 150] },
};

test("a utility goes by the name on its bills, which can change by state", () => {
  assert.equal(knownAs(54913, "MA"), "Eversource");
  assert.equal(knownAs(14354, "UT"), "Rocky Mountain Power");
  assert.equal(knownAs(14354, "OR"), "Pacific Power");
  assert.equal(knownAs(1, "TS"), null);
});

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

test("each use gets the model that learned that kind of site, and homes and chargers get none", () => {
  const data = makeAtlas();
  data.factoryModel = { ...data.model!, kind: "factory" };
  data.warehouseModel = { ...data.model!, kind: "warehouse" };
  assert.equal(modelFor(data, "datacenter"), data.model);
  assert.equal(modelFor(data, "factory"), data.factoryModel);
  assert.equal(modelFor(data, "depot"), data.warehouseModel);
  assert.equal(modelFor(data, "homes"), null);
});

test("utility names read cleanly in the report", () => {
  assert.equal(tidyUtilityName("City Of Garland - (Tx)"), "City of Garland");
  assert.equal(tidyUtilityName("Central Lincoln People'S Ut Dt"), "Central Lincoln People's Utility District");
  assert.equal(tidyUtilityName("Gulf Coast Electric Coop, Inc"), "Gulf Coast Electric Cooperative");
  assert.equal(tidyUtilityName("Consolidated Edison Co-Ny Inc"), "Consolidated Edison");
  assert.equal(tidyUtilityName("Big Electric Co-Op"), "Big Electric Co-Op");
  assert.equal(tidyUtilityName("Oncor Electric Delivery Company LLC"), "Oncor Electric Delivery");
  assert.equal(tidyUtilityName("Southern California Edison Co"), "Southern California Edison");
});
