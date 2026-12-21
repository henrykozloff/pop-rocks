import type { FeatureCollection, Polygon } from "geojson";
import { inBox, indexPolys, polyAt, type PolyIndex, type PolyRow } from "./polygons";

// Zoning districts for the ten preset markets, built by scripts/build_zoning.py from each city's own
// zoning file. Each market loads the first time a site or the map needs it.

// The building types the zoning reading covers (data/zoning_districts.csv)
export type BuildingZoning = "warehouse" | "fleet" | "factory" | "heavy";

export type ZoningMarket = { key: string; name: string; source: string; url: string; bbox: [number, number, number, number] };
type CodeRow = [code: string, meaning: string, cls: string, verdict: string, verified: boolean];
type MarketFile = { key: string; name: string; source: string; url: string; codes: CodeRow[]; polys: PolyRow[] };

export type Verdict = "allowed" | "conditional" | "not allowed" | "unlikely" | "check";
const VERDICT: Record<string, Verdict> = { a: "allowed", c: "conditional", n: "not allowed", u: "unlikely", "?": "check" };
// Order of the letters in each district's verdict string.
const USES: BuildingZoning[] = ["warehouse", "fleet", "factory", "heavy"];

export type SiteZoning =
  | {
      status: "district";
      market: string;
      source: string;
      url: string;
      code: string;
      meaning: string;
      cls: string;
      verdicts: Partial<Record<BuildingZoning, Verdict>>;
      verified: boolean;
    }
  | { status: "unzoned" | "none"; note: string };

type Market = { file: MarketFile; ix: PolyIndex };

let index: Promise<ZoningMarket[]> | null = null;
const markets = new Map<string, Promise<Market | null>>();

export function zoningIndex() {
  index ??= fetch("data/zoning/index.json")
    .then((r) => (r.ok ? r.json() : { markets: [] }))
    .then((j: { markets: ZoningMarket[] }) => j.markets)
    .catch(() => []);
  return index;
}

export function loadMarket(key: string) {
  if (!markets.has(key))
    markets.set(
      key,
      fetch(`data/zoning/${key}.json`)
        .then((r) => (r.ok ? (r.json() as Promise<MarketFile>) : null))
        .then((file) => (file ? { file, ix: indexPolys(file.polys) } : null))
        .catch(() => null),
    );
  return markets.get(key)!;
}

function districtAt(m: Market, lon: number, lat: number) {
  const id = polyAt(m.ix, lon, lat);
  return id === null ? null : m.file.codes[id];
}

const HOUSTON: [number, number, number, number] = [-95.95, 29.4, -94.9, 30.2];

// state is the two letter code of the site's state, when known.
export async function zoningAt(lon: number, lat: number, state: string | null): Promise<SiteZoning> {
  const all = await zoningIndex();
  for (const mk of all.filter((m) => inBox(m.bbox, lon, lat))) {
    const m = await loadMarket(mk.key);
    const row = m && districtAt(m, lon, lat);
    if (!row) continue;
    const [code, meaning, cls, verdict, verified] = row;
    const verdicts: Partial<Record<BuildingZoning, Verdict>> = {};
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
    features: m.ix.polys.map((p) => {
      const [code, , cls] = m.file.codes[p.id];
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
  const uses = USES
    .map((u) => `${u === "fleet" ? "fleet depot" : u === "heavy" ? "heavy plant" : u} ${VERDICT_TEXT[z.verdicts[u] ?? "check"].toLowerCase()}`)
    .join(", ");
  return (
    `Zoning: district ${z.code}${z.meaning && z.meaning !== z.code ? ` (${z.meaning})` : ""}, ${z.cls} district, from ${z.source}. ` +
    `By building type: ${uses}.` +
    (z.verified ? "" : " These uses are Pop Rocks' reading of the district, not yet checked against the city's zoning code.")
  );
}
