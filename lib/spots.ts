import type { AtlasData } from "./data";
import { assetFits, type AssetId, type FitLevel } from "./fit";
import { modelFor, runModel, siteFeatures } from "./model";
import { zoningAt } from "./zoning";
import { analyzeSite, milesBetween, placeLabel } from "./score";
import { fmtCap } from "./capacity";

// "Best spots": test a grid of points across the current view (a whole metro) for one kind of
// building and keep the top twenty, spread apart. Same rules and models as the site report.

// facts: spare capacity and zoning where Pop Rocks has them
export type Spot = { n: number; lon: number; lat: number; name: string; level: FitLevel; reason: string; pct: number | null; score: number; facts?: string };

export const TOP_SPOTS = 20;
export type Bounds = [number, number, number, number]; // west, south, east, north

const LEVEL: Record<FitLevel, number> = { good: 2, maybe: 1, poor: 0 };

function inRing(ring: number[][], x: number, y: number) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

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

export async function findBestSpots(data: AtlasData, b: Bounds, asset: AssetId, onProgress?: (share: number) => void): Promise<Spot[]> {
  const [w, s, e, n] = b;
  const kx = Math.cos((((s + n) / 2) * Math.PI) / 180);
  const cols = 20;
  const rows = Math.max(6, Math.round((cols * (n - s)) / ((e - w) * kx)));
  const model = modelFor(data, asset);
  const pts: { lon: number; lat: number }[] = [];
  for (let r = 0; r < rows; r++)
    for (let c = 0; c < cols; c++) pts.push({ lon: w + ((c + 0.5) / cols) * (e - w), lat: s + ((r + 0.5) / rows) * (n - s) });

  const scored: Omit<Spot, "n">[] = [];
  for (let i = 0; i < pts.length; i++) {
    const { lon, lat } = pts[i];
    if (onCoveredLand(data, lon, lat)) {
      const rep = analyzeSite(data, lon, lat, 25);
      const fit = assetFits(rep).find((f) => f.id === asset)!;
      if (fit.level !== "poor") {
        const pct = model ? runModel(model, siteFeatures(data, rep)).percentile : null;
        const name = placeLabel(rep);
        const cap = rep.capacity ? `${fmtCap(rep.capacity.best.mw)} spare on ${rep.capacity.best.utility.id} lines` : "";
        scored.push({ lon, lat, name, level: fit.level, reason: fit.reason, pct, score: LEVEL[fit.level] * 1000 + (pct ?? 0) * 5 + rep.score, facts: cap });
      }
    }
    // Let the screen redraw every few points
    if (i % 6 === 5) {
      onProgress?.((i + 1) / pts.length);
      await new Promise((r) => setTimeout(r, 0));
    }
  }
  // Keep the best, spread at least a twelfth of the view apart
  const gap = (milesBetween(w, s, e, s) + milesBetween(w, s, w, n)) / 2 / 12;
  const picks: Spot[] = [];
  for (const c of scored.sort((a, b2) => b2.score - a.score)) {
    if (picks.some((p) => milesBetween(p.lon, p.lat, c.lon, c.lat) < gap)) continue;
    // Where Pop Rocks has the city's zoning, skip spots zoned against this kind of building.
    let facts = c.facts ?? "";
    if (asset !== "kitchen") {
      const z = await zoningAt(c.lon, c.lat, null);
      if (z.status === "district" && (z.verdicts[asset] === "unlikely" || z.verdicts[asset] === "not allowed")) continue;
      if (z.status === "district") facts = [`Zoned ${z.code}`, facts].filter(Boolean).join(". ");
    }
    picks.push({ ...c, facts, n: picks.length + 1 });
    if (picks.length === TOP_SPOTS) break;
  }
  return picks;
}
