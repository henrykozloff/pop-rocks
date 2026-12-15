import type { FeatureCollection, Point } from "geojson";
import { milesBetween } from "./score";

// EPA brownfields: properties assessed or cleaned up with EPA brownfield grants, from
// public/data/brownfields.json (built by scripts/build_brownfields.py from EPA's ACRES records
// in the Facility Registry Service). Old industrial land is often the cheapest place to put a
// factory or depot, and a cleanup grant may already have paid for the site study.

type CompactBrownfields = { source: string; asOf: string; xy: number[]; name: string[]; city: string[]; st: string[] };
export type Brownfield = { lon: number; lat: number; name: string; city: string; state: string };
export type Brownfields = { source: string; asOf: string; sites: Brownfield[]; grid: Map<string, number[]> };
export type SiteBrownfields = { within1: number; within3: number; nearest: (Brownfield & { mi: number }) | null };

const CELL = 0.05; // lookup grid, about 3 miles

// xy is one delta chain of 1e-5 degree integers: each point is relative to the one before.
export function decodeBrownfields(c: CompactBrownfields): Brownfields {
  const grid = new Map<string, number[]>();
  let x = 0, y = 0;
  const sites = c.name.map((name, i) => {
    x += c.xy[2 * i];
    y += c.xy[2 * i + 1];
    const s = { lon: x / 1e5, lat: y / 1e5, name, city: c.city[i], state: c.st[i] };
    const key = `${Math.floor(s.lon / CELL)},${Math.floor(s.lat / CELL)}`;
    const list = grid.get(key);
    if (list) list.push(i);
    else grid.set(key, [i]);
    return s;
  });
  return { source: c.source, asOf: c.asOf, sites, grid };
}

// Brownfields within 1 and 3 miles, and the nearest one within 3 miles.
export function brownfieldsNear(b: Brownfields | undefined, lon: number, lat: number): SiteBrownfields | null {
  if (!b) return null;
  const cx = Math.floor(lon / CELL), cy = Math.floor(lat / CELL);
  const out: SiteBrownfields = { within1: 0, within3: 0, nearest: null };
  for (let dx = -2; dx <= 2; dx++)
    for (let dy = -2; dy <= 2; dy++)
      for (const i of b.grid.get(`${cx + dx},${cy + dy}`) ?? []) {
        const s = b.sites[i];
        const mi = milesBetween(lon, lat, s.lon, s.lat);
        if (mi > 3) continue;
        out.within3++;
        if (mi <= 1) out.within1++;
        if (!out.nearest || mi < out.nearest.mi) out.nearest = { ...s, mi };
      }
  return out;
}

export function brownfieldsGeojson(b: Brownfields): FeatureCollection<Point, { name: string; city: string; state: string }> {
  return {
    type: "FeatureCollection",
    features: b.sites.map((s) => ({ type: "Feature", properties: { name: s.name, city: s.city, state: s.state }, geometry: { type: "Point", coordinates: [s.lon, s.lat] } })),
  };
}

