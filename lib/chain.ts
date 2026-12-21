import { lineGrid, nearestLineIn, type LineGrid, type LineHit } from "./near";

// Lines stored the way scripts/build_rail.py and scripts/build_gas.py write them: pieces of up to
// 64 points as 1e-4 degree integers in one delta chain (each piece starts from the last point of
// the piece before), grouped by `runs`. Decoded once, with a grid index for nearest lookups.

export type ChainPiece = { group: number; coords: number[]; minX: number; minY: number; maxX: number; maxY: number };
export type ChainLines = { pieces: ChainPiece[]; grid: LineGrid };
export type ChainHit = LineHit;

const REACH_MI = 75; // a little past 60 miles, the cap the models use

export function decodeChain(c: number[][], runs: number[], scale = 1e4): ChainLines {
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
    return { group: groupOf[i], coords, minX, minY, maxX, maxY };
  });
  return { pieces, grid: lineGrid(pieces.map((p) => p.coords), 0.1) };
}

// Nearest piece. Same flat distance as python/poprocks/atlas.py, so the models see the same number.
export function nearestPiece(lines: ChainLines, lon: number, lat: number): ChainHit | null {
  return nearestLineIn(lines.grid, lon, lat, REACH_MI);
}

// [[lon, lat], ...] for a piece, for map layers.
export function pieceCoords(p: ChainPiece): [number, number][] {
  const out: [number, number][] = [];
  for (let k = 0; k < p.coords.length; k += 2) out.push([p.coords[k], p.coords[k + 1]]);
  return out;
}
