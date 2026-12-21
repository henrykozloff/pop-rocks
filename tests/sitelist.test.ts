import { test } from "node:test";
import assert from "node:assert/strict";
import { coords, MAX_SITES, parseCsv, parseSiteList, rankSites, rankedCsv } from "../lib/sitelist";
import { blindTestText, type BlindTest } from "../lib/model";
import { makeAtlas, north } from "./fixtures";

test("parseCsv reads quotes, commas inside quotes and Windows line ends", () => {
  const rows = parseCsv('name,address\r\n"Plant, east","12 Main St, Dayton, OH"\r\n"Say ""hi""",x\r\n');
  assert.deepEqual(rows, [
    ["name", "address"],
    ["Plant, east", "12 Main St, Dayton, OH"],
    ['Say "hi"', "x"],
  ]);
});

test("parseCsv reads tab separated files pasted from a spreadsheet", () => {
  assert.deepEqual(parseCsv("lat\tlon\n40.1\t-100.2"), [
    ["lat", "lon"],
    ["40.1", "-100.2"],
  ]);
});

test("coords keeps the lower 48, swaps lon first pairs and adds a missing minus sign", () => {
  assert.deepEqual(coords(40.73, -73.92), { lat: 40.73, lon: -73.92 });
  assert.deepEqual(coords(-73.92, 40.73), { lat: 40.73, lon: -73.92 });
  assert.deepEqual(coords(40.73, 73.92), { lat: 40.73, lon: -73.92 });
  assert.equal(coords(51.5, -0.12), null); // London
  assert.equal(coords(null, -73.92), null);
});

test("a header with lat and lon gives placed sites, with the name column as the label", () => {
  const { sites, note } = parseSiteList("Site Name,Latitude,Longitude\nMaspeth,40.73,-73.925\nNorth lot,40.75,-73.9");
  assert.equal(note, null);
  assert.deepEqual(sites, [
    { row: 2, name: "Maspeth", address: null, lon: -73.925, lat: 40.73 },
    { row: 3, name: "North lot", address: null, lon: -73.9, lat: 40.75 },
  ]);
});

test("street, city, state and zip columns join into one address to look up", () => {
  const { sites } = parseSiteList("street,city,state,zip\n55-05 43rd St,Maspeth,NY,11378");
  assert.equal(sites[0].address, "55-05 43rd St, Maspeth, NY, 11378");
  assert.equal(sites[0].lat, null);
  assert.equal(sites[0].name, "55-05 43rd St");
});

test("coordinates win over the address when a row has both", () => {
  const { sites } = parseSiteList("name,address,lat,lon\nDepot,1 Main St,40.5,-100.5");
  assert.equal(sites[0].lat, 40.5);
  assert.equal(sites[0].address, "1 Main St");
});

test("with no header, two numbers are coordinates and anything else is an address", () => {
  const { sites } = parseSiteList("40.5,-100.5\n1200 Industrial Pkwy, Dallas, TX\n\"40.6, -100.6\"");
  assert.equal(sites.length, 3);
  assert.deepEqual([sites[0].lat, sites[0].lon, sites[0].address], [40.5, -100.5, null]);
  assert.equal(sites[1].address, "1200 Industrial Pkwy, Dallas, TX");
  assert.deepEqual([sites[2].lat, sites[2].lon], [40.6, -100.6]);
});

test("explains empty files and files with no usable column, and caps long lists", () => {
  assert.equal(parseSiteList("").sites.length, 0);
  assert.match(parseSiteList("").note ?? "", /empty/);
  assert.match(parseSiteList("name,owner\nA,B").note ?? "", /lat and lon/);
  const many = ["lat,lon", ...Array.from({ length: MAX_SITES + 5 }, (_, i) => `40.${i},-100.5`)].join("\n");
  const big = parseSiteList(many);
  assert.equal(big.sites.length, MAX_SITES);
  assert.match(big.note ?? "", /first 200/);
});

// One 230 kV substation at the center. A site on top of it is a good factory site, one 4 miles
// out is possible at best, and one 40 miles out has no grid nearby.
const center: [number, number] = [-100, 40];
const grid = makeAtlas({
  subs: [{ at: center, kv: 230 }],
  lines: [{ path: [[-100.05, 40], [-99.95, 40]], kv: 230 }],
});
const FACTORY = { use: "factory", mw: 13 } as const;
const site = (row: number, name: string, [lon, lat]: [number, number]) => ({ row, name, address: null, lon, lat });

test("ranks likely yes first, then possible, then unlikely, numbered from 1", async () => {
  const ranked = await rankSites(grid, [site(2, "Far", north(center, 40)), site(3, "Near", center), site(4, "Middle", north(center, 4))], FACTORY);
  assert.deepEqual(
    ranked.map((r) => [r.n, r.name, r.answer.level]),
    [
      [1, "Near", "yes"],
      [2, "Middle", "maybe"],
      [3, "Far", "no"],
    ],
  );
});

test("the ranked CSV names the source and date in its headers and lists sites that were not found", async () => {
  const ranked = await rankSites(grid, [site(2, "Near", center)], FACTORY);
  const csv = rankedCsv(grid, ranked, [{ input: { row: 3, name: "Lost", address: "1 Nowhere Rd", lon: null, lat: null }, why: "Address not found" }], FACTORY);
  const [head, first, last] = csv.split("\n");
  assert.match(head, /Industrial price, cents per kWh \(EIA-861, 2025\)/);
  assert.match(head, /Nearest substation, mi \(OpenStreetMap, Dec 2026\)/);
  assert.match(first, /^"1","Near"/);
  assert.match(first, /"Not published"/); // no spare capacity on the fake grid, said plainly
  assert.match(last, /"Lost","1 Nowhere Rd","","","Address not found"/);
});

test("the blind test reads as one plain sentence", () => {
  const b: BlindTest = { target: "factory", kind: "factory", algo: "xgboost", pairs: 86, picks: 90, picksReal: 87, picksChance: 22, topFifth: 77, realSites: 2400, regions: 9 };
  assert.equal(blindTestText(b), "in 9 regions it never trained on, 87 of its 90 top picks were real factories, against about 22 for random picks");
});
