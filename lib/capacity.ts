import type { FeatureCollection, Point } from "geojson";

// Spare capacity on SCE's local lines, from SCE's Integration Capacity Analysis map.
// Each point is a ~300 m cell on one circuit with the most new load (MW) that
// stretch of line can take without upgrades. Covers SCE's area only.

type CompactCapacity = { source: string; step: number; circuits: [string, number, number, string][]; subs: string[]; x: number[]; y: number[]; mw: number[]; c: number[] };

export type CapPoint = { lon: number; lat: number; mw: number; circuit: string; kv: number; sub: string; subKv: string };
export type Capacity = { source: string; points: CapPoint[]; grid: Map<string, number[]>; cell: number };
export type CapProps = { mw: number; circuit: string; kv: number };

const CELL = 0.02; // lookup grid, about 2 km

export function decodeCapacity(c: CompactCapacity): Capacity {
  const points: CapPoint[] = c.x.map((x, i) => {
    const [circuit, kv, si, subKv] = c.circuits[c.c[i]];
    return { lon: x * c.step, lat: c.y[i] * c.step, mw: c.mw[i] / 10, circuit, kv, sub: c.subs[si], subKv };
  });
  const grid = new Map<string, number[]>();
  points.forEach((p, i) => {
    const k = `${Math.floor(p.lon / CELL)},${Math.floor(p.lat / CELL)}`;
    const list = grid.get(k);
    if (list) list.push(i);
    else grid.set(k, [i]);
  });
  return { source: c.source, points, grid, cell: CELL };
}

export function capacityGeojson(cap: Capacity): FeatureCollection<Point, CapProps> {
  return {
    type: "FeatureCollection",
    features: cap.points.map((p) => ({ type: "Feature", properties: { mw: p.mw, circuit: p.circuit, kv: p.kv }, geometry: { type: "Point", coordinates: [p.lon, p.lat] } })),
  };
}

export type CapacityHit = CapPoint & { mi: number };
export type SiteCapacity = { nearest: CapacityHit; best: CapacityHit } | null;

// Nearest SCE line point, and the one with the most spare load within half a mile.
// Null when the site is outside SCE's data (more than a mile from any point).
export function capacityAt(cap: Capacity | undefined, lon: number, lat: number): SiteCapacity {
  if (!cap) return null;
  const kx = Math.cos((lat * Math.PI) / 180);
  const cx = Math.floor(lon / cap.cell), cy = Math.floor(lat / cap.cell);
  let nearest: CapacityHit | null = null;
  let best: CapacityHit | null = null;
  for (let dx = -1; dx <= 1; dx++)
    for (let dy = -1; dy <= 1; dy++) {
      for (const i of cap.grid.get(`${cx + dx},${cy + dy}`) ?? []) {
        const p = cap.points[i];
        const mi = Math.hypot((p.lon - lon) * kx, p.lat - lat) * 69;
        if (!nearest || mi < nearest.mi) nearest = { ...p, mi };
        if (mi <= 0.5 && (!best || p.mw > best.mw || (p.mw === best.mw && mi < best.mi))) best = { ...p, mi };
      }
    }
  if (!nearest || nearest.mi > 1) return null;
  return { nearest, best: best ?? nearest };
}

export function fmtCap(mw: number) {
  return mw >= 10 ? `${Math.round(mw)} MW` : `${mw.toFixed(1).replace(/\.0$/, "")} MW`;
}
