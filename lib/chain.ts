import { nearestOnPolyline } from "./score";

// Lines stored the way scripts/build_rail.py and scripts/build_gas.py write them: pieces of up to
// 64 points as 1e-4 degree integers in one delta chain (each piece starts from the last point of
// the piece before), grouped by `runs`. Decoded once, with a grid index for nearest lookups.

export type ChainPiece = { group: number; coords: number[]; minX: number; minY: number; maxX: number; maxY: number };
export type ChainLines = { pieces: ChainPiece[]; grid: Map<string, number[]> };
export type ChainHit = { i: number; mi: number; lon: number; lat: number };

const CELL = 0.1; // lookup grid, about 7 miles
const MAX_RINGS = 15; // search out to about 60 miles, the cap the models use

export function decodeChain(c: number[][], runs: number[], scale = 1e4): ChainLines {
  const grid = new Map<string, number[]>();
  const groupOf: number[] = [];
  runs.forEach((n, g) => {
    for (let k = 0; k < n; k++) groupOf.push(g);
  });
  let x = 0, y = 0;
  const pieces = c.map((d, i) => {
    const coords: number[] = [];
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (let k = 0; k < d.length; k += 2) {
      x += d[k];
      y += d[k + 1];
      const lon = x / scale, lat = y / scale;
      coords.push(lon, lat);
      if (lon < minX) minX = lon;
      if (lat < minY) minY = lat;
      if (lon > maxX) maxX = lon;
      if (lat > maxY) maxY = lat;
    }
    for (let gx = Math.floor(minX / CELL); gx <= Math.floor(maxX / CELL); gx++)
      for (let gy = Math.floor(minY / CELL); gy <= Math.floor(maxY / CELL); gy++) {
        const key = `${gx},${gy}`;
        const list = grid.get(key);
        if (list) list.push(i);
        else grid.set(key, [i]);
      }
    return { group: groupOf[i], coords, minX, minY, maxX, maxY };
  });
  return { pieces, grid };
}

// Nearest piece, searching rings of grid cells outward until nothing closer can be left.
// Same flat distance as python/poprocks/atlas.py, so the models see the same number.
export function nearestPiece(lines: ChainLines, lon: number, lat: number): ChainHit | null {
  const kx = Math.cos((lat * Math.PI) / 180);
  const cx = Math.floor(lon / CELL), cy = Math.floor(lat / CELL);
  const seen = new Set<number>();
  let best = null as ChainHit | null;
  for (let r = 0; r <= MAX_RINGS; r++) {
    for (let dx = -r; dx <= r; dx++)
      for (let dy = -r; dy <= r; dy++) {
        if (Math.max(Math.abs(dx), Math.abs(dy)) !== r) continue;
        for (const i of lines.grid.get(`${cx + dx},${cy + dy}`) ?? []) {
          if (seen.has(i)) continue;
          seen.add(i);
          const hit = nearestOnPolyline(lines.pieces[i].coords, lon, lat);
          if (!best || hit.mi < best.mi) best = { i, ...hit };
        }
      }
    // Cells not yet searched are at least r cells away.
    if (best && best.mi <= r * CELL * 69 * kx) break;
  }
  return best;
}

// [[lon, lat], ...] for a piece, for map layers.
export function pieceCoords(p: ChainPiece): [number, number][] {
  const out: [number, number][] = [];
  for (let k = 0; k < p.coords.length; k += 2) out.push([p.coords[k], p.coords[k + 1]]);
  return out;
}
