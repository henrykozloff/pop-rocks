import { test } from "node:test";
import assert from "node:assert/strict";
import { analyzeSite, fmtKv, fmtMi, fmtMw, milesBetween, monthName, placeLabel } from "../lib/score";
import { east, makeAtlas, north } from "./fixtures";

// Every test looks at the same spot in central Kansas and changes the grid around it.
const SITE: [number, number] = [-100, 40];
const [LON, LAT] = SITE;

function near(actual: number, expected: number, within: number) {
  assert.ok(Math.abs(actual - expected) <= within, `expected about ${expected}, got ${actual}`);
}

function points(report: ReturnType<typeof analyzeSite>, key: string) {
  return report.parts.find((p) => p.key === key)!.points;
}

// A straight east-west line through a point, 40 miles long.
function lineThrough(at: [number, number], kv: number, status?: "in" | "off") {
  return { path: [east(at, -20), east(at, 20)], kv, status };
}

test("milesBetween matches known distances", () => {
  assert.equal(milesBetween(LON, LAT, LON, LAT), 0);
  near(milesBetween(LON, LAT, LON, LAT + 1), 69.1, 0.1);
  // Downtown Los Angeles to downtown San Francisco
  near(milesBetween(-118.2437, 34.0522, -122.4194, 37.7749), 347, 2);
});

test("a site with no grid nearby scores 0 and is Weak", () => {
  const r = analyzeSite(makeAtlas(), LON, LAT, 25);
  assert.equal(r.score, 0);
  assert.equal(r.grade, "Weak");
  assert.equal(r.nearestSub, null);
  assert.equal(r.nearestHv, null);
  assert.equal(r.gen.totalMw, 0);
});

test("a site with a strong grid and 4 GW of plants nearby scores 100", () => {
  const data = makeAtlas({
    subs: [{ at: north(SITE, 0.2), kv: 345 }],
    lines: [lineThrough(north(SITE, 0.2), 500)],
    plants: [{ at: north(SITE, 3), mw: 4000 }],
  });
  const r = analyzeSite(data, LON, LAT, 25);
  assert.equal(r.score, 100);
  assert.equal(r.grade, "Excellent");
  for (const part of r.parts) assert.equal(part.points, part.max, `${part.label} should be full`);
});

test("score parts add up and set the grade", () => {
  // A 345 kV substation half a mile away: 25 + 20 points, no line, no plants
  const subOnly = analyzeSite(makeAtlas({ subs: [{ at: north(SITE, 0.5), kv: 345 }] }), LON, LAT, 25);
  assert.equal(subOnly.score, 45);
  assert.equal(subOnly.grade, "Moderate");

  // Add a 230 kV line a third of a mile away: 30 more points
  const withLine = analyzeSite(
    makeAtlas({ subs: [{ at: north(SITE, 0.5), kv: 345 }], lines: [lineThrough(north(SITE, -0.3), 230)] }),
    LON,
    LAT,
    25,
  );
  assert.equal(withLine.score, 75);
  assert.equal(withLine.grade, "Strong");
});

test("substation distance points fall off between 1 and 10 miles", () => {
  // 5.5 miles is halfway between 1 and 10, so half of 25 points
  const r = analyzeSite(makeAtlas({ subs: [{ at: north(SITE, 5.5), kv: 115 }] }), LON, LAT, 25);
  near(points(r, "sub"), 12.5, 0.05);
  // Past 5 miles it doesn't count as the strongest nearby substation
  assert.equal(r.strongestSub, null);
  assert.equal(points(r, "kv"), 0);
});

test("the strongest substation within 5 miles sets the voltage points", () => {
  const data = makeAtlas({
    subs: [
      { at: north(SITE, 1), kv: 115 },
      { at: north(SITE, 4), kv: 345 },
      { at: north(SITE, 6), kv: 500 }, // too far to count
    ],
  });
  const r = analyzeSite(data, LON, LAT, 25);
  assert.equal(r.nearestSub!.props.kv, 115);
  assert.equal(r.strongestSub!.props.kv, 345);
  assert.equal(points(r, "kv"), 20);
});

