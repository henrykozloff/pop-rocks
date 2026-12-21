import { test } from "node:test";
import assert from "node:assert/strict";
import { decodeGas, gasAt } from "../lib/gas";
import { decodePorts, portNear, portText } from "../lib/ports";
import { laborAt, laborLine, lqText, vsUs, type LaborFile } from "../lib/labor";
import { decodeParcels, parcelLine, parcelsNear } from "../lib/parcels";
import { gasLine, highwayLine, portLine } from "../lib/summary";
import { analyzeSite } from "../lib/score";
import { chainOf, makeAtlas } from "./fixtures";

// A Transco interstate line running north at lon -100.
const gasFile = {
  source: "test",
  asOf: "2020",
  url: "",
  kinds: { Interstate: "interstate pipeline" },
  names: ["Transcontinental Gas Pipeline Co"],
  groups: [["Interstate", 0]] as [string, number][],
  runs: [1],
  c: chainOf([[[-100, 39], [-100, 41]]]),
};

test("gas finds the nearest pipeline and says when none is close", () => {
  const gas = decodeGas(gasFile);
  const hit = gasAt(gas, -99.9, 40)!;
  assert.equal(hit.operator, "Transcontinental Gas Pipeline Co");
  assert.equal(hit.kind, "interstate pipeline");
  assert.ok(Math.abs(hit.mi - 0.1 * 69 * Math.cos((40 * Math.PI) / 180)) < 0.05);
  assert.equal(gasAt(gas, -90, 40), null); // over 60 miles away
  assert.equal(gasAt(undefined, -100, 40), undefined); // no file: the report hides the row
});

// One square port area 0.2 degrees across with its corner at (-95, 29.5), as 1e-4 degree deltas.
const square = (x: number, y: number, w: number) => {
  const pts = [[x, y], [x + w, y], [x + w, y + w], [x, y + w], [x, y]].map(([a, b]) => [Math.round(a * 1e4), Math.round(b * 1e4)]);
  return pts.flatMap(([a, b], i) => (i ? [a - pts[i - 1][0], b - pts[i - 1][1]] : [a, b]));
};
const portsFile = {
  source: "test",
  url: "",
  asOf: "2023",
  ports: [
    [1, "Houston Port Authority, TX", "Coastal", 309531236, 200000000, 100000000, 100000000],
    [40, "Galveston, TX", "Coastal", 12954272, 5194751, 1835652, 3359099],
  ] as [number, string, string, number, number, number, number][],
  shapes: [[0, square(-95, 29.5, 0.2)], [1, square(-94.8, 29.2, 0.1)]],
};

test("ports measure to the edge of the port area, and zero inside it", () => {
  const ports = decodePorts(portsFile);
  const inside = portNear(ports, -94.9, 29.6)!;
  assert.equal(inside.name, "Houston Port Authority, TX");
  assert.equal(inside.inside, true);
  assert.equal(inside.mi, 0);
  const west = portNear(ports, -95.1, 29.6)!;
  assert.equal(west.inside, false);
  assert.ok(Math.abs(west.mi - 0.1 * 69 * Math.cos((29.6 * Math.PI) / 180)) < 0.1);
  assert.equal(portText(inside), "Houston Port Authority, TX, a seaport ranked 1st in the US by cargo (310 million tons in 2023)");
  assert.match(portText({ ...inside, rank: 12 }), /ranked 12th/);
});

const laborFile: LaborFile = {
  source: "test",
  url: "",
  asOf: "2026 Q2",
  fields: ["mfg_jobs", "mfg_wage", "mfg_lq", "wh_jobs", "wh_wage", "wh_lq", "tr_jobs", "tr_wage", "tr_lq", "all_jobs", "all_wage"],
  us: { manufacturing: { jobs: 12573267, wage: 1759 }, warehousing: { jobs: 1928039, wage: 1066 }, trucking: { jobs: 1458968, wage: 1359 }, all: { jobs: 134832964, wage: 1500 } },
  counties: {
    "Marion|IN": [56105, 2211, 1.13, 7938, 1090, 1.04, 9931, 1474, 1.73, 546858, 1491],
    "Hidden|TS": [null, null, null, 120, 900, 0.5, null, null, null, 4000, 800],
  },
};

