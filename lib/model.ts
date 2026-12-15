import type { AtlasData } from "./data";
import { milesBetween, type SiteReport } from "./score";

// The XGBoost site model, trained in python/train.py and exported as plain trees.
export type Tree = number | [number, number, Tree, Tree];
export type SiteModel = {
  name: string;
  kind?: string; // "data center" or "warehouse"
  trained: string;
  features: string[];
  labels: Record<string, string>;
  base: number;
  trees: Tree[];
  nearbyPercentiles: number[];
  nearbyMedians: Record<string, number>;
  importance: { feature: string; label: string; share: number }[];
  metrics: { aucModel: number; aucRules: number; aucNearby: number; aucNearbyRules: number };
  training: { positives?: number; dataCenters: number; warehouses?: number; nearbyLand: number; randomLand: number; states: number };
};

export type ModelFactor = { feature: string; label: string; value: string; effect: number };
export type ModelResult = {
  kind?: string;
  probability: number;
  percentile: number; // share of nearby land this site beats, 0 to 100
  features: Record<string, number>;
  factors: ModelFactor[]; // sorted by size of effect
};

const CAP = 60;

// Same measurements as python/poprocks/atlas.py
export function siteFeatures(data: AtlasData, report: SiteReport): Record<string, number> {
  const { lon, lat } = report;
  let kv5 = 0, n5 = 0;
  for (const f of data.substations.features) {
    const [x, y] = f.geometry.coordinates;
    if (Math.abs(y - lat) > 0.1) continue;
    if (milesBetween(lon, lat, x, y) <= 5) {
      n5++;
      if (f.properties.kv > kv5) kv5 = f.properties.kv;
    }
  }
  let mw25 = 0;
  for (const f of data.plants.features) {
    if (f.properties.plan !== undefined) continue; // operating plants only
    const [x, y] = f.geometry.coordinates;
    if (Math.abs(y - lat) > 0.5) continue;
    if (milesBetween(lon, lat, x, y) <= 25) mw25 += f.properties.mw;
  }
  let city = 150;
  for (const p of data.places) {
    if (p.kind !== "city" || p.pop < 100_000) continue;
    city = Math.min(city, milesBetween(lon, lat, p.lon, p.lat));
  }
  return {
    sub_mi: Math.min(report.nearestSub?.mi ?? CAP, CAP),
    sub_kv5: kv5,
    sub_n5: n5,
    hv220_mi: Math.min(report.nearestHv?.mi ?? CAP, CAP),
    hv345_mi: Math.min(report.nearestEhv?.mi ?? CAP, CAP),
    gen_mw25: Math.log1p(mw25),
    hwy_mi: Math.min(report.highway?.mi ?? CAP, CAP),
    city_mi: city,
    urban: inUrban(data, lon, lat) ? 1 : 0,
  };
}

function inRing(ring: number[][], x: number, y: number) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

export function inUrban(data: AtlasData, lon: number, lat: number) {
  for (const f of data.urban.features) {
    const g = f.geometry;
    const polys = g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
    for (const poly of polys) {
      if (inRing(poly[0] as number[][], lon, lat) && !poly.slice(1).some((h) => inRing(h as number[][], lon, lat))) return true;
    }
  }
  return false;
}

function margin(model: SiteModel, x: number[]) {
  // XGBoost compares in 32 bit floats
  const xf = x.map((v) => Math.fround(v));
  let m = model.base;
  for (const t of model.trees) {
    let n: Tree = t;
    while (Array.isArray(n)) n = xf[n[0]] < n[1] ? n[2] : n[3];
    m += n;
  }
  return m;
}

const sigmoid = (m: number) => 1 / (1 + Math.exp(-m));

function fmtFeature(f: string, v: number) {
  if (f.endsWith("_mi")) return `${v < 10 ? v.toFixed(1) : Math.round(v)} mi`;
  if (f === "sub_kv5") return v > 0 ? `${Math.round(v)} kV` : "none";
  if (f === "sub_n5") return String(Math.round(v));
  if (f === "gen_mw25") {
    const mw = Math.expm1(v);
    return mw >= 1000 ? `${(mw / 1000).toFixed(1)} GW` : `${Math.round(mw)} MW`;
  }
  if (f === "urban") return v ? "yes" : "no";
  return String(v);
}

export function runModel(model: SiteModel, feats: Record<string, number>): ModelResult {
  const x = model.features.map((f) => feats[f]);
  const m = margin(model, x);
  const probability = sigmoid(m);
  const pct = model.nearbyPercentiles;
  let below = 0;
  while (below < pct.length && pct[below] <= probability) below++;
  const percentile = Math.round((below / pct.length) * 100);
  // Effect of each measurement: how much the score moves if that one value were
  // typical of the land around real sites instead.
  const factors = model.features
    .map((f, i) => {
      const alt = [...x];
      alt[i] = model.nearbyMedians[f];
      return { feature: f, label: model.labels[f], value: fmtFeature(f, x[i]), effect: m - margin(model, alt) };
    })
    .sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect));
  return { kind: model.kind, probability, percentile, features: feats, factors };
}
