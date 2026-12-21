import type { Feature, FeatureCollection, Geometry } from "geojson";
import { eachWithin, pointGrid, type PointGrid } from "./near";
import { inRing } from "./polygons";
import { knownAs } from "./utility-names";

// Who serves a site and how crowded its local queue is. The files come from
// scripts/build_utilities.py (HIFLD service territories), scripts/build_serving.py (proof of who
// serves where, and EIA-861 prices) and scripts/build_queue.py (Berkeley Lab interconnection queues).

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
// Points where a territory's utility is known to be at work: a substation it owns, or a street on its
// own capacity map. u is the territory's place in the utilities file. x and y are 1/1000 degrees.
export type ServingFile = { source: string; x: number[]; y: number[]; u: number[]; prices: Record<string, number>; averages: Record<string, number> };
type Territory = { f: Feature<Geometry, UtilityProps>; minX: number; minY: number; maxX: number; maxY: number };
export type UtilityIndex = { items: Territory[]; proof: PointGrid<number[]>; prices: Record<string, number>; averages: Record<string, number>; priceYear: string };

export type QueueFile = { source: string; asOf: string; fields: string[]; counties: Record<string, number[]> };
export type CountyQueue = { mw: number; projects: number; solar: number; storage: number; wind: number; gas: number; other: number; signedMw: number; asOf: string };

export type SiteUtility = {
  name: string; // the name its customers know
  legal: string | null; // its legal name, when that is a different one
  type: string;
  holding: string | null;
  cents: number | null;
  basis: "u" | "s" | null; // u = the utility's own price in this state, s = the state's average
  priceYear: string;
  sure: boolean; // false when more than one utility could serve this spot
  others: string[]; // the next most likely ones, best first
};

function polygons(g: Geometry): number[][][][] {
  return g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
}

export function inGeometry(g: Geometry, x: number, y: number) {
  return polygons(g).some((poly) => inRing(poly[0], x, y) && !poly.slice(1).some((h) => inRing(h, x, y)));
}

export function indexUtilities(u: Utilities, serving?: ServingFile): UtilityIndex {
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
  const proof = (serving?.u ?? []).map((t, i) => [serving!.x[i] / 1000, serving!.y[i] / 1000, t]);
  return {
    items,
    proof: pointGrid(proof, (p) => p, 0.25),
    prices: serving?.prices ?? {},
    averages: serving?.averages ?? {},
    priceYear: u.meta?.priceYear ?? "",
  };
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
  [/\bMidamerican\b/g, "MidAmerican"],
  [/\bNorthwestern Energy\b/g, "NorthWestern Energy"],
];
export function tidyUtilityName(name: string) {
  let n = name.replace(/\s+-\s+\([A-Za-z]{2}\)$/, "");
  // Drop the legal tail, like "Company, LLC", and a state tag like "Co-NY": people call the utility by its name
  n = n.replace(/,?\s+(Inc\.?|LLC)$/i, "").replace(/\s+Co-(?!op$)[A-Za-z]{2}$/i, "").replace(/\s+(Co\.?|Company|Corp\.?)$/i, "");
  n = n.replace(/ (Of|And|The|For) /g, (w) => w.toLowerCase());
  for (const [re, to] of SPELLED_OUT) n = n.replace(re, to);
  return n;
}

// Territories overlap badly: many city utilities are drawn as their whole county. So each one that
// covers the spot gets a vote from every point of proof nearby, and closer proof counts for more.
// Same steps as python/poprocks/serving.py. Tested on 9,120 substations with a known owner by hiding
// everything within a mile of each: right 87% of the time, and 94% when it says it is sure
// (python3 scripts/build_serving.py --check).
const REACH_MI = 25;
const SURE = 0.8; // share of the vote that makes the pick a safe one
const WHOLESALE = ["Federal", "Marketer"]; // sell to other utilities, not to a building

export function utilityAt(idx: UtilityIndex | undefined, lon: number, lat: number, state: string | null = null): SiteUtility | null {
  if (!idx) return null;
  const votes = new Map<number, number>();
  idx.items.forEach((it, i) => {
    if (lon >= it.minX && lon <= it.maxX && lat >= it.minY && lat <= it.maxY && inGeometry(it.f.geometry, lon, lat)) votes.set(i, 0);
  });
  const props = (i: number) => idx.items[i].f.properties;
  if ([...votes.keys()].some((i) => !WHOLESALE.includes(props(i).type)))
    for (const i of votes.keys()) if (WHOLESALE.includes(props(i).type)) votes.delete(i);
  if (!votes.size) return null;

  let total = 0;
  eachWithin(idx.proof, lon, lat, REACH_MI, ([, , t], mi) => {
    if (!votes.has(t)) return;
    const w = 1 / (mi + 0.5) ** 2;
    votes.set(t, votes.get(t)! + w);
    total += w;
  });
  // No proof nearby: the investor owned utility first, then the smallest territory
  const owned = (i: number) => (props(i).type === "Investor owned" ? 0 : 1);
  const order = [...votes.keys()].sort((a, b) => votes.get(b)! - votes.get(a)! || owned(a) - owned(b) || props(a).area - props(b).area);
  const best = order[0];
  const p = props(best);
  const at = state ?? p.state;
  const nameOf = (u: UtilityProps) => knownAs(u.id, at) ?? tidyUtilityName(u.name);
  const name = nameOf(p), legal = tidyUtilityName(p.name);
  // Sister companies under one name count as one utility
  const share = order.filter((i) => nameOf(props(i)) === name).reduce((sum, i) => sum + votes.get(i)!, 0);
  // Priced where the site is. The territory file lists a utility under its head office's state.
  const own = idx.prices[`${p.id}|${at}`];
  const cents = own ?? idx.averages[at] ?? p.cents;
  return {
    name,
    legal: name.includes(legal) ? null : legal,
    type: p.type,
    holding: p.holding,
    cents,
    basis: own != null ? "u" : idx.averages[at] != null ? "s" : p.basis,
    priceYear: idx.priceYear,
    sure: order.length === 1 || (total > 0 && share / total >= SURE),
    others: [...new Set(order.slice(1).map((i) => nameOf(props(i))))].filter((n) => n !== name).slice(0, 3),
  };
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
