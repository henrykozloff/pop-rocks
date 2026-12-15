import type { FeatureCollection, LineString } from "geojson";
import { decodeChain, nearestPiece, pieceCoords, type ChainLines } from "./chain";

// Interstates, freeways and expressways from public/data/highways.json (built by
// scripts/build_highways.py from the FHWA National Highway System). The site models measure
// "miles to the nearest freeway" from the same file (python/poprocks/atlas.py).

type HighwaysFile = {
  source: string;
  url: string;
  asOf: string;
  classes: Record<string, string>;
  names: string[];
  groups: [fclass: number, name: number][];
  runs: number[];
  c: number[][];
};

export type Highways = { source: string; asOf: string; index: ChainLines; routes: { name: string; interstate: boolean }[] };
export type SiteHighway = { name: string; mi: number; lon: number; lat: number };

export function decodeHighways(c: HighwaysFile): Highways {
  return {
    source: c.source,
    asOf: c.asOf,
    index: decodeChain(c.c, c.runs),
    routes: c.groups.map(([fclass, n]) => ({ name: c.names[n], interstate: fclass === 1 })),
  };
}

export function highwayNear(hw: Highways, lon: number, lat: number): SiteHighway | null {
  const hit = nearestPiece(hw.index, lon, lat);
  if (!hit) return null;
  const route = hw.routes[hw.index.pieces[hit.i].group];
  return { name: route.name === "Unnamed freeway" ? "" : route.name, mi: hit.mi, lon: hit.lon, lat: hit.lat };
}

export function highwaysGeojson(hw: Highways): FeatureCollection<LineString, { name: string; ex: number }> {
  return {
    type: "FeatureCollection",
    features: hw.index.pieces.map((p) => {
      const r = hw.routes[p.group];
      return { type: "Feature", properties: { name: r.name, ex: r.interstate ? 1 : 0 }, geometry: { type: "LineString", coordinates: pieceCoords(p) } };
    }),
  };
}