test("out of service and low voltage lines don't count as high voltage", () => {
  const data = makeAtlas({
    lines: [lineThrough(north(SITE, 0.1), 500, "off"), lineThrough(north(SITE, -0.1), 138)],
  });
  const r = analyzeSite(data, LON, LAT, 25);
  assert.equal(r.nearestHv, null);
  assert.equal(points(r, "hv"), 0);
});

test("only 345 kV and up counts as extra high voltage", () => {
  const data = makeAtlas({ lines: [lineThrough(north(SITE, 1), 230), lineThrough(north(SITE, 3), 345)] });
  const r = analyzeSite(data, LON, LAT, 25);
  near(r.nearestHv!.mi, 1, 0.01);
  assert.equal(r.nearestEhv!.kv, 345);
  near(r.nearestEhv!.mi, 3, 0.01);
});

test("generation only counts plants inside the radius", () => {
  const data = makeAtlas({
    plants: [
      { at: north(SITE, 5), mw: 300, fuel: "Solar" },
      { at: north(SITE, 10), mw: 700, fuel: "Gas" },
      { at: north(SITE, 30), mw: 2000, fuel: "Nuclear" }, // outside 25 miles
    ],
  });
  const r = analyzeSite(data, LON, LAT, 25);
  assert.equal(r.gen.totalMw, 1000);
  assert.equal(r.gen.count, 2);
  assert.deepEqual(r.gen.byFuel, [
    { fuel: "Gas", mw: 700 },
    { fuel: "Solar", mw: 300 },
  ]);
  assert.equal(r.gen.top[0].mw, 700);
});

test("planned plants are kept out of the totals and summed on their own", () => {
  const data = makeAtlas({
    plants: [
      // One plant with solar and a battery counts as one plant
      { at: north(SITE, 5), mw: 300, fuel: "Solar", id: 1 },
      { at: north(SITE, 5), mw: 200, fuel: "Storage", id: 1 },
      { at: north(SITE, 8), mw: 400, fuel: "Solar", id: 2, plan: "2027-06", stage: "under construction" },
      { at: north(SITE, 9), mw: 100, fuel: "Storage", id: 3, plan: "2029-01", stage: "proposed" },
    ],
  });
  const r = analyzeSite(data, LON, LAT, 25);
  assert.equal(r.gen.totalMw, 500);
  assert.equal(r.gen.count, 1);
  assert.deepEqual(r.gen.planned, { mw: 500, count: 2, buildingMw: 400 });
});

test("placeLabel names the nearest city and the direction to it", () => {
  const city = { name: "Testville", state: "TS", at: SITE };
  const data = makeAtlas({ cities: [city] });
  assert.equal(placeLabel(analyzeSite(data, LON, LAT, 25)), "In Testville, TS");
  const [x, y] = east(SITE, 10);
  assert.equal(placeLabel(analyzeSite(data, x, y, 25)), "10 mi E of Testville, TS");
  // Far from any town it's the county, and with neither it's the coordinates
  assert.equal(placeLabel({ lon: LON, lat: LAT, place: null, county: "Nye County, NV" }), "In Nye County, NV");
  assert.equal(placeLabel({ lon: LON, lat: LAT, place: null, county: "Cameron County, LA" }), "In Cameron Parish, LA");
  assert.equal(placeLabel(analyzeSite(makeAtlas(), LON, LAT, 25)), "40.000, -100.000");
});

test("number formats read the way the panel shows them", () => {
  assert.equal(fmtMi(null), "n/a");
  assert.equal(fmtMi(Infinity), "n/a");
  assert.equal(fmtMi(0.05), "< 0.1 mi");
  assert.equal(fmtMi(3.24), "3.2 mi");
  assert.equal(fmtMi(12.6), "13 mi");
  assert.equal(fmtMw(250), "250 MW");
  assert.equal(fmtMw(1500), "1.5 GW");
  assert.equal(fmtKv(345), "345 kV");
  assert.equal(fmtKv(0), "unknown kV");
  assert.equal(monthName("2027-06"), "June 2027");
});
