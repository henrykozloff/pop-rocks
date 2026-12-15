import type { AtlasData } from "./data";
import type { AssetId } from "./fit";
import { milesBetween, type SiteReport } from "./score";

// The site models, trained in python/train.py and exported as plain trees. Each target keeps
// whichever of XGBoost, LightGBM or a random forest scored best on regions it never saw.
export type Tree = number | [number, number, Tree, Tree];
export type SiteModel = {
  name: string;
  kind?: string; // "data center", "warehouse" or "factory"
  algo?: string; // "xgboost" (older files), "lightgbm" or "random forest"
  // How a split reads its value: float32(x) < t (XGBoost), x <= t (LightGBM), float32(x) <= t (forest)
  test?: "lt32" | "le" | "le32";
  // Trees add up to a log odds (boosting) or are averaged into a probability (forest)
  agg?: "sum" | "mean";
  trained: string;
  features: string[];
  labels: Record<string, string>;
  base: number;
  trees: Tree[];
  nearbyPercentiles: number[];
  nearbyMedians: Record<string, number>;
  importance: { feature: string; label: string; share: number }[];
  metrics: { aucModel: number; aucRules: number; aucNearby: number; aucNearbyRules: number; worstRegion?: number };
  benchmark?: Record<string, { auc: number; aucNearby: number; worstRegion: number }>;
  training: { positives?: number; dataCenters: number; warehouses?: number; factories?: number; nearbyLand: number; randomLand: number; states: number; split?: string };
};

// The blind test from python/backtest.py: each model trained without one region of the country,
// then asked to rate that region's real sites against the land around them.
export type BlindTest = { target: string; kind: string; algo: string; pairs: number; picks: number; picksReal: number; picksChance: number; topFifth: number; realSites: number; regions: number };
export type Backtest = { tested: string; split: string; top: number; targets: BlindTest[] };

const BLIND_NOUNS: Record<string, string> = { "data center": "real data centers", warehouse: "real warehouses or truck terminals", factory: "real factories" };

// "in 9 regions it never trained on, 87 of its 90 top picks were real factories, against about 22 for random picks"
export function blindTestText(b: BlindTest) {
  return `in ${b.regions} regions it never trained on, ${b.picksReal} of its ${b.picks} top picks were ${BLIND_NOUNS[b.kind] ?? "real sites"}, against about ${b.picksChance} for random picks`;
}

export function blindTestFor(data: Pick<AtlasData, "backtest">, model: SiteModel | null | undefined): BlindTest | null {
  if (!data.backtest || !model) return null;
  return data.backtest.targets.find((t) => t.kind === (model.kind ?? "data center")) ?? null;
}

// Warehouses and fleet depots are judged by the warehouse and depot model, factories by the
// factory model, heavy plants by the data center model (the closest public stand-in for very
// big power users). Older data packages without a model fall back to the data center model.
export function modelFor(data: AtlasData, asset: AssetId): SiteModel {
  if ((asset === "kitchen" || asset === "warehouse" || asset === "fleet") && data.warehouseModel) return data.warehouseModel;
  if (asset === "factory" && data.factoryModel) return data.factoryModel;
  return data.model;
}

export type ModelFactor = { feature: string; label: string; value: string; effect: number };
export type ModelResult = {
  kind?: string;
  probability: number;
  percentile: number; // share of nearby land this site beats, 0 to 100
  features: Record<string, number>;
  factors: ModelFactor[]; // sorted by size of effect
};

const CAP = 60;
// Used when no utility territory covers a site. Same number in python/poprocks/atlas.py.
export const DEFAULT_PRICE = 8.0;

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
    urban: (report.urban ?? inUrban(data, lon, lat)) ? 1 : 0,
    queue_gw: Math.log1p((report.queue?.mw ?? 0) / 1000),
    price: report.utility?.cents ?? DEFAULT_PRICE,
    rail_mi: Math.min(report.rail?.line?.mi ?? CAP, CAP),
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

// The model's raw output: log odds for boosted trees, a probability for the forest.
function margin(model: SiteModel, x: number[]) {
  const test = model.test ?? "lt32";
  // XGBoost and scikit-learn compare in 32 bit floats, LightGBM in 64
  const xv = test === "le" ? x : x.map((v) => Math.fround(v));
  let sum = 0;
  for (const t of model.trees) {
    let n: Tree = t;
    while (Array.isArray(n)) n = (test === "lt32" ? xv[n[0]] < n[1] : xv[n[0]] <= n[1]) ? n[2] : n[3];
    sum += n;
  }
  return model.agg === "mean" ? sum / model.trees.length : model.base + sum;
}

const sigmoid = (m: number) => 1 / (1 + Math.exp(-m));
const probabilityOf = (model: SiteModel, m: number) => (model.agg === "mean" ? m : sigmoid(m));

function fmtFeature(f: string, v: number) {
  if (f.endsWith("_mi")) return `${v < 10 ? v.toFixed(1) : Math.round(v)} mi`;
  if (f === "sub_kv5") return v > 0 ? `${Math.round(v)} kV` : "none";
  if (f === "sub_n5") return String(Math.round(v));
  if (f === "gen_mw25") {
    const mw = Math.expm1(v);
    return mw >= 1000 ? `${(mw / 1000).toFixed(1)} GW` : `${Math.round(mw)} MW`;
  }
  if (f === "urban") return v ? "yes" : "no";
  if (f === "queue_gw") {
    const gw = Math.expm1(v);
    return gw >= 1 ? `${gw.toFixed(1)} GW` : `${Math.round(gw * 1000)} MW`;
  }
  if (f === "price") return `${v.toFixed(1)}¢/kWh`;
  return String(v);
}

export function runModel(model: SiteModel, feats: Record<string, number>): ModelResult {
  const x = model.features.map((f) => feats[f]);
  const m = margin(model, x);
  const probability = probabilityOf(model, m);
  const pct = model.nearbyPercentiles;
  let below = 0;
  while (below < pct.length && pct[below] <= probability) below++;
  const percentile = Math.round((below / pct.length) * 100);
  // Effect of each measurement: how much the score moves if that one value were
  // typical of the land around real sites instead (log odds, or probability for the forest).
  const factors = model.features
    .map((f, i) => {
      const alt = [...x];
      alt[i] = model.nearbyMedians[f];
      return { feature: f, label: model.labels[f], value: fmtFeature(f, x[i]), effect: m - margin(model, alt) };
    })
    .sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect));
  return { kind: model.kind, probability, percentile, features: feats, factors };
}
