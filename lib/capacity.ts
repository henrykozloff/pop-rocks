import type { FeatureCollection, Point } from "geojson";

// Spare capacity on local lines, from each utility's own load capacity map (built by
// scripts/build_capacity.py). Each point is a ~300 m cell on one circuit with the most new
// load (MW) that stretch of line can take without upgrades. Only utilities that publish
// these numbers are covered: SCE, Con Edison, National Grid (upstate New York and Massachusetts)
// and Rhode Island Energy today. MA and RI publish MVA, converted to MW at a 0.9 power factor.

export type CapUtility = { id: string; name: string; source: string; url: string };
type CompactCapacity = {
  utilities?: CapUtility[];
  source?: string; // older single-utility (SCE) files
  step: number;
  circuits: ([string, number, number, string] | [string, number, number, string, number])[];
  subs: string[];
  x: number[];
  y: number[];
  mw: number[];
  c: number[];
};

export type CapPoint = { lon: number; lat: number; mw: number; circuit: string; kv: number; sub: string; subKv: string; utility: CapUtility };
export type Capacity = { utilities: CapUtility[]; points: CapPoint[]; grid: Map<string, number[]>; cell: number };
export type CapProps = { mw: number; circuit: string; kv: number; utility: string };

const CELL = 0.02; // lookup grid, about 2 km

const SCE: CapUtility = { id: "SCE", name: "Southern California Edison", source: "SCE Integration Capacity Analysis", url: "https://drpep.sce.com/drpep/" };

export function decodeCapacity(c: CompactCapacity): Capacity {
  const utilities = c.utilities ?? [{ ...SCE, source: c.source ?? SCE.source }];
  const points: CapPoint[] = c.x.map((x, i) => {
    const [circuit, kv, si, subKv, ui] = c.circuits[c.c[i]];
    return { lon: x * c.step, lat: c.y[i] * c.step, mw: c.mw[i] / 10, circuit, kv, sub: c.subs[si], subKv, utility: utilities[ui ?? 0] };
  });
  const grid = new Map<string, number[]>();
  points.forEach((p, i) => {
    const k = `${Math.floor(p.lon / CELL)},${Math.floor(p.lat / CELL)}`;
    const list = grid.get(k);
    if (list) list.push(i);
    else grid.set(k, [i]);
  });
  return { utilities, points, grid, cell: CELL };
}

export function capacityGeojson(cap: Capacity): FeatureCollection<Point, CapProps> {
  return {
    type: "FeatureCollection",
    features: cap.points.map((p) => ({ type: "Feature", properties: { mw: p.mw, circuit: p.circuit, kv: p.kv, utility: p.utility.id }, geometry: { type: "Point", coordinates: [p.lon, p.lat] } })),
  };
}

export type CapacityHit = CapPoint & { mi: number };
export type SiteCapacity = { nearest: CapacityHit; best: CapacityHit } | null;

// Nearest line point, and the one with the most spare load within half a mile.
// Null when no utility publishes capacity here (more than a mile from any point).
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

// True when the closest reading is also the best one, so there's no need to say it twice
export function sameReading(c: NonNullable<SiteCapacity>) {
  return c.best.circuit === c.nearest.circuit && c.best.mw === c.nearest.mw;
}

export function fmtCap(mw: number) {
  return mw >= 10 ? `${Math.round(mw)} MW` : `${mw.toFixed(1).replace(/\.0$/, "")} MW`;
}
