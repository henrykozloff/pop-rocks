import { test } from "node:test";
import assert from "node:assert/strict";
import { answerFor, LEVEL_RANK } from "../lib/answer";
import { analyzeSite, milesBetween } from "../lib/score";
import { beats, bestInView, bestNearby, TOP_SPOTS, viewTooWide, type Bounds } from "../lib/spots";
import { makeAtlas, north } from "./fixtures";

// A view 2 degrees wide and 1 tall, with a 345 kV line along latitude 40.05 and one 230 kV substation on it
const VIEW: Bounds = [-101, 39.5, -99, 40.5];
const SUB: [number, number] = [-99.5, 40.05];
const line = { path: [[-102, 40.05], [-98, 40.05]] as [number, number][], kv: 345 };
const grid = makeAtlas({ lines: [line], subs: [{ at: SUB, kv: 230 }] });
const FACTORY = { use: "factory", mw: 13 } as const;

test("viewTooWide stops searches over more than a region", () => {
  assert.equal(viewTooWide([-105, 35, -97, 37]), true); // 8 degrees wide
  assert.equal(viewTooWide([-100, 35, -97, 41]), true); // 6 degrees tall
  assert.equal(viewTooWide(VIEW), false);
});

test("returns up to twenty, best answer first and numbered from 1", async () => {
  const spots = await bestInView(grid, VIEW, FACTORY);
  assert.ok(spots.length > 5 && spots.length <= TOP_SPOTS, `got ${spots.length}`);
  assert.deepEqual(spots.map((s) => s.n), spots.map((_, i) => i + 1));
  for (let i = 1; i < spots.length; i++) assert.ok(LEVEL_RANK[spots[i - 1].answer.level] >= LEVEL_RANK[spots[i].answer.level]);
  assert.equal(spots[0].answer.level, "yes"); // only land by the substation is a likely yes
  assert.ok(milesBetween(spots[0].lon, spots[0].lat, ...SUB) < 5);
});

test("spots are spread apart, and each one agrees with its own site report", async () => {
  const spots = await bestInView(grid, VIEW, FACTORY);
  const [w, s, e, n] = VIEW;
  const gap = (milesBetween(w, s, e, s) + milesBetween(w, s, w, n)) / 2 / 12;
  for (const a of spots) {
    for (const b of spots) if (a !== b) assert.ok(milesBetween(a.lon, a.lat, b.lon, b.lat) >= gap, `${a.n} and ${b.n} are too close`);
    assert.deepEqual(a.answer, answerFor(analyzeSite(grid, a.lon, a.lat, 25), FACTORY.mw));
  }
});

test("skips land the app doesn't cover", async () => {
  // Only the west half of the view is covered, so the substation is out
  const westOnly = makeAtlas({ lines: [line], subs: [{ at: SUB, kv: 230 }], covered: [[-110, 30], [-100, 30], [-100, 45], [-110, 45], [-110, 30]] });
  const spots = await bestInView(westOnly, VIEW, FACTORY);
  assert.ok(spots.length > 0);
  assert.ok(spots.every((s) => s.lon < -100 && s.answer.level === "maybe"));
});

test("finds nothing when the grid can't support the project", async () => {
  assert.deepEqual(await bestInView(makeAtlas(), VIEW, FACTORY), []);
  // A 345 kV line alone doesn't help a warehouse, which needs a substation nearby
  assert.deepEqual(await bestInView(makeAtlas({ lines: [line] }), VIEW, { use: "warehouse", mw: 1 }), []);
});

test("the best spots nearby sit by the strong grid, and say which way it is", async () => {
  const site: [number, number] = [-100, 40];
  // A weak 69 kV substation by the site, and a 230 kV one 5 miles north
  const data = makeAtlas({ subs: [{ at: north(site, 0.3), kv: 69 }, { at: north(site, 5), kv: 230 }] });
  const here = answerFor(analyzeSite(data, ...site, 25), 13);
  const spots = await bestNearby(data, ...site, FACTORY);
  assert.ok(spots.length > 0 && spots.length <= 3);
  assert.equal(spots[0].answer.level, "yes");
  assert.match(spots[0].dir!, /north/);
  assert.ok(spots.every((o) => o.mi! <= 8 && o.answer.level !== "no"));
  assert.equal(beats(spots[0], here), here.level !== "yes");
  assert.equal((await bestNearby(makeAtlas(), ...site, FACTORY)).length, 0);
});
