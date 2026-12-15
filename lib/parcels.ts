import type { FeatureCollection, Point } from "geojson";
import { milesBetween } from "./score";

// Industrial parcels on the tax roll, where the county or state publishes them: New Jersey
// (property class 4B) and Allegheny County, PA. From public/data/parcels.json, built by
// scripts/build_parcels.py. One point per parcel, with its acreage, address, town and use.

type ParcelsFile = {
  source: string;
  asOf: string;
  covers: { states: string[]; counties: string[] };
  uses: string[];
  towns: string[];
  xy: number[];
  acres: number[];
  use: number[];
  town: number[];
  address: string[];
};

export type Parcel = { lon: number; lat: number; acres: number; use: string; town: string; address: string };
export type Parcels = { source: string; asOf: string; covers: ParcelsFile["covers"]; parcels: Parcel[]; grid: Map<string, number[]> };
// covered is false where Pop Rocks has no parcel file for the county.
export type SiteParcels = { covered: boolean; within1: number; acres1: number; nearest: (Parcel & { mi: number }) | null; source: string };

const CELL = 0.02; // lookup grid, about a mile

export function decodeParcels(c: ParcelsFile): Parcels {
  const grid = new Map<string, number[]>();
  let x = 0, y = 0;
  const parcels = c.acres.map((acres, i) => {
    x += c.xy[2 * i];
    y += c.xy[2 * i + 1];
    const p = { lon: x / 1e5, lat: y / 1e5, acres, use: c.uses[c.use[i]], town: c.towns[c.town[i]], address: c.address[i] };
    const key = `${Math.floor(p.lon / CELL)},${Math.floor(p.lat / CELL)}`;
    const list = grid.get(key);
    if (list) list.push(i);
    else grid.set(key, [i]);
    return p;
  });
  return { source: c.source, asOf: c.asOf, covers: c.covers, parcels, grid };
}

// county is the app's "Name County, ST".
export function parcelsNear(pc: Parcels | undefined, lon: number, lat: number, county: string | null): SiteParcels | null {
  if (!pc) return null;
  const st = county?.slice(-2) ?? "";
  const covered = !!county && (pc.covers.states.includes(st) || pc.covers.counties.includes(county));
  const out: SiteParcels = { covered, within1: 0, acres1: 0, nearest: null, source: pc.source };
  if (!covered) return out;
  const cx = Math.floor(lon / CELL), cy = Math.floor(lat / CELL);
  for (let dx = -2; dx <= 2; dx++)
    for (let dy = -2; dy <= 2; dy++)
      for (const i of pc.grid.get(`${cx + dx},${cy + dy}`) ?? []) {
        const p = pc.parcels[i];
        const mi = milesBetween(lon, lat, p.lon, p.lat);
        if (mi > 1) continue;
        out.within1++;
        out.acres1 += p.acres;
        if (!out.nearest || mi < out.nearest.mi) out.nearest = { ...p, mi };
      }
  return out;
}

export const fmtAcres = (a: number) => (a >= 10 ? `${Math.round(a).toLocaleString("en-US")} acres` : `${a.toFixed(1)} acres`);

// One fact line for the memo and chat.
export function parcelLine(p: SiteParcels | null | undefined) {
  if (!p) return "";
  if (!p.covered) return "Industrial parcels: no county parcel file in Pop Rocks for this area (New Jersey and Allegheny County, PA only)";
  if (!p.nearest) return "Industrial parcels on the tax roll within 1 mile: none";
  const n = p.nearest;
  return `Industrial parcels on the tax roll within 1 mile: ${p.within1} (${fmtAcres(p.acres1)} in all). Nearest: ${n.use.toLowerCase()}, ${fmtAcres(n.acres)}${n.address ? ` at ${n.address}` : ""}, ${n.town}, ${n.mi < 0.1 ? "under 0.1" : n.mi.toFixed(1)} mi away`;
}

export function parcelsGeojson(pc: Parcels): FeatureCollection<Point, { acres: number; use: string; town: string; address: string }> {
  return {
    type: "FeatureCollection",
    features: pc.parcels.map((p) => ({ type: "Feature", properties: { acres: p.acres, use: p.use, town: p.town, address: p.address }, geometry: { type: "Point", coordinates: [p.lon, p.lat] } })),
  };
}
