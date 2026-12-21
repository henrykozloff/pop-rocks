import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import type { AtlasData } from "../lib/data";
import { decodeTowns, findZip, nearestTown, parseCoords, searchPlaces } from "../lib/places";

// Runs on the real place files, since the ranking only means something with real towns in it
const read = (name: string) => JSON.parse(fs.readFileSync(`public/data/${name}.json`, "utf8"));
globalThis.fetch = (async (url: string) => new Response(fs.readFileSync(`public/${url}`))) as typeof fetch;
const data = { towns: decodeTowns(read("towns")), places: read("places"), states: read("states") } as AtlasData;
const first = (q: string) => searchPlaces(data, q)[0]?.label;

test("towns are found however people type them", () => {
  assert.equal(first("Ashburn, VA"), "Ashburn, VA");
  assert.equal(first("ashburn virginia"), "Ashburn, VA");
  assert.equal(first("dallas"), "Dallas, TX");
  assert.equal(first("Dallas, GA"), "Dallas, GA");
  assert.equal(first("saint louis"), "St. Louis, MO");
  assert.equal(first("ft worth"), "Fort Worth, TX");
  assert.equal(first("new york"), "New York");
  assert.equal(searchPlaces(data, "new york")[1].label, "New York City, NY");
  assert.equal(first("santa mon"), "Santa Monica, CA");
});

test("states zoom to a box, counties and coordinates give a point", () => {
  const tx = searchPlaces(data, "Texas")[0];
  assert.equal(tx.kind, "state");
  assert.ok(tx.bounds![0] < -106 && tx.bounds![2] > -94);
  assert.equal(first("Loudoun County, VA"), "Loudoun County, VA");
  assert.equal(searchPlaces(data, "34.05, -118.24")[0].kind, "coords");
  assert.deepEqual(parseCoords("-118.24 34.05"), { lat: 34.05, lon: -118.24 });
  assert.equal(parseCoords("12 Main St"), null);
});

test("nonsense finds nothing", () => {
  assert.deepEqual(searchPlaces(data, "qqqqzz"), []);
  assert.deepEqual(searchPlaces(data, "a"), []);
});

test("ZIP codes are looked up in their own file", async () => {
  const z = (await findZip("20147"))!;
  assert.equal(z.label, "20147, Ashburn, VA");
  assert.ok(Math.abs(z.lat - 39.04) < 0.1);
  assert.equal(await findZip("00000"), null);
});

test("the nearest town names a spot", () => {
  assert.equal(nearestTown(data.towns, -77.48, 39.04)!.name, "Ashburn");
  assert.equal(nearestTown(data.towns, -130, 30), null);
});