test("labor reads the county row, keeps hidden values hidden and compares pay with the US", () => {
  const m = laborAt(laborFile, "Marion County, IN")!;
  assert.equal(m.rows[0].name, "Manufacturing");
  assert.equal(m.rows[0].jobs, 56105);
  assert.equal(m.rows[2].lq, 1.73);
  assert.equal(m.rows[3].lq, null);
  assert.equal(vsUs(2211, 1759), "26% above the US average");
  assert.equal(vsUs(1500, 1500), "about the US average");
  assert.equal(lqText(1.73), "1.7 times the US share of jobs");
  assert.equal(lqText(1.02), "about the US share of jobs");
  assert.equal(laborAt(laborFile, "Nowhere County, TS"), null);
  const hidden = laborLine(laborAt(laborFile, "Hidden County, TS"));
  assert.match(hidden, /manufacturing: not disclosed by BLS/);
  assert.match(hidden, /warehousing 120 jobs at \$900 a week/);
});

// Two industrial parcels in New Jersey, a quarter mile and two miles east of the site.
const SITE: [number, number] = [-74.1, 40.7];
const mi = (m: number) => m / (69.17 * Math.cos((40.7 * Math.PI) / 180));
const pts = [[SITE[0] + mi(0.25), SITE[1]], [SITE[0] + mi(2), SITE[1]]].map(([x, y]) => [Math.round(x * 1e5), Math.round(y * 1e5)]);
const parcelsFile = {
  source: "test",
  asOf: "December 2026",
  covers: { states: ["NJ"], counties: ["Allegheny County, PA"] },
  uses: ["Industrial property", "Warehouse"],
  towns: ["Kearny Town"],
  xy: pts.flatMap(([a, b], i) => (i ? [a - pts[i - 1][0], b - pts[i - 1][1]] : [a, b])),
  acres: [12.4, 3],
  use: [1, 0],
  town: [0, 0],
  address: ["1 Industrial Ave", ""],
};

test("parcels count industrial land within a mile, only where a parcel file covers the county", () => {
  const pc = decodeParcels(parcelsFile);
  const near = parcelsNear(pc, SITE[0], SITE[1], "Hudson County, NJ")!;
  assert.equal(near.covered, true);
  assert.equal(near.within1, 1);
  assert.equal(near.nearest?.address, "1 Industrial Ave");
  assert.match(parcelLine(near), /within 1 mile: 1 \(12 acres in all\)\. Nearest: warehouse, 12 acres at 1 Industrial Ave, Kearny Town, 0\.2 mi away/);
  const elsewhere = parcelsNear(pc, SITE[0], SITE[1], "Kings County, NY")!;
  assert.equal(elsewhere.covered, false);
  assert.match(parcelLine(elsewhere), /no county parcel file/);
});

test("the site report carries the freeway, gas and port lines for the memo", () => {
  const data = makeAtlas({ highways: [{ name: "I-35", path: [[-100.1, 39], [-100.1, 41]] }] });
  data.gas = decodeGas(gasFile);
  data.ports = decodePorts(portsFile);
  const r = analyzeSite(data, -100, 40, 25);
  assert.equal(r.highway?.name, "I-35");
  assert.match(highwayLine(r), /^Nearest interstate or freeway \(FHWA, 2025\): 5\.3 mi, I-35$/);
  assert.match(gasLine(r), /Transcontinental Gas Pipeline Co \(interstate pipeline, EIA 2020 map/);
  assert.match(portLine(r), /^Nearest principal port \(Army Corps of Engineers\): Houston Port Authority, TX, a seaport ranked 1st/);
  assert.equal(r.labor, null);
});
