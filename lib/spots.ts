import type { AtlasData } from "./data";
import { LEVEL_RANK, rate, type Answer } from "./answer";
import { fmtCap } from "./capacity";
import { milesBetween } from "./near";
import { inRing } from "./polygons";
import { analyzeSite, placeLabel, type SiteReport } from "./score";
import type { Need } from "./uses";
import { zoningAt } from "./zoning";

// Best spots: check a grid of points for one project and keep the best few, spread apart. The same
// search runs around a site ("what's better nearby?") and across the whole map view.

export type Spot = { n: number; lon: number; lat: number; name: string; answer: Answer; pct: number | null; facts: string; report: SiteReport; mi?: number; dir?: string };
export type Bounds = [number, number, number, number]; // west, south, east, north

export function onCoveredLand(data: AtlasData, lon: number, lat: number) {
  for (const f of data.states.features) {
    if (!f.properties.covered) continue;
    const g = f.geometry;
    const polys = g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
    for (const poly of polys) if (inRing(poly[0] as number[][], lon, lat)) return true;
  }
  return false;
}

export function viewTooWide(b: Bounds) {
  return b[2] - b[0] > 7 || b[3] - b[1] > 5;
}

const COMPASS = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"];
function bearing(lon1: number, lat1: number, lon2: number, lat2: number) {
  const k = Math.cos((lat1 * Math.PI) / 180);
  const deg = ((Math.atan2((lon2 - lon1) * k, lat2 - lat1) * 180) / Math.PI + 360) % 360;
  return COMPASS[Math.round(deg / 45) % 8];
}

type Search = {
  keep: number;
  columns: number;
  gapMi: number; // how far apart the picks have to be
  around?: { lon: number; lat: number; mi: number }; // only spots this close to a site
  onProgress?: (share: number) => void;
};

async function search(data: AtlasData, [w, s, e, n]: Bounds, need: Need, o: Search): Promise<Spot[]> {
  const kx = Math.cos((((s + n) / 2) * Math.PI) / 180);
  const rows = Math.max(6, Math.round((o.columns * (n - s)) / ((e - w) * kx)));
  const found: (Omit<Spot, "n"> & { points: number })[] = [];
  let pause = performance.now();
  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < o.columns; col++) {
      const lon = w + ((col + 0.5) / o.columns) * (e - w), lat = s + ((row + 0.5) / rows) * (n - s);
      const mi = o.around ? milesBetween(o.around.lon, o.around.lat, lon, lat) : undefined;
      if (o.around && (mi! > o.around.mi || mi! < 0.75)) continue;
      if (!onCoveredLand(data, lon, lat)) continue;
      const report = analyzeSite(data, lon, lat, 25);
      const { answer, pct, points } = rate(data, report, need);
      if (answer.level === "no") continue;
      const cap = report.capacity;
      const facts = cap ? `${fmtCap(cap.best.mw)} spare on ${cap.best.utility.id} lines` : "";
      found.push({ lon, lat, name: placeLabel(report), answer, pct, facts, report, points, ...(o.around ? { mi, dir: bearing(o.around.lon, o.around.lat, lon, lat) } : {}) });
    }
    // Let the screen redraw now and then
    if (performance.now() - pause > 30) {
      o.onProgress?.((row + 1) / rows);
      await new Promise((done) => setTimeout(done, 0));
      pause = performance.now();
    }
  }
  const picks: Spot[] = [];
  for (const { points: _, ...c } of found.sort((a, b) => b.points - a.points || (a.mi ?? 0) - (b.mi ?? 0))) {
    if (picks.some((p) => milesBetween(p.lon, p.lat, c.lon, c.lat) < o.gapMi)) continue;
    // Where Pop Rocks has the city's zoning, skip land zoned against this kind of project
    const zoning = await zoningAt(c.lon, c.lat, null);
    if (rate(data, c.report, need, zoning).blocked) continue;
    const facts = zoning.status === "district" ? [`Zoned ${zoning.code}`, c.facts].filter(Boolean).join(". ") : c.facts;
    picks.push({ ...c, facts, n: picks.length + 1 });
    if (picks.length === o.keep) break;
  }
  return picks;
}

export const NEARBY_MI = 8;

// The three best spots within a few miles of a site
export function bestNearby(data: AtlasData, lon: number, lat: number, need: Need): Promise<Spot[]> {
  const dLat = NEARBY_MI / 69;
  const dLon = dLat / Math.cos((lat * Math.PI) / 180);
  return search(data, [lon - dLon, lat - dLat, lon + dLon, lat + dLat], need, { keep: 3, columns: 24, gapMi: 1.5, around: { lon, lat, mi: NEARBY_MI } });
}

export const TOP_SPOTS = 20;

// The best twenty in the part of the map you can see
export function bestInView(data: AtlasData, b: Bounds, need: Need, onProgress?: (share: number) => void): Promise<Spot[]> {
  const [w, s, e, n] = b;
  const gapMi = (milesBetween(w, s, e, s) + milesBetween(w, s, w, n)) / 2 / 12;
  return search(data, b, need, { keep: TOP_SPOTS, columns: 28, gapMi, onProgress });
}

// True when a spot nearby has a better answer than the site itself
export const beats = (spot: Spot, here: Answer) => LEVEL_RANK[spot.answer.level] > LEVEL_RANK[here.level];
