import type { Feature, FeatureCollection, Geometry } from "geojson";

// Who serves a site and how crowded its local queue is. Both come from national files built by
// scripts/build_utilities.py (HIFLD service territories, EIA-861 prices) and
// scripts/build_queue.py (Berkeley Lab interconnection queues).

export type UtilityProps = {
  id: number | null;
  name: string;
  type: string;
  state: string;
  holding: string | null;
  cents: number | null; // industrial price, cents per kWh
  basis: "u" | "s" | null; // u = the utility's own bundled price, s = state average (retail choice states)
  area: number;
};
export type Utilities = FeatureCollection<Geometry, UtilityProps> & { meta?: { source: string; priceYear: string } };
export type UtilityIndex = { items: { f: Feature<Geometry, UtilityProps>; minX: number; minY: number; maxX: number; maxY: number }[]; priceYear: string };

export type QueueFile = { source: string; asOf: string; fields: string[]; counties: Record<string, number[]> };
export type CountyQueue = { mw: number; projects: number; solar: number; storage: number; wind: number; gas: number; other: number; signedMw: number; asOf: string };

export type SiteUtility = { name: string; type: string; holding: string | null; cents: number | null; basis: "u" | "s" | null; priceYear: string; others: string[] };

function inRing(ring: number[][], x: number, y: number) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function polygons(g: Geometry): number[][][][] {
  return g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
}

export function inGeometry(g: Geometry, x: number, y: number) {
  return polygons(g).some((poly) => inRing(poly[0], x, y) && !poly.slice(1).some((h) => inRing(h, x, y)));
}

export function indexUtilities(u: Utilities): UtilityIndex {
  const items = u.features.map((f) => {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const poly of polygons(f.geometry))
      for (const [x, y] of poly[0]) {
        if (x < minX) minX = x;
        if (y < minY) minY = y;
        if (x > maxX) maxX = x;
        if (y > maxY) maxY = y;
      }
    return { f, minX, minY, maxX, maxY };
  });
  return { items, priceYear: u.meta?.priceYear ?? "" };
}

// Utility names arrive the way the territory file writes them, like "City Of Garland - (Tx)" or
// "Central Lincoln People'S Ut Dt". Tidy them for reading. The state tag goes because the report
// already names the county and state.
const SPELLED_OUT: [RegExp, string][] = [
  [/'S\b/g, "'s"],
  [/\bE M C\b/g, "EMC"],
  [/\bUt Dt\b/g, "Utility District"],
  [/\bUtils\b/g, "Utilities"],
  [/\bUtil\b/g, "Utility"],
  [/\bDist\b/g, "District"],
  [/\bCoop\b/g, "Cooperative"],
  [/\bElec\b/g, "Electric"],
  [/\bAssn\b/g, "Association"],
  [/\bAep\b/g, "AEP"],
  [/\bDte\b/g, "DTE"],
];
export function tidyUtilityName(name: string) {
  let n = name.replace(/\s+-\s+\([A-Za-z]{2}\)$/, "");
  // Drop the legal tail, "Inc" or "LLC", and a state tag like "Co-NY": people call the utility by its name
  n = n.replace(/,?\s+(Inc\.?|LLC)$/i, "").replace(/\s+Co-(?!op$)[A-Za-z]{2}$/i, "");
  n = n.replace(/ (Of|And|The|For) /g, (w) => w.toLowerCase());
  for (const [re, to] of SPELLED_OUT) n = n.replace(re, to);
  return n;
}

// Territories overlap where a city utility sits inside a bigger one, so the smallest
// territory around the site is most likely the one that serves it.
export function utilityAt(idx: UtilityIndex | undefined, lon: number, lat: number): SiteUtility | null {
  if (!idx) return null;
  const hits = idx.items
    .filter((it) => lon >= it.minX && lon <= it.maxX && lat >= it.minY && lat <= it.maxY && inGeometry(it.f.geometry, lon, lat))
    .map((it) => it.f.properties)
    .sort((a, b) => a.area - b.area);
  if (!hits.length) return null;
  const p = hits[0];
  const name = tidyUtilityName(p.name);
  const others = [...new Set(hits.slice(1).map((h) => tidyUtilityName(h.name)).filter((n) => n !== name))].slice(0, 3);
  return { name, type: p.type, holding: p.holding, cents: p.cents, basis: p.basis, priceYear: idx.priceYear, others };
}

// county is "Name County, ST" as countyAt returns it.
export function queueAt(q: QueueFile | undefined, county: string | null): CountyQueue | null {
  if (!q || !county) return null;
  const m = county.match(/^(.*) County, ([A-Z]{2})$/);
  if (!m) return null;
  const row = q.counties[`${m[1]}|${m[2]}`];
  const get = (f: string) => (row ? (row[q.fields.indexOf(f)] ?? 0) : 0);
  return {
    mw: get("mw"),
    projects: get("n"),
    solar: get("solar"),
    storage: get("storage"),
    wind: get("wind"),
    gas: get("gas"),
    other: get("other"),
    signedMw: get("ia"),
    asOf: q.asOf,
  };
}

export function fmtCents(c: number) {
  return `${c.toFixed(1)}¢/kWh`;
}
