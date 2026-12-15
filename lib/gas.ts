import type { FeatureCollection, LineString } from "geojson";
import { decodeChain, nearestPiece, pieceCoords, type ChainLines } from "./chain";

// Natural gas transmission pipelines from public/data/gas.json (built by scripts/build_gas.py from
// EIA's pipeline map). These are the big interstate and intrastate lines, not the local gas
// company's mains, so they say whether a large gas tap is close, not whether gas service exists.

type CompactGas = {
  source: string;
  asOf: string;
  url: string;
  kinds: Record<string, string>;
  names: string[];
  groups: [kind: string, operator: number][];
  runs: number[];
  c: number[][];
};

export type Gas = { source: string; asOf: string; url: string; index: ChainLines; groups: { kind: string; operator: string }[] };
export type SiteGas = { mi: number; lon: number; lat: number; kind: string; operator: string; asOf: string };

export function decodeGas(c: CompactGas): Gas {
  return {
    source: c.source,
    asOf: c.asOf,
    url: c.url,
    index: decodeChain(c.c, c.runs),
    groups: c.groups.map(([kind, op]) => ({ kind: c.kinds[kind] ?? "pipeline", operator: c.names[op] })),
  };
}

// The nearest pipeline within about 60 miles, null when there is none, undefined without the file.
export function gasAt(gas: Gas | undefined, lon: number, lat: number): SiteGas | null | undefined {
  if (!gas) return undefined;
  const hit = nearestPiece(gas.index, lon, lat);
  if (!hit || hit.mi > 60) return null;
  const g = gas.groups[gas.index.pieces[hit.i].group];
  return { mi: hit.mi, lon: hit.lon, lat: hit.lat, kind: g.kind, operator: g.operator, asOf: gas.asOf };
}

export function gasGeojson(gas: Gas): FeatureCollection<LineString, { operator: string; kind: string }> {
  return {
    type: "FeatureCollection",
    features: gas.index.pieces.map((p) => {
      const g = gas.groups[p.group];
      return { type: "Feature", properties: { operator: g.operator, kind: g.kind }, geometry: { type: "LineString", coordinates: pieceCoords(p) } };
    }),
  };
}
