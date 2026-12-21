import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { answerFor } from "../lib/answer";
import { loadAtlas } from "../lib/data";
import { analyzeSite } from "../lib/score";

// Checks on the real data files the app ships, so a bad data refresh shows up here first.
globalThis.fetch = (async (url: string) => {
  const file = path.join("public", url);
  return fs.existsSync(file) ? new Response(fs.readFileSync(file)) : new Response("", { status: 404 });
}) as typeof fetch;

const stages: string[] = [];
const loading = loadAtlas((d) => stages.push(d.stage));

test("the data arrives in three steps, the map first", async () => {
  await loading;
  assert.deepEqual(stages, ["map", "answers", "all"]);
});

// Downtown of each city, and the utility that runs the wires there
const CITIES: [city: string, lon: number, lat: number, utility: RegExp][] = [
  ["Atlanta", -84.39, 33.75, /Georgia Power/],
  ["Austin", -97.74, 30.27, /^Austin Energy$/],
  ["Boston", -71.06, 42.36, /^Eversource$/],
  ["Charlotte", -80.84, 35.23, /Duke Energy Carolinas/],
  ["Chicago", -87.65, 41.85, /^ComEd$/],
  ["Dallas", -96.8, 32.78, /Oncor/],
  ["Denver", -104.99, 39.74, /^Xcel Energy$/],
  ["Detroit", -83.05, 42.33, /DTE/],
  ["Houston", -95.37, 29.76, /^CenterPoint Energy$/],
  ["Los Angeles", -118.24, 34.05, /^LADWP/],
  ["Miami", -80.2, 25.78, /Florida Power & Light/],
  ["Newark", -74.17, 40.73, /^PSE&G/],
  ["Philadelphia", -75.16, 39.95, /^PECO$/],
  ["Phoenix", -112.07, 33.45, /Arizona Public Service|Salt River/],
  ["Pittsburgh", -79.99, 40.44, /Duquesne/],
  ["San Francisco", -122.42, 37.77, /^PG&E/],
  ["Seattle", -122.33, 47.6, /^Seattle City Light$/],
  ["Ontario, CA", -117.6, 34.05, /Southern California Edison/],
];
for (const [city, lon, lat, utility] of CITIES)
  test(`${city} names the right utility, with a price`, async () => {
    const data = await loading;
    const u = analyzeSite(data, lon, lat, 25).utility!;
    assert.match(u.name, utility);
    assert.ok(u.cents! > 3 && u.cents! < 40, `${u.cents} cents`);
  });

test("Ashburn can take a data center, and empty Nevada can't", async () => {
  const data = await loading;
  assert.equal(answerFor(analyzeSite(data, -77.4874, 39.0438, 25), 100).level, "yes");
  assert.equal(answerFor(analyzeSite(data, -115.9, 38.3, 25), 100).level, "no");
});

test("the utility's own numbers decide in Southern California Edison's area", async () => {
  const data = await loading;
  const a = answerFor(analyzeSite(data, -117.6, 34.05, 25), 1);
  assert.equal(a.basis, "map");
  assert.equal(a.utility, "SCE");
});
