import { test } from "node:test";
import assert from "node:assert/strict";
import { assetFits } from "../lib/fit";
import { inUrban } from "../lib/model";
import { analyzeSite, milesBetween } from "../lib/score";
import { findBestSpots, TOP_SPOTS, viewTooWide, type Bounds } from "../lib/spots";
import { makeAtlas } from "./fixtures";

// A view 2 degrees wide and 1 tall. Best spots tests a 20 by 13 grid of points
// here, and the middle row sits right on latitude 40.
const VIEW: Bounds = [-101, 39.5, -99, 40.5];

// A 345 kV line runs east-west along latitude 40, so the middle row is a "maybe"
// for a factory. One 230 kV substation on that row makes one point "good".
const grid = makeAtlas({
  lines: [{ path: [[-102, 40], [-98, 40]], kv: 345 }],
  subs: [{ at: [-99.5, 40], kv: 230 }],
});

test("viewTooWide stops searches over more than a region", () => {
  assert.equal(viewTooWide([-105, 35, -97, 37]), true); // 8 degrees wide
  assert.equal(viewTooWide([-100, 35, -97, 41]), true); // 6 degrees tall
  assert.equal(viewTooWide(VIEW), false);
});

test("returns up to twenty, best first and numbered from 1", async () => {
  const spots = await findBestSpots(grid, VIEW, "factory");
  assert.ok(spots.length > 5 && spots.length <= TOP_SPOTS, `got ${spots.length}`);
  assert.deepEqual(spots.map((s) => s.n), spots.map((_, i) => i + 1));
  for (let i = 1; i < spots.length; i++) assert.ok(spots[i - 1].score >= spots[i].score, "spots should be sorted by score");
  // The points next to the substation are the only "good" ones, so one of them comes first
  assert.equal(spots[0].level, "good");
  assert.equal(spots[0].lat, 40);
  assert.ok(milesBetween(spots[0].lon, spots[0].lat, -99.5, 40) < 3);
  assert.ok(spots.slice(1).every((s) => s.level === "maybe"));
});

test("spots sit on the grid and are spread apart", async () => {
  const spots = await findBestSpots(grid, VIEW, "factory");
  assert.ok(spots.every((s) => s.lat === 40), "every spot should be on the 345 kV line's row");
  // Picks stay at least a twelfth of the view apart
  const [w, s, e, n] = VIEW;
  const gap = (milesBetween(w, s, e, s) + milesBetween(w, s, w, n)) / 2 / 12;
  for (const a of spots)
    for (const b of spots) if (a !== b) assert.ok(milesBetween(a.lon, a.lat, b.lon, b.lat) >= gap, `${a.n} and ${b.n} are too close`);
});

test("each spot gets the same verdict as the site report for that point", async () => {
  for (const spot of await findBestSpots(grid, VIEW, "factory")) {
    const report = analyzeSite(grid, spot.lon, spot.lat, 25);
    report.urban = inUrban(grid, spot.lon, spot.lat);
    const fit = assetFits(report).find((f) => f.id === "factory")!;
    assert.equal(spot.level, fit.level);
    assert.equal(spot.reason, fit.reason);
  }
});

test("skips land the app doesn't cover", async () => {
  // Only the west half of the view is covered, so the substation at -99.5 is out
  const westOnly = makeAtlas({
    lines: [{ path: [[-102, 40], [-98, 40]], kv: 345 }],
    subs: [{ at: [-99.5, 40], kv: 230 }],
    covered: [[-110, 30], [-100, 30], [-100, 45], [-110, 45], [-110, 30]],
  });
  const spots = await findBestSpots(westOnly, VIEW, "factory");
  assert.ok(spots.length > 0);
  assert.ok(spots.every((s) => s.lon < -100));
  assert.ok(spots.every((s) => s.level === "maybe"));
});

test("finds nothing when the grid can't support the building", async () => {
  assert.deepEqual(await findBestSpots(makeAtlas(), VIEW, "factory"), []);
  // A 345 kV line alone doesn't help a warehouse, which needs a substation nearby
  const lineOnly = makeAtlas({ lines: [{ path: [[-102, 40], [-98, 40]], kv: 345 }] });
  assert.deepEqual(await findBestSpots(lineOnly, VIEW, "warehouse"), []);
});

test("reports progress as it goes", async () => {
  const shares: number[] = [];
  await findBestSpots(grid, VIEW, "factory", (share) => shares.push(share));
  assert.ok(shares.length > 0);
  for (let i = 1; i < shares.length; i++) assert.ok(shares[i] > shares[i - 1]);
  assert.ok(shares.every((x) => x > 0 && x <= 1));
});
