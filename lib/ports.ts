import { indexPolys, inRing, type PolyIndex, type PolyRow } from "./polygons";
import { nearestOnPolyline } from "./score";

// The 150 principal US ports from public/data/ports.json (built by scripts/build_ports.py from the
// U.S. Army Corps of Engineers). Each port is the area the Corps counts cargo in, so distance is
// to the edge of that area, and a site inside it is "in the port area".

type PortsFile = {
  source: string;
  url: string;
  asOf: string;
  ports: [rank: number, name: string, type: string, total: number, foreign: number, imports: number, exports: number][];
  shapes: PolyRow[];
};

export type Port = { rank: number; name: string; type: string; tons: number; foreign: number };
export type Ports = { source: string; url: string; asOf: string; ports: Port[]; index: PolyIndex };
export type SitePort = Port & { mi: number; inside: boolean; asOf: string };

export function decodePorts(c: PortsFile): Ports {
  return {
    source: c.source,
    url: c.url,
    asOf: c.asOf,
    ports: c.ports.map(([rank, name, type, tons, foreign]) => ({ rank, name, type, tons, foreign })),
    index: indexPolys(c.shapes, 1e4, 0.5),
  };
}

// The nearest port area, measured to its edge (0 inside it).
export function portNear(ports: Ports | undefined, lon: number, lat: number): SitePort | null {
  if (!ports) return null;
  const kx = Math.cos((lat * Math.PI) / 180);
  let best: { i: number; mi: number; inside: boolean } | null = null;
  for (const p of ports.index.polys) {
    if (best) {
      // Skip outlines whose box is already farther than the best hit.
      const dx = Math.max(p.minX - lon, 0, lon - p.maxX) * kx;
      const dy = Math.max(p.minY - lat, 0, lat - p.maxY);
      if (Math.hypot(dx, dy) * 69 > best.mi) continue;
    }
    const inside = inRing(p.rings[0], lon, lat) && !p.rings.slice(1).some((h) => inRing(h, lon, lat));
    let mi = inside ? 0 : Infinity;
    if (!inside)
      for (const r of p.rings) {
        const hit = nearestOnPolyline(r.concat([r[0]]).flat(), lon, lat);
        if (hit.mi < mi) mi = hit.mi;
      }
    if (!best || mi < best.mi) best = { i: p.id, mi, inside };
  }
  if (!best) return null;
  return { ...ports.ports[best.i], mi: best.mi, inside: best.inside, asOf: ports.asOf };
}

export const fmtTons = (t: number) => (t >= 1e6 ? `${Math.round(t / 1e6).toLocaleString("en-US")} million tons` : `${Math.round(t / 1e3).toLocaleString("en-US")} thousand tons`);

const KIND: Record<string, string> = { Coastal: "seaport", "Great Lakes": "Great Lakes port", Internal: "river port" };

// "Port of Long Beach, CA, a seaport ranked 6th by cargo (85 million tons in 2023)"
export function portText(p: SitePort) {
  const n = p.rank;
  const th = n % 100 >= 11 && n % 100 <= 13 ? "th" : ["th", "st", "nd", "rd"][n % 10] ?? "th";
  return `${p.name}, a ${KIND[p.type] ?? "port"} ranked ${n}${th} in the US by cargo (${fmtTons(p.tons)} in ${p.asOf})`;
}
