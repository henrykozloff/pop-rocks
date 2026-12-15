import type { AtlasData } from "./data";
import { ASSETS, assetFits, type AssetId, type FitLevel } from "./fit";
import { modelFor, runModel, siteFeatures } from "./model";
import { analyzeSite, placeLabel, type SiteReport } from "./score";
import { zoningAt, VERDICT_TEXT, type SiteZoning } from "./zoning";
import { floodAt, type SiteFlood } from "./flood";
import { fmtCap } from "./capacity";
import { SRC, capacitySource, modelSource, tag, zoningSource } from "./sources";

// Your own sites: a CSV of candidate addresses or coordinates from the site team, scored and
// ranked with the same rules and models as the site report and best spots.

export type InputSite = { row: number; name: string; address: string | null; lon: number | null; lat: number | null };
export type ParsedList = { sites: InputSite[]; note: string | null };

export const MAX_SITES = 200;

// Plain CSV: commas or tabs, quotes around cells that hold commas, doubled quotes inside them.
export function parseCsv(text: string): string[][] {
  const clean = text.replace(/^﻿/, "");
  const firstLine = clean.split(/\r?\n/, 1)[0] ?? "";
  const sep = (firstLine.match(/\t/g)?.length ?? 0) > (firstLine.match(/,/g)?.length ?? 0) ? "\t" : ",";
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < clean.length; i++) {
    const ch = clean[i];
    if (quoted) {
      if (ch !== '"') cell += ch;
      else if (clean[i + 1] === '"') {
        cell += '"';
        i++;
      } else quoted = false;
    } else if (ch === '"') quoted = true;
    else if (ch === sep) {
      row.push(cell.trim());
      cell = "";
    } else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && clean[i + 1] === "\n") i++;
      row.push(cell.trim());
      rows.push(row);
      row = [];
      cell = "";
    } else cell += ch;
  }
  row.push(cell.trim());
  rows.push(row);
  return rows.filter((r) => r.some((c) => c !== ""));
}

// Column names Pop Rocks understands, matched without case
const ROLES = {
  lat: /^(lat|latitude|y)$/,
  lon: /^(lon|lng|long|longitude|x)$/,
  name: /^(name|site|site name|label|property|property name|title|id)$/,
  address: /^(address|addr|street|street address|address 1|address1|full address|location)$/,
  city: /^(city|town)$/,
  state: /^(state|st)$/,
  zip: /^(zip|zip code|zipcode|postal code|postcode)$/,
};
type Role = keyof typeof ROLES;

const num = (s: string | undefined) => (s != null && /^-?\d+(\.\d+)?$/.test(s.trim()) ? Number(s) : null);

// Latitude and longitude for the lower 48. A positive longitude in range is read as a missing
// minus sign, and the two are swapped when they come lon first.
export function coords(a: number | null, b: number | null): { lat: number; lon: number } | null {
  if (a == null || b == null) return null;
  for (const [lat, lon] of [[a, b], [b, a]]) {
    const west = lon > 0 ? -lon : lon;
    if (lat >= 24 && lat <= 50 && west >= -125 && west <= -66) return { lat, lon: west };
  }
  return null;
}

// "40.7300, -73.9250" in one cell
function coordsInCell(s: string) {
  const m = s.match(/^\s*(-?\d+(?:\.\d+)?)\s*[,\s]\s*(-?\d+(?:\.\d+)?)\s*$/);
  return m ? coords(Number(m[1]), Number(m[2])) : null;
}

