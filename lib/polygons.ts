// Point in polygon lookups for the polygon files Pop Rocks loads on demand: zoning districts,
// flood zones and water systems. Each file stores polygons as rows of [id, ring, ring, ...]:
// the first ring is the outline, the rest are holes, and each ring is delta encoded integers
// (degrees times scale).

export type PolyRow = (number | number[])[];
export type Poly = { id: number; rings: number[][][]; minX: number; minY: number; maxX: number; maxY: number };
export type PolyIndex = { polys: Poly[]; grid: Map<string, number[]>; cell: number };

export function decodeRing(d: number[], scale = 1e5) {
  const out: number[][] = [];
  let x = 0, y = 0;
  for (let i = 0; i < d.length; i += 2) {
    x += d[i];
    y += d[i + 1];
    out.push([x / scale, y / scale]);
  }
  return out;
}

// cell is the lookup grid in degrees: small for dense city files, bigger for large polygons.
export function indexPolys(rows: PolyRow[], scale = 1e5, cell = 0.01): PolyIndex {
  const grid = new Map<string, number[]>();
  const polys: Poly[] = rows.map((p, i) => {
    const rings = (p.slice(1) as number[][]).map((r) => decodeRing(r, scale));
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const [x, y] of rings[0]) {
      if (x < minX) minX = x;
      if (y < minY) minY = y;
      if (x > maxX) maxX = x;
      if (y > maxY) maxY = y;
    }
    for (let gx = Math.floor(minX / cell); gx <= Math.floor(maxX / cell); gx++)
      for (let gy = Math.floor(minY / cell); gy <= Math.floor(maxY / cell); gy++) {
        const k = `${gx},${gy}`;
        const list = grid.get(k);
        if (list) list.push(i);
        else grid.set(k, [i]);
      }
    return { id: p[0] as number, rings, minX, minY, maxX, maxY };
  });
  return { polys, grid, cell };
}

export function inRing(ring: number[][], x: number, y: number) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

// Every polygon that contains the point, in file order.
export function polysAt(ix: PolyIndex, lon: number, lat: number): Poly[] {
  const out: Poly[] = [];
  for (const i of ix.grid.get(`${Math.floor(lon / ix.cell)},${Math.floor(lat / ix.cell)}`) ?? []) {
    const p = ix.polys[i];
    if (lon < p.minX || lon > p.maxX || lat < p.minY || lat > p.maxY) continue;
    if (inRing(p.rings[0], lon, lat) && !p.rings.slice(1).some((h) => inRing(h, lon, lat))) out.push(p);
  }
  return out;
}

// The id of the first polygon that contains the point, or null.
export function polyAt(ix: PolyIndex, lon: number, lat: number): number | null {
  return polysAt(ix, lon, lat)[0]?.id ?? null;
}

export const inBox = (b: number[], lon: number, lat: number) => lon >= b[0] && lon <= b[2] && lat >= b[1] && lat <= b[3];
export const boxesMeet = (a: number[], b: number[]) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1];
