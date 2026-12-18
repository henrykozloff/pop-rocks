import type { FeatureCollection, Polygon } from "geojson";
import { inBox, indexPolys, polysAt, type PolyIndex, type PolyRow } from "./polygons";

// FEMA 100 year flood zones (Special Flood Hazard Areas) for the ten preset markets, built by
// scripts/build_flood.py from FEMA's National Flood Hazard Layer. One file per market, loaded the
// first time a site or the map needs it. Outside those markets the app says it has no flood map.

export type FloodMarket = { key: string; name: string; bbox: [number, number, number, number] };
type FloodFile = { key: string; name: string; source: string; url: string; asOf: string; scale: number; codes: [zone: string, floodway: number][]; polys: PolyRow[] };
type Market = { file: FloodFile; ix: PolyIndex };

export type SiteFlood =
  | { status: "in"; zone: string; floodway: boolean; text: string; market: string; source: string; url: string; asOf: string }
  | { status: "out"; market: string; source: string; url: string; asOf: string }
  | { status: "none" };

// What each FEMA zone means, in plain words.
export function floodText(zone: string, floodway: boolean) {
  if (floodway) return "Floodway: the channel and the land next to it that must stay open for flood water. Building here is very restricted.";
  if (zone.startsWith("V")) return "Coastal 100 year flood zone with waves. Buildings must be raised on piles or columns.";
  if (zone === "AH" || zone === "AO") return "100 year shallow flooding, usually 1 to 3 feet. New buildings must be raised or flood proofed.";
  if (zone === "A99" || zone === "AR") return "100 year flood zone behind a levee that is being built or repaired.";
  if (zone === "AE" || /^A\d/.test(zone)) return "100 year flood zone with a mapped flood height. New buildings must sit above it or be flood proofed.";
  return "100 year flood zone without a mapped flood height. A survey is needed to set the floor level.";
}

let index: Promise<FloodMarket[]> | null = null;
const markets = new Map<string, Promise<Market | null>>();

export function floodIndex() {
  index ??= fetch("data/flood/index.json")
    .then((r) => (r.ok ? r.json() : { markets: [] }))
    .then((j: { markets: FloodMarket[] }) => j.markets)
    .catch(() => []);
  return index;
}

function loadMarket(key: string) {
  if (!markets.has(key))
    markets.set(
      key,
      fetch(`data/flood/${key}.json`)
        .then((r) => (r.ok ? (r.json() as Promise<FloodFile>) : null))
        .then((file) => (file ? { file, ix: indexPolys(file.polys, file.scale) } : null))
        .catch(() => null),
    );
  return markets.get(key)!;
}

export async function floodAt(lon: number, lat: number): Promise<SiteFlood> {
  for (const mk of (await floodIndex()).filter((m) => inBox(m.bbox, lon, lat))) {
    const m = await loadMarket(mk.key);
    if (!m) continue;
    const { name: market, source, url, asOf } = m.file;
    const hits = polysAt(m.ix, lon, lat).map((p) => m.file.codes[p.id]);
    if (!hits.length) return { status: "out", market, source, url, asOf };
    // A floodway is the strictest part of the zone, so it wins when both are mapped here.
    const [zone, fw] = hits.find((h) => h[1]) ?? hits[0];
    return { status: "in", zone, floodway: !!fw, text: floodText(zone, !!fw), market, source, url, asOf };
  }
  return { status: "none" };
}

// One market's flood zones, for the map layer.
export async function floodGeojson(key: string): Promise<FeatureCollection<Polygon, { zone: string; fw: number }> | null> {
  const m = await loadMarket(key);
  if (!m) return null;
  return {
    type: "FeatureCollection",
    features: m.ix.polys.map((p) => ({
      type: "Feature",
      properties: { zone: m.file.codes[p.id][0], fw: m.file.codes[p.id][1] },
      geometry: { type: "Polygon", coordinates: p.rings },
    })),
  };
}
