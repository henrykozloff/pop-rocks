import { test } from "node:test";
import assert from "node:assert/strict";
import { reportText, siteSummary } from "../lib/summary";
import { analyzeSite } from "../lib/score";
import { east, makeAtlas, north } from "./fixtures";

const SITE: [number, number] = [-100, 40];
const [LON, LAT] = SITE;

// A 138 kV substation a mile north, a city and a freeway close by.
const grid = makeAtlas({
  subs: [{ at: north(SITE, 1), kv: 138 }],
  cities: [{ name: "Testville", state: "TS", at: north(SITE, 0.5) }],
  highways: [{ name: "I-70", path: [east(north(SITE, -1), -20), east(north(SITE, -1), 20)] }],
});

test("the summary answers for the building you picked", () => {
  const r = analyzeSite(grid, LON, LAT, 25);
  assert.match(siteSummary(r, null, "factory").verdict, /^The grid in Testville, TS likely can power a factory \(10 to 50 MW\)\. 138 kV substation 1(\.0)? mi away\./);
  assert.match(siteSummary(r, null, "heavy").verdict, /probably can't power a heavy plant \(50 MW and up\)/);
  // When the pick isn't the biggest use, the summary names the biggest one
  assert.match(siteSummary(r, null, "warehouse").verdict, /The biggest use it likely carries is a factory\./);
});

test("with no published capacity, the first question asks the utility for a load check", () => {
  const r = analyzeSite(grid, LON, LAT, 25);
  const { ask } = siteSummary(r, null, "fleet");
  assert.match(ask[0], /Capacity isn't published for this spot, so ask for a preliminary load check for 2 to 10 MW/);
  assert.match(ask[1], /^Does the unnamed 138 kV substation 1(\.0)? mi away have room for 2 to 10 MW of charging\?/);
});

test("a site with no strong grid nearby says so instead of naming a substation", () => {
  const r = analyzeSite(makeAtlas(), LON, LAT, 25);
  const { ask } = siteSummary(r, null, "factory");
  assert.match(ask[1], /Pop Rocks found no strong one close by/);
});

test("the copied report carries the summary, the questions and every fact with its source", () => {
  const r = analyzeSite(grid, LON, LAT, 25);
  const text = reportText("In Testville, TS", r, null, "factory");
  assert.match(text, /^In Testville, TS \(40\.0000, -100\.0000\)/);
  assert.match(text, /What to ask the utility:\n- How much new load/);
  assert.match(text, /Facts and sources:\n/);
  assert.match(text, /Spare capacity on local lines: not published/);
  assert.doesNotMatch(text, /Kitchen/);
});
