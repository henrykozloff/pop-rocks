import type { AtlasData } from "./data";
import { eachWithin, once, pointGrid } from "./near";

// Finding a place by what people type: a town, county, state, ZIP code or coordinates. All of it is
// in the data package, so it works offline. Street addresses go to the Census geocoder (lib/geocode.ts).
// Towns and ZIP codes are built by scripts/build_towns.mjs.

export type Town = { name: string; state: string; lon: number; lat: number; pop: number };
export type TownsFile = { source: string; states: string[]; names: string[]; st: number[]; xy: number[]; pop: number[] };

export function decodeTowns(f: TownsFile): Town[] {
  return f.names.map((name, i) => ({ name, state: f.states[f.st[i]], lon: f.xy[2 * i] / 1e4, lat: f.xy[2 * i + 1] / 1e4, pop: f.pop[i] }));
}

const townGrid = once((towns: Town[]) => pointGrid(towns, (t) => [t.lon, t.lat]));

export function nearestTown(towns: Town[], lon: number, lat: number): (Town & { mi: number }) | null {
  for (const reach of [8, 40]) {
    let best: (Town & { mi: number }) | null = null;
    eachWithin(townGrid(towns), lon, lat, reach, (t, mi) => {
      if (!best || mi < best.mi) best = { ...t, mi };
    });
    if (best) return best;
  }
  return null;
}

// Counties are looked up by name in several files, so the name stays "X County" everywhere inside the
// app. Louisiana calls them parishes, and people should read it that way.
export const countyText = (county: string) => county.replace(/ County, LA$/, " Parish, LA");

// What a search can turn up. A state has a box to zoom to instead of a point to check.
export type Found = {
  label: string;
  kind: "town" | "county" | "state" | "zip" | "coords" | "address";
  sub: string;
  lon: number;
  lat: number;
  bounds?: [number, number, number, number];
};

// "40.73, -73.925" or "40.73 -73.925", lat first. Swapped if it only makes sense the other way.
export function parseCoords(q: string): { lon: number; lat: number } | null {
  const m = q.trim().match(/^(-?\d+(?:\.\d+)?)[,\s]+(-?\d+(?:\.\d+)?)$/);
  if (!m) return null;
  let [lat, lon] = [Number(m[1]), Number(m[2])];
  if (Math.abs(lat) > 90) [lat, lon] = [lon, lat];
  return Math.abs(lat) <= 90 && Math.abs(lon) <= 180 ? { lon, lat } : null;
}

// "St. Louis", "Saint Louis" and "st louis" all read the same
const plain = (s: string) =>
  s
    .toLowerCase()
    .replace(/[.'’]/g, "")
    .replace(/[-,\s]+/g, " ")
    .replace(/\bsaint\b/g, "st")
    .replace(/\bfort\b/g, "ft")
    .replace(/\bmount\b/g, "mt")
    .trim();

const townKeys = once((towns: Town[]) => towns.map((t) => plain(t.name)));

type StateRow = { name: string; abbr: string; bounds: [number, number, number, number] };
const stateRows = once((states: AtlasData["states"]): StateRow[] =>
  states.features
    .filter((f) => f.properties.covered)
    .map((f) => {
      const b: StateRow["bounds"] = [Infinity, Infinity, -Infinity, -Infinity];
      const walk = (c: unknown) => {
        if (typeof (c as number[])[0] !== "number") return void (c as unknown[]).forEach(walk);
        const [x, y] = c as number[];
        b[0] = Math.min(b[0], x);
        b[1] = Math.min(b[1], y);
        b[2] = Math.max(b[2], x);
        b[3] = Math.max(b[3], y);
      };
      if ("coordinates" in f.geometry) walk(f.geometry.coordinates);
      return { name: f.properties.name, abbr: f.properties.abbr, bounds: b };
    }),
);

// Split "ashburn va" or "ashburn, virginia" into the name and the state
function splitState(q: string, states: StateRow[]) {
  for (const s of states)
    for (const tail of [s.name.toLowerCase(), s.abbr.toLowerCase()]) if (q.endsWith(` ${tail}`)) return { name: q.slice(0, -tail.length - 1).trim(), state: s.abbr };
  return { name: q, state: null };
}

export function searchPlaces(data: AtlasData, query: string, limit = 7): Found[] {
  const c = parseCoords(query);
  if (c) return [{ label: `${c.lat.toFixed(4)}, ${c.lon.toFixed(4)}`, kind: "coords", sub: "Coordinates", ...c }];
  const q = plain(query);
  if (q.length < 2) return [];
  const states = stateRows(data.states);
  const { name, state } = splitState(q, states);
  const wantsCounty = /\bcounty$/.test(name);
  const out: Found[] = [];

  for (const s of states)
    if (s.abbr.toLowerCase() === q || (q.length > 2 && s.name.toLowerCase().startsWith(q)))
      out.push({ label: s.name, kind: "state", sub: "State", lon: (s.bounds[0] + s.bounds[2]) / 2, lat: (s.bounds[1] + s.bounds[3]) / 2, bounds: s.bounds });

  // Towns come biggest first. An exact name beats a longer one that only starts the same way.
  if (!wantsCounty) {
    const keys = townKeys(data.towns);
    const exact: Town[] = [], starts: Town[] = [], inside: Town[] = [];
    data.towns.forEach((t, i) => {
      if (state && t.state !== state) return;
      if (keys[i] === name) exact.push(t);
      else if (keys[i].startsWith(name)) starts.push(t);
      else if (name.length > 3 && keys[i].includes(` ${name}`)) inside.push(t);
    });
    // A tiny exact match shouldn't push a big city off the top: "san" the hamlet, San Antonio the city
    const ranked = [...exact, ...starts].sort((a, b) => b.pop * (exact.includes(b) ? 20 : 1) - a.pop * (exact.includes(a) ? 20 : 1));
    for (const t of [...ranked, ...inside].slice(0, limit)) out.push({ label: `${t.name}, ${t.state}`, kind: "town", sub: `${t.pop.toLocaleString("en-US")} people`, lon: t.lon, lat: t.lat });
  }
  const county = name.replace(/ county$/, "");
  if (county.length > 2)
    for (const p of data.places) {
      if (p.kind !== "county" || (state && p.state !== state) || !plain(p.name).startsWith(county)) continue;
      out.push({ label: `${p.name}, ${p.state}`, kind: "county", sub: "County", lon: p.lon, lat: p.lat });
      if (out.length >= limit * 2) break;
    }
  return out.slice(0, limit);
}

// ZIP codes live in their own file, loaded the first time someone types five digits
type ZipFile = { cities: string[]; zip: string; city: number[]; xy: number[] };
let zips: Promise<ZipFile | null> | null = null;

export async function findZip(zip: string): Promise<Found | null> {
  zips ??= fetch("data/zips.json")
    .then((r) => (r.ok ? r.json() : null))
    .catch(() => null);
  const f = await zips;
  if (!f) return null;
  let lo = 0, hi = f.city.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const at = f.zip.slice(mid * 5, mid * 5 + 5);
    if (at === zip) return { label: `${zip}, ${f.cities[f.city[mid]]}`, kind: "zip", sub: "ZIP code", lon: f.xy[2 * mid] / 1e3, lat: f.xy[2 * mid + 1] / 1e3 };
    if (at < zip) lo = mid + 1;
    else hi = mid - 1;
  }
  return null;
}
