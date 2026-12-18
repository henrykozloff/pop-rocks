import { test } from "node:test";
import assert from "node:assert/strict";
import { decodeRail, nearestRail, railAt, railLineText } from "../lib/rail";
import { brownfieldsNear, decodeBrownfields } from "../lib/brownfields";
import { indexPolys, polyAt, polysAt } from "../lib/polygons";
import { floodText } from "../lib/flood";
import { brownfieldLine, floodLine, railLine } from "../lib/summary";
import { analyzeSite } from "../lib/score";
import { makeAtlas } from "./fixtures";

// Delta encode points the way the build scripts do: one chain across every piece.
function chain(pieces: [number, number][][], scale: number) {
  let px = 0, py = 0;
  return pieces.map((pts) =>
    pts.flatMap(([x, y]) => {
      const ix = Math.round(x * scale), iy = Math.round(y * scale);
      const d = [ix - px, iy - py];
      px = ix;
      py = iy;
      return d;
    }),
  );
}

// A Union Pacific main line running north at lon -100, and a BNSF spur 0.5 degrees east.
const railFile = {
  source: "test",
  asOf: "October 2026",
  kinds: { M: "main line", O: "industrial spur" },
  names: ["UP", "BNSF"],
  groups: [["M", 0, [1]], ["O", 1, []]] as [string, number, number[]][],
  runs: [2, 1],
  c: chain([[[-100, 39], [-100, 40]], [[-100, 40], [-100, 41]], [[-99.5, 40], [-99.5, 40.2]]], 1e4),
  terminals: [[-990000, 400000, "Test Ramp", "Testville", "TS", "BNSF"]] as [number, number, string, string, string, string][],
};

test("rail decodes the delta chain and finds the nearest line and terminal", () => {
  const rail = decodeRail(railFile);
  assert.equal(rail.lines.length, 3);
  assert.deepEqual(rail.lines[1].coords, [-100, 40, -100, 41]);
  assert.equal(rail.lines[2].owner, "BNSF");
  const hit = nearestRail(rail, -99.98, 40.5)!;
  assert.equal(hit.i, 1);
  // 0.02 degrees of longitude at 40.5 N, on the same flat projection as the Python model code.
  assert.ok(Math.abs(hit.mi - 0.02 * Math.cos((40.5 * Math.PI) / 180) * 69) < 1e-6);
  const r = railAt(rail, -99.98, 40.5)!;
  assert.equal(railLineText(r.line!), "Union Pacific main line, also used by BNSF");
  assert.equal(r.terminal!.name, "Test Ramp");
  // Next to the spur, the spur wins.
  assert.equal(railAt(rail, -99.49, 40.1)!.line!.owner, "BNSF");
});

test("rail search keeps going outward until nothing closer can be left", () => {
  const rail = decodeRail(railFile);
  // 1.2 degrees west of the main line: several grid rings away.
  const hit = nearestRail(rail, -101.2, 40.5)!;
  assert.ok(Math.abs(hit.mi - 1.2 * Math.cos((40.5 * Math.PI) / 180) * 69) < 1e-6);
  assert.match(railLine(siteWith({ rail: railAt(rail, -99.98, 40.5) })), /^Rail \(BTS\/FRA, October 2026\): nearest freight rail .* \(Union Pacific main line, also used by BNSF\); nearest rail to truck terminal Test Ramp in Testville TS/);
});

test("polygon lookups respect holes and return every polygon that covers a point", () => {
  const ring = (w: number, s: number, e: number, n: number) => chain([[[w, s], [e, s], [e, n], [w, n], [w, s]]], 1e5)[0];
  // id 0: a square with a hole; id 1: a small square inside the hole.
  const ix = indexPolys([[0, ring(0, 0, 1, 1), ring(0.4, 0.4, 0.6, 0.6)], [1, ring(0.45, 0.45, 0.55, 0.55)]]);
  assert.equal(polyAt(ix, 0.2, 0.2), 0);
  assert.equal(polyAt(ix, 0.42, 0.42), null);
  assert.equal(polyAt(ix, 0.5, 0.5), 1);
  assert.deepEqual(polysAt(ix, 0.5, 0.5).map((p) => p.id), [1]);
  assert.equal(polyAt(ix, 2, 2), null);
});

test("flood zones are explained in plain words, floodways first", () => {
  assert.match(floodText("AE", true), /^Floodway/);
  assert.match(floodText("AE", false), /mapped flood height/);
  assert.match(floodText("VE", false), /^Coastal/);
  assert.match(floodText("AO", false), /shallow flooding/);
  assert.match(floodText("A", false), /without a mapped flood height/);
  assert.equal(floodLine(siteWith({ flood: { status: "none" } })), "Flood zone: no FEMA flood map loaded for this spot, needs checking");
  assert.match(floodLine(siteWith({ flood: { status: "in", zone: "AE", floodway: false, text: floodText("AE", false), market: "Test", source: "", url: "", asOf: "" } })), /^Flood zone \(FEMA, December 2026\): inside 100 year flood zone AE\./);
});

test("brownfields count within one and three miles and name the nearest", () => {
  const b = decodeBrownfields({
    source: "test",
    asOf: "December 2026",
    xy: chain([[[-100, 40.005]], [[-100, 40.03]], [[-100, 40.2]]], 1e5).flat(),
    name: ["Old Plant", "Rail Yard Lot", "Far Away Mill"],
    city: ["Testville", "Testville", "Elsewhere"],
    st: ["TS", "TS", "TS"],
  });
  const near = brownfieldsNear(b, -100, 40)!;
  assert.equal(near.within1, 1);
  assert.equal(near.within3, 2);
  assert.equal(near.nearest!.name, "Old Plant");
  assert.match(brownfieldLine(siteWith({ brownfields: near })), /^EPA brownfields \(December 2026\): 1 within 1 mile and 2 within 3 miles; nearest is Old Plant/);
  assert.deepEqual(brownfieldsNear(b, -90, 40), { within1: 0, within3: 0, nearest: null });
});

test("the site report carries rail and brownfields when the files are loaded", () => {
  const data = { ...makeAtlas(), rail: decodeRail(railFile) };
  const r = analyzeSite(data, -99.98, 40.5, 25);
  assert.equal(r.rail!.line!.owner, "UP");
  assert.equal(r.brownfields, null);
});

function siteWith(extra: Partial<ReturnType<typeof analyzeSite>>) {
  return { ...analyzeSite(makeAtlas(), -100, 40, 25), ...extra };
}
