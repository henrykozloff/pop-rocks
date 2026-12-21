// Finds what is close to a spot without checking the whole country. Points and lines are dropped
// into a grid of cells once, and a lookup only opens the cells around the spot, working outward.
// Building it takes a moment the first time a layer is used, then every lookup is close to instant.

export const MI_PER_DEG = 69;

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

export function milesBetween(lon1: number, lat1: number, lon2: number, lat2: number) {
  const r = 3958.8;
  const toRad = Math.PI / 180;
  const dLat = (lat2 - lat1) * toRad;
  const dLon = (lon2 - lon1) * toRad;
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * toRad) * Math.cos(lat2 * toRad) * Math.sin(dLon / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(a));
}

// Nearest point on a polyline (flat [x0,y0,x1,y1,...]) using a local flat projection.
export function nearestOnPolyline(coords: number[], lon: number, lat: number) {
  const kx = Math.cos((lat * Math.PI) / 180);
  let best = Infinity, bx = 0, by = 0;
  for (let i = 0; i < coords.length - 2; i += 2) {
    const ax = (coords[i] - lon) * kx, ay = coords[i + 1] - lat;
    const cx = (coords[i + 2] - lon) * kx, cy = coords[i + 3] - lat;
    const dx = cx - ax, dy = cy - ay;
    const len = dx * dx + dy * dy;
    const t = len ? clamp01(-(ax * dx + ay * dy) / len) : 0;
    const px = ax + t * dx, py = ay + t * dy;
    const d = px * px + py * py;
    if (d < best) {
      best = d;
      bx = px / kx + lon;
      by = py + lat;
    }
  }
  return { mi: Math.sqrt(best) * MI_PER_DEG, lon: bx, lat: by };
}

type Cells = Map<number, number[]>;
const keyOf = (cx: number, cy: number) => cx * 100003 + cy;

function put(cells: Cells, key: number, i: number) {
  const list = cells.get(key);
  if (list) list.push(i);
  else cells.set(key, [i]);
}

// Every item in the ring of cells exactly r cells out from the middle one
function eachInRing(cells: Cells, cx: number, cy: number, r: number, visit: (i: number) => void) {
  for (let dx = -r; dx <= r; dx++) {
    const step = Math.abs(dx) === r ? 1 : Math.max(1, 2 * r);
    for (let dy = -r; dy <= r; dy += step) for (const i of cells.get(keyOf(cx + dx, cy + dy)) ?? []) visit(i);
  }
}

// ---------- points ----------

export type PointGrid<T> = { items: T[]; at: (item: T) => number[]; cells: Cells; cell: number };

export function pointGrid<T>(items: T[], at: (item: T) => number[], cell = 0.1): PointGrid<T> {
  const cells: Cells = new Map();
  items.forEach((item, i) => {
    const [x, y] = at(item);
    put(cells, keyOf(Math.floor(x / cell), Math.floor(y / cell)), i);
  });
  return { items, at, cells, cell };
}

// Visits every point within a number of miles
export function eachWithin<T>(g: PointGrid<T>, lon: number, lat: number, mi: number, visit: (item: T, mi: number) => void) {
  const dy = mi / MI_PER_DEG;
  const dx = dy / Math.cos((lat * Math.PI) / 180);
  for (let cx = Math.floor((lon - dx) / g.cell); cx <= Math.floor((lon + dx) / g.cell); cx++)
    for (let cy = Math.floor((lat - dy) / g.cell); cy <= Math.floor((lat + dy) / g.cell); cy++)
      for (const i of g.cells.get(keyOf(cx, cy)) ?? []) {
        const [x, y] = g.at(g.items[i]);
        const d = milesBetween(lon, lat, x, y);
        if (d <= mi) visit(g.items[i], d);
      }
}

// ---------- lines ----------

export type LineGrid = { lines: number[][]; cells: Cells; cell: number };

export function lineGrid(lines: number[][], cell = 0.25): LineGrid {
  const cells: Cells = new Map();
  lines.forEach((c, i) => {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (let k = 0; k < c.length; k += 2) {
      minX = Math.min(minX, c[k]);
      maxX = Math.max(maxX, c[k]);
      minY = Math.min(minY, c[k + 1]);
      maxY = Math.max(maxY, c[k + 1]);
    }
    for (let cx = Math.floor(minX / cell); cx <= Math.floor(maxX / cell); cx++)
      for (let cy = Math.floor(minY / cell); cy <= Math.floor(maxY / cell); cy++) put(cells, keyOf(cx, cy), i);
  });
  return { lines, cells, cell };
}

export type LineHit = { i: number; mi: number; lon: number; lat: number };

// The nearest line, or null when there is none within maxMi
export function nearestLineIn(g: LineGrid, lon: number, lat: number, maxMi: number): LineHit | null {
  const cx = Math.floor(lon / g.cell), cy = Math.floor(lat / g.cell);
  const cellMi = g.cell * MI_PER_DEG * Math.cos((lat * Math.PI) / 180);
  const seen = new Set<number>();
  let best = null as LineHit | null;
  for (let r = 0; r * cellMi <= maxMi + cellMi; r++) {
    eachInRing(g.cells, cx, cy, r, (i) => {
      if (seen.has(i)) return;
      seen.add(i);
      const hit = nearestOnPolyline(g.lines[i], lon, lat);
      if (!best || hit.mi < best.mi) best = { i, ...hit };
    });
    // Anything in the next ring out is at least r cells away
    if (best && best.mi <= r * cellMi) break;
  }
  return best && best.mi <= maxMi ? best : null;
}

// Builds something from a layer once and keeps it for as long as the layer is around
export function once<K extends object, V>(build: (k: K) => V) {
  const kept = new WeakMap<K, V>();
  return (k: K) => {
    let v = kept.get(k);
    if (v === undefined) {
      v = build(k);
      kept.set(k, v);
    }
    return v;
  };
}
