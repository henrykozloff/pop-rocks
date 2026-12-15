import type { FeatureCollection, LineString, Point } from "geojson";
import { milesBetween } from "./score";
import { decodeChain, nearestPiece, pieceCoords, type ChainHit, type ChainLines } from "./chain";

// Freight rail lines and rail to truck terminals, from public/data/rail.json (built by
// scripts/build_rail.py from the BTS/FRA North American Rail Network and BTS intermodal
// terminals). Answers "can this site get rail service, and from which railroad?"

type CompactRail = {
  source: string;
  asOf: string;
  kinds: Record<string, string>;
  names: string[];
  groups: [kind: string, owner: number, rights: number[]][];
  runs: number[]; // pieces in each group, in order
  c: number[][]; // one delta chain: each piece starts from the last point of the one before
  terminals: [x: number, y: number, name: string, city: string, state: string, railroad: string][];
};

type RailLine = { kind: string; owner: string; rights: string[]; coords: number[] };
export type Terminal = { name: string; city: string; state: string; railroad: string; lon: number; lat: number };
export type Rail = { source: string; asOf: string; kinds: Record<string, string>; lines: RailLine[]; index: ChainLines; terminals: Terminal[] };

export type SiteRail = {
  line: { mi: number; lon: number; lat: number; kind: string; owner: string; rights: string[] } | null;
  terminal: (Terminal & { mi: number }) | null;
};

// Reporting marks of the railroads that own the most track. Others show their mark.
const RAILROADS: Record<string, string> = {
  UP: "Union Pacific", BNSF: "BNSF", CSXT: "CSX", NS: "Norfolk Southern", CN: "CN", CPKC: "CPKC", KCS: "CPKC",
  AMTK: "Amtrak", CSAO: "Conrail Shared Assets", PVTX: "a private owner", USG: "the US government",
  BPRR: "Buffalo and Pittsburgh", CORP: "Central Oregon and Pacific", WE: "Wheeling and Lake Erie", PNWR: "Portland and Western",
  PTRA: "Port Terminal Railroad", MNA: "Missouri and Northern Arkansas", PHL: "Pacific Harbor Line", WSOR: "Wisconsin and Southern",
  SCAX: "Metrolink", RCPE: "Rapid City, Pierre and Eastern", PW: "Providence and Worcester", RBMN: "Reading Blue Mountain and Northern",
  EIRR: "Eastern Idaho Railroad", NECR: "New England Central", URR: "Union Railroad", KO: "Kansas and Oklahoma", IORY: "Indiana and Ohio",
  PAL: "Paducah and Louisville", SJVR: "San Joaquin Valley Railroad", TMBL: "Tacoma Rail", FEC: "Florida East Coast", IAIS: "Iowa Interstate",
  NYSW: "New York, Susquehanna and Western", IHB: "Indiana Harbor Belt", PAS: "Pan Am Southern", INRD: "Indiana Rail Road",
  VTR: "Vermont Railway", MNR: "Metro-North", MNCW: "Metro-North", NJT: "NJ Transit", MBTA: "MBTA", LI: "Long Island Rail Road",
  MET: "Metra", DGNO: "Dallas, Garland and Northeastern", FWWR: "Fort Worth and Western", KYLE: "Kyle Railroad",
  NCRC: "North Carolina Railroad", GLC: "Great Lakes Central", AGR: "Alabama and Gulf Coast",
};
export const railroadName = (mark: string) => (mark ? RAILROADS[mark] ?? mark : "owner not listed");

export function decodeRail(c: CompactRail): Rail {
  const index = decodeChain(c.c, c.runs);
  const lines = index.pieces.map((p) => {
    const [kind, owner, rights] = c.groups[p.group];
    return { kind: c.kinds[kind] ?? "track", owner: c.names[owner], rights: rights.map((r) => c.names[r]), coords: p.coords };
  });
  const terminals = c.terminals.map(([x, y, name, city, state, railroad]) => ({ name, city, state, railroad, lon: x / 1e4, lat: y / 1e4 }));
  return { source: c.source, asOf: c.asOf, kinds: c.kinds, lines, index, terminals };
}

// Nearest rail line (see lib/chain.ts): the same flat distance as python/poprocks/atlas.py.
export function nearestRail(rail: Rail, lon: number, lat: number): ChainHit | null {
  return nearestPiece(rail.index, lon, lat);
}

export function railAt(rail: Rail | undefined, lon: number, lat: number): SiteRail | null {
  if (!rail) return null;
  const hit = nearestRail(rail, lon, lat);
  const l = hit && rail.lines[hit.i];
  let terminal: SiteRail["terminal"] = null;
  for (const t of rail.terminals) {
    const mi = milesBetween(lon, lat, t.lon, t.lat);
    if (!terminal || mi < terminal.mi) terminal = { ...t, mi };
  }
  return {
    line: hit && l ? { mi: hit.mi, lon: hit.lon, lat: hit.lat, kind: l.kind, owner: l.owner, rights: l.rights } : null,
    terminal,
  };
}

// "Union Pacific main line", with other railroads that can run trains on it.
export function railLineText(line: NonNullable<SiteRail["line"]>) {
  const rights = line.rights.length ? `, also used by ${line.rights.map(railroadName).join(", ")}` : "";
  return `${line.owner ? railroadName(line.owner) : "Unlisted owner"} ${line.kind}${rights}`;
}

export function railGeojson(rail: Rail): FeatureCollection<LineString, { main: number; owner: string; kind: string }> {
  return {
    type: "FeatureCollection",
    features: rail.lines.map((l, i) => ({
      type: "Feature",
      properties: { main: l.kind === "main line" ? 1 : 0, owner: railroadName(l.owner), kind: l.kind },
      geometry: { type: "LineString", coordinates: pieceCoords(rail.index.pieces[i]) },
    })),
  };
}

export function terminalsGeojson(rail: Rail): FeatureCollection<Point, { name: string; city: string; state: string; railroad: string }> {
  return {
    type: "FeatureCollection",
    features: rail.terminals.map((t) => ({
      type: "Feature",
      properties: { name: t.name, city: t.city, state: t.state, railroad: t.railroad },
      geometry: { type: "Point", coordinates: [t.lon, t.lat] },
    })),
  };
}
