import type { FeatureCollection, Polygon } from "geojson";
import type { AssetId } from "./fit";

// Zoning districts for the Atoms markets, built by scripts/build_zoning.py from each city's own
// zoning file. Each market loads the first time a site or the map needs it.

export type ZoningMarket = { key: string; name: string; source: string; url: string; bbox: [number, number, number, number] };
type CodeRow = [code: string, meaning: string, cls: string, verdict: string, verified: boolean];
type MarketFile = { key: string; name: string; source: string; url: string; codes: CodeRow[]; polys: (number | number[])[][] };

export type Verdict = "allowed" | "conditional" | "not allowed" | "unlikely" | "check";
const VERDICT: Record<string, Verdict> = { a: "allowed", c: "conditional", n: "not allowed", u: "unlikely", "?": "check" };
// Order of the letters in each district's verdict string.
const USES: AssetId[] = ["warehouse", "fleet", "factory", "heavy"];

export type SiteZoning =
  | {
      status: "district";
      market: string;
      source: string;
      url: string;
      code: string;
      meaning: string;
      cls: string;
      verdicts: Partial<Record<AssetId, Verdict>>;
      verified: boolean;
    }
  | { status: "unzoned" | "none"; note: string };

type Poly = { code: number; rings: number[][][]; minX: number; minY: number; maxX: number; maxY: number };
type Market = { file: MarketFile; polys: Poly[]; grid: Map<string, number[]> };

const CELL = 0.01;
let index: Promise<ZoningMarket[]> | null = null;
const markets = new Map<string, Promise<Market | null>>();

export function zoningIndex() {
  index ??= fetch("data/zoning/index.json")
    .then((r) => (r.ok ? r.json() : { markets: [] }))
    .then((j: { markets: ZoningMarket[] }) => j.markets)
    .catch(() => []);
  return index;
}

function decodeRing(d: number[]) {
  const out: number[][] = [];
  let x = 0, y = 0;
  for (let i = 0; i < d.length; i += 2) {
    x += d[i];
    y += d[i + 1];
    out.push([x / 1e5, y / 1e5]);
  }
  return out;
}

export function loadMarket(key: string) {
  if (!markets.has(key))
    markets.set(
      key,
      fetch(`data/zoning/${key}.json`)
        .then((r) => (r.ok ? (r.json() as Promise<MarketFile>) : null))
        .then((file) => {
          if (!file) return null;
          const grid = new Map<string, number[]>();
          const polys: Poly[] = file.polys.map((p, i) => {
            const rings = (p.slice(1) as number[][]).map(decodeRing);
            let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
            for (const [x, y] of rings[0]) {
              if (x < minX) minX = x;
              if (y < minY) minY = y;
              if (x > maxX) maxX = x;
              if (y > maxY) maxY = y;
            }
            for (let gx = Math.floor(minX / CELL); gx <= Math.floor(maxX / CELL); gx++)
              for (let gy = Math.floor(minY / CELL); gy <= Math.floor(maxY / CELL); gy++) {
                const k = `${gx},${gy}`;
                const list = grid.get(k);
                if (list) list.push(i);
                else grid.set(k, [i]);
              }
            return { code: p[0] as number, rings, minX, minY, maxX, maxY };
          });
          return { file, polys, grid };
        })
        .catch(() => null),
    );
  return markets.get(key)!;
}

function inRing(ring: number[][], x: number, y: number) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function districtAt(m: Market, lon: number, lat: number) {
  for (const i of m.grid.get(`${Math.floor(lon / CELL)},${Math.floor(lat / CELL)}`) ?? []) {
    const p = m.polys[i];
    if (lon < p.minX || lon > p.maxX || lat < p.minY || lat > p.maxY) continue;
    if (inRing(p.rings[0], lon, lat) && !p.rings.slice(1).some((h) => inRing(h, lon, lat))) return m.file.codes[p.code];
  }
  return null;
}

const HOUSTON: [number, number, number, number] = [-95.95, 29.4, -94.9, 30.2];
const inBox = (b: number[], lon: number, lat: number) => lon >= b[0] && lon <= b[2] && lat >= b[1] && lat <= b[3];

// state is the two letter code of the site's state, when known.
export async function zoningAt(lon: number, lat: number, state: string | null): Promise<SiteZoning> {
  const all = await zoningIndex();
  for (const mk of all.filter((m) => inBox(m.bbox, lon, lat))) {
    const m = await loadMarket(mk.key);
    const row = m && districtAt(m, lon, lat);
    if (!row) continue;
    const [code, meaning, cls, verdict, verified] = row;
    const verdicts: Partial<Record<AssetId, Verdict>> = {};
    USES.forEach((u, i) => (verdicts[u] = VERDICT[verdict[i]] ?? "check"));
    return { status: "district", market: mk.name, source: mk.source, url: mk.url, code, meaning, cls, verdicts, verified };
  }
  if (inBox(HOUSTON, lon, lat))
    return {
      status: "unzoned",
      note: "The City of Houston has no zoning: land use is limited by deed restrictions and city development rules instead. Most Texas land outside city limits is unzoned too. Some suburbs, like Sugar Land, do zone, so check the city if the site is outside Houston.",
    };
  if (state === "TX")
    return {
      status: "none",
      note: "Pop Rocks has no zoning file for this spot. Texas counties can't zone, so land outside city limits is usually unzoned; inside a city, check that city's zoning map.",
    };
  return { status: "none", note: "Pop Rocks has no zoning file for this spot. Check the city or county zoning map." };
}

// Districts in view, for the map: industrial ones filled, the rest as faint outlines.
export async function zoningGeojson(key: string): Promise<FeatureCollection<Polygon, { code: string; cls: string; ind: number }> | null> {
  const m = await loadMarket(key);
  if (!m) return null;
  return {
    type: "FeatureCollection",
    features: m.polys.map((p) => {
      const [code, , cls] = m.file.codes[p.code];
      return {
        type: "Feature",
        properties: { code, cls, ind: cls === "industrial" || cls === "industrial-commercial" ? 1 : 0 },
        geometry: { type: "Polygon", coordinates: p.rings },
      };
    }),
  };
}

export const VERDICT_TEXT: Record<Verdict, string> = {
  allowed: "Allowed",
  conditional: "Needs a permit",
  "not allowed": "Not allowed",
  unlikely: "Needs rezoning",
  check: "Check the code",
};

export function zoningLine(z: SiteZoning | null | undefined) {
  if (!z) return "";
  if (z.status !== "district") return `Zoning: ${z.note}`;
  const uses = (["warehouse", "fleet", "factory", "heavy"] as AssetId[])
    .map((u) => `${u === "fleet" ? "fleet depot" : u === "heavy" ? "heavy plant" : u} ${VERDICT_TEXT[z.verdicts[u] ?? "check"].toLowerCase()}`)
    .join(", ");
  return (
    `Zoning: district ${z.code}${z.meaning && z.meaning !== z.code ? ` (${z.meaning})` : ""}, ${z.cls} district, from ${z.source}. ` +
    `By building type: ${uses}.` +
    (z.verified ? "" : " These uses are Pop Rocks' reading of the district, not yet checked against the city's zoning code.")
  );
}