export function parseSiteList(text: string): ParsedList {
  const rows = parseCsv(text);
  if (!rows.length) return { sites: [], note: "The file is empty." };
  const head = rows[0].map((c) => c.toLowerCase().replace(/[_.]+/g, " ").trim());
  const col: Partial<Record<Role, number>> = {};
  head.forEach((h, i) => {
    for (const role of Object.keys(ROLES) as Role[]) if (col[role] === undefined && ROLES[role].test(h)) col[role] = i;
  });
  const hasHeader = Object.keys(col).length > 0;
  const body = hasHeader ? rows.slice(1) : rows;
  const sites: InputSite[] = body.slice(0, MAX_SITES).map((r, i) => {
    const row = i + (hasHeader ? 2 : 1); // the line number in the file
    const get = (role: Role) => (col[role] !== undefined ? (r[col[role]!] ?? "").trim() : "");
    if (!hasHeader) {
      // No header: two numbers are coordinates, anything else is one address
      const c = r.length === 2 ? coords(num(r[0]), num(r[1])) : r.length === 1 ? coordsInCell(r[0]) : null;
      const address = r.filter(Boolean).join(", ");
      return { row, name: c ? `Row ${row}` : address, address: c ? null : address, lon: c?.lon ?? null, lat: c?.lat ?? null };
    }
    // Coordinates win when given; otherwise the address is looked up
    const latlon = coords(num(get("lat")), num(get("lon")));
    const inCell = !latlon && get("address") ? coordsInCell(get("address")) : null;
    const c = latlon ?? inCell;
    const parts = inCell ? [] : [get("address"), get("city"), get("state"), get("zip")].filter(Boolean);
    const address = parts.length ? parts.join(", ") : null;
    const name = get("name") || get("address") || `Row ${row}`;
    return { row, name, address, lon: c?.lon ?? null, lat: c?.lat ?? null };
  });
  const kept = sites.filter((s) => s.address || s.lat != null);
  const more = body.length > MAX_SITES ? `Only the first ${MAX_SITES} rows are ranked.` : null;
  if (!kept.length) return { sites: [], note: "No addresses or coordinates found. Use columns named address (or street, city, state, zip) or lat and lon." };
  return { sites: kept, note: more };
}

export type RankedSite = {
  n: number; // rank, 1 is best
  input: InputSite;
  lon: number;
  lat: number;
  name: string;
  level: FitLevel;
  reason: string;
  facts: string; // zoning, spare capacity and flood, when known
  pct: number | null;
  blocked: boolean; // zoned against this kind of building
  report: SiteReport;
  zoning: SiteZoning;
  flood: SiteFlood;
  key: number;
};
export type Unplaced = { input: InputSite; why: string };

const LEVEL: Record<FitLevel, number> = { good: 2, maybe: 1, poor: 0 };

// Score one placed site for one kind of building
export async function scoreSite(data: AtlasData, s: InputSite & { lon: number; lat: number }, asset: AssetId): Promise<Omit<RankedSite, "n">> {
  const report = analyzeSite(data, s.lon, s.lat, 25);
  const fit = assetFits(report).find((f) => f.id === asset)!;
  const model = modelFor(data, asset);
  const pct = model ? runModel(model, siteFeatures(data, report)).percentile : null;
  const state = report.county?.slice(-2) ?? null;
  const [zoning, flood] = await Promise.all([zoningAt(s.lon, s.lat, state), floodAt(s.lon, s.lat)]);
  const verdict = zoning.status === "district" ? (zoning.verdicts[asset] ?? "check") : null;
  const blocked = verdict === "not allowed" || verdict === "unlikely";
  const cap = report.capacity;
  const facts = [
    zoning.status === "district" ? `Zoned ${zoning.code}, ${VERDICT_TEXT[verdict ?? "check"].toLowerCase()}` : zoning.status === "unzoned" ? "No zoning (Houston)" : "",
    cap ? `${fmtCap(cap.best.mw)} spare on ${cap.best.utility.id} lines` : "",
    flood.status === "in" ? `Flood zone ${flood.zone}` : "",
  ]
    .filter(Boolean)
    .join(". ");
  // Fit first, then the site model, then the power score to break ties. A site zoned against
  // this kind of building drops below every site that isn't.
  const key = LEVEL[fit.level] * 1000 - (blocked ? 3000 : 0) + (pct ?? 0) * 5 + report.score / 100;
  const name = s.name.startsWith("Row ") && !s.address ? placeLabel(report) : s.name;
  return { input: s, lon: s.lon, lat: s.lat, name, level: fit.level, reason: fit.reason, facts, pct, blocked, report, zoning, flood, key };
}

