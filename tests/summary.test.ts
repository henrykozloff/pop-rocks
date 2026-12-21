import { test } from "node:test";
import assert from "node:assert/strict";
import { questionsFor, reportText, siteSummary, utilityText } from "../lib/summary";
import { analyzeSite } from "../lib/score";
import { startNeed } from "../lib/uses";
import { east, makeAtlas, north } from "./fixtures";

const SITE: [number, number] = [-100, 40];

// A 138 kV substation a mile north, a city and a freeway close by.
const grid = makeAtlas({
  subs: [{ at: north(SITE, 1), kv: 138 }],
  cities: [{ name: "Testville", state: "TS", at: north(SITE, 0.5) }],
  highways: [{ name: "I-70", path: [east(north(SITE, -1), -20), east(north(SITE, -1), 20)] }],
});
const r = analyzeSite(grid, ...SITE, 25);

test("the summary answers for the project you picked", () => {
  assert.match(siteSummary(r, startNeed("factory")).power, /^The grid in Testville, TS likely can power a factory \(13 MW\)\./);
  assert.match(siteSummary(r, { use: "datacenter", mw: 200 }).power, /probably can't power a data center \(200 MW\)/);
  assert.match(siteSummary(r, startNeed("factory")).power, /only its load study can confirm/);
});

test("the land paragraph says so when there is no zoning map", () => {
  const { land } = siteSummary(r, startNeed("factory"));
  assert.match(land, /no zoning map here, so check with the city or county/);
  assert.match(land, /The nearest freeway \(I-70\) is 1(\.0)? mi away/);
});

test("the questions are about this load at this spot", () => {
  const small = questionsFor(r, startNeed("depot"));
  assert.equal(small.length, 2);
  assert.match(small[0], /^Does the unnamed 138 kV substation 1(\.0)? mi away have room for 6 MW\?/);
  assert.match(small[1], /How long until 6 MW/);
  // A big project also asks who is ahead in line
  assert.match(questionsFor(r, startNeed("datacenter")).at(-1)!, /already in line ahead/);
});

test("where the utility publishes spare capacity, the question quotes its own number once", () => {
  const line = (circuit: string, mw: number) => ({ mw, mi: 0.2, kv: 12, circuit, sub: "Firehouse", subKv: "", lon: 0, lat: 0, utility: { id: "SCE", name: "Southern California Edison", source: "SCE Integration Capacity Analysis", url: "" } });
  const ask = (best: ReturnType<typeof line>) => questionsFor({ ...r, capacity: { nearest: line("Flame", 8), best } }, startNeed("depot"))[0];
  assert.equal(ask(line("Flame", 8)), "Can the Flame line, fed by Firehouse substation, take 6 MW here? Your map shows 8 MW spare on it.");
  assert.match(ask(line("Ember", 12)), /8 MW spare on it and 12 MW at the best spot within half a mile\.$/);
});

test("a site with no strong grid nearby says so instead of naming a substation", () => {
  assert.match(questionsFor(analyzeSite(makeAtlas(), ...SITE, 25), startNeed("factory"))[0], /Pop Rocks found no strong one close by/);
});

test("an unsure utility is called the most likely one, never a fact", () => {
  const u = { name: "Big Electric", legal: null, type: "Investor owned", holding: null, cents: 9, basis: "u" as const, priceYear: "2025", sure: false, others: ["City Power"] };
  assert.match(utilityText({ ...r, utility: u }), /^Most likely Big Electric, though City Power has territory here too/);
  assert.equal(utilityText({ ...r, utility: { ...u, sure: true } }), "Big Electric serves this spot.");
});

test("the copied report carries the answer, the questions and every fact with its source", () => {
  const text = reportText("In Testville, TS", r, null, startNeed("factory"));
  assert.match(text, /^In Testville, TS \(40\.0000, -100\.0000\)\nCan the grid here power a factory \(13 MW\)\? Likely yes\./);
  assert.match(text, /Rule of thumb/);
  assert.match(text, /Who to call: .*\n- Does the unnamed/);
  assert.match(text, /Facts and sources:\n/);
  assert.match(text, /Spare capacity on local lines: not published/);
  assert.doesNotMatch(text, /undefined|NaN|null|\u2014/);
});