export async function rankSites(data: AtlasData, placed: (InputSite & { lon: number; lat: number })[], asset: AssetId, onProgress?: (share: number) => void): Promise<RankedSite[]> {
  const out: Omit<RankedSite, "n">[] = [];
  for (let i = 0; i < placed.length; i++) {
    out.push(await scoreSite(data, placed[i], asset));
    if (i % 4 === 3) {
      onProgress?.((i + 1) / placed.length);
      await new Promise((r) => setTimeout(r, 0));
    }
  }
  return out.sort((a, b) => b.key - a.key).map((s, i) => ({ ...s, n: i + 1 }));
}

const LEVEL_TEXT: Record<FitLevel, string> = { good: "Good fit", maybe: "Possible", poor: "Unlikely" };

// The ranked list as a CSV. Each column header names its source and date, so the file can be
// forwarded and still say where every number came from.
export function rankedCsv(data: AtlasData, ranked: RankedSite[], unplaced: Unplaced[], asset: AssetId) {
  const building = ASSETS.find((a) => a.id === asset)!.name;
  const model = modelFor(data, asset);
  const head = [
    "Rank",
    "Site",
    "Address as given",
    "Latitude",
    "Longitude",
    `Fit for a ${building.toLowerCase()}`,
    "Why",
    `Site model, of 100 (${tag(modelSource(model))})`,
    "Power score, of 100",
    "Spare capacity MW, most within half a mile (utility's own map)",
    "Spare capacity source",
    "Zoning district",
    `Zoning for a ${building.toLowerCase()} (Pop Rocks reading, not checked by the city)`,
    "Zoning source",
    `100 year flood zone (${tag(SRC.flood)})`,
    `Utility (${tag(SRC.utility)})`,
    `Industrial price, cents per kWh (${tag(SRC.price)})`,
    `Nearest substation, mi (${tag(SRC.substations)})`,
    "Substation kV",
    `Nearest 220 kV+ line, mi (${tag(SRC.lines)})`,
    `Nearest freeway, mi (${tag(SRC.highways)})`,
    `Nearest freight rail, mi (${tag(SRC.rail)})`,
    `County queue, MW (${tag(SRC.queue)})`,
    "County",
  ];
  const mi = (v: number | undefined | null) => (v == null || !isFinite(v) ? "" : v.toFixed(2));
  const rows = ranked.map((s) => {
    const r = s.report;
    const z = s.zoning;
    const cap = r.capacity;
    return [
      s.n,
      s.name,
      s.input.address ?? "",
      s.lat.toFixed(5),
      s.lon.toFixed(5),
      s.blocked ? `${LEVEL_TEXT[s.level]}, but zoned against it` : LEVEL_TEXT[s.level],
      s.reason,
      s.pct ?? "",
      r.score,
      cap ? cap.best.mw : "Not published",
      cap ? tag(capacitySource(cap.best.utility)) : "",
      z.status === "district" ? `${z.code}${z.meaning && z.meaning !== z.code ? `, ${z.meaning}` : ""}` : z.status === "unzoned" ? "No zoning" : "No zoning file",
      z.status === "district" ? VERDICT_TEXT[z.verdicts[asset] ?? "check"] : "",
      z.status === "district" ? tag(zoningSource(z)) : "",
      s.flood.status === "in" ? `Zone ${s.flood.zone}${s.flood.floodway ? ", floodway" : ""}` : s.flood.status === "out" ? "No" : "No flood map loaded",
      r.utility?.name ?? "",
      r.utility?.cents ?? "",
      mi(r.nearestSub?.mi),
      r.nearestSub && r.nearestSub.props.kv > 0 ? r.nearestSub.props.kv : "",
      mi(r.nearestHv?.mi),
      mi(r.highway?.mi),
      mi(r.rail?.line?.mi),
      r.queue ? Math.round(r.queue.mw) : "",
      r.county ?? "",
    ];
  });
  const missed = unplaced.map((u) => ["", u.input.name, u.input.address ?? "", "", "", u.why, ...Array(head.length - 6).fill("")]);
  const cell = (c: unknown) => `"${String(c).replace(/"/g, '""')}"`;
  return [head, ...rows, ...missed].map((r) => r.map(cell).join(",")).join("\n");
}
