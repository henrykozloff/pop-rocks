import type { AtlasData, LineProps, PlantProps, SubProps } from "./data";
import { eachWithin, lineGrid, milesBetween, nearestLineIn, once, pointGrid } from "./near";
import { capacityAt, type SiteCapacity } from "./capacity";
import { queueAt, utilityAt, type CountyQueue, type SiteUtility } from "./grid-context";
import { inUrban } from "./model";
import { countyText, nearestTown, type Town } from "./places";
import { inRing } from "./polygons";
import type { SiteZoning } from "./zoning";
import { railAt, type SiteRail } from "./rail";
import { brownfieldsNear, type SiteBrownfields } from "./brownfields";
import type { SiteFlood } from "./flood";
import type { SiteWater } from "./water";
import { highwayNear, type SiteHighway } from "./highways";
import { gasAt, type SiteGas } from "./gas";
import { portNear, type SitePort } from "./ports";
import { laborAt, type SiteLabor } from "./labor";
import { parcelsNear, type SiteParcels } from "./parcels";

export { milesBetween } from "./near";

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

export type ScorePart = { key: string; label: string; points: number; max: number; detail: string };

export type SubHit = { props: SubProps; lon: number; lat: number; mi: number };
export type LineNear = { kv: number; lon: number; lat: number; mi: number };

// The voltages that matter for the power answer (lib/answer.ts). Utilities don't all use the same
// ones: most run 69, 115 and 230 kV, but California runs 60, 66 and 220 and the Carolinas run 100.
export const KV_STEPS = [60, 100, 220, 345] as const;
export type KvStep = (typeof KV_STEPS)[number];

export type SiteReport = {
  lon: number;
  lat: number;
  radiusMi: number;
  score: number;
  grade: "Excellent" | "Strong" | "Moderate" | "Weak";
  parts: ScorePart[];
  nearestSub: SubHit | null;
  strongestSub: SubHit | null; // highest voltage within 5 miles
  // The closest substation within 5 miles that runs at each voltage or higher. The strongest one can
  // sit miles past a closer one that is already strong enough, so the answer looks here instead.
  subAtLeast: Partial<Record<KvStep, SubHit>>;
  nearestHv: LineNear | null;
  nearestEhv: LineNear | null;
  gen: {
    totalMw: number;
    count: number;
    byFuel: { fuel: string; mw: number }[];
    top: (PlantProps & { mi: number })[];
    planned: { mw: number; count: number; buildingMw: number };
  };
  highway: SiteHighway | null;
  place: (Town & { mi: number }) | null; // the nearest town
  county: string | null;
  urban?: boolean;
  capacity: SiteCapacity;
  utility: SiteUtility | null;
  queue: CountyQueue | null;
  rail: SiteRail | null;
  brownfields: SiteBrownfields | null;
  gas?: SiteGas | null; // undefined when the pipeline file isn't loaded
  port: SitePort | null;
  labor: SiteLabor | null;
  parcels: SiteParcels | null;
  // Filled in after the report is built, because these files load on demand.
  zoning?: SiteZoning | null;
  flood?: SiteFlood | null;
  water?: SiteWater | null;
};

// Lookup grids, built once per layer the first time a site is checked
const subGrid = once((d: AtlasData["substations"]) => pointGrid(d.features, (f) => f.geometry.coordinates));
const plantGrid = once((d: AtlasData["plants"]) => pointGrid(d.features, (f) => f.geometry.coordinates, 0.25));
const bigLines = (minKv: number) =>
  once((d: AtlasData["lines"]) => {
    const kept = d.features.filter((f) => f.properties.kv >= minKv && f.properties.s !== "off");
    return { props: kept.map((f): LineProps => f.properties), grid: lineGrid(kept.map((f) => f.geometry.coordinates.flat())) };
  });
const lines220 = bigLines(220);
const lines345 = bigLines(345);
const LINE_REACH_MI = 100;

function lineNear(lines: ReturnType<typeof lines220>, lon: number, lat: number): LineNear | null {
  const hit = nearestLineIn(lines.grid, lon, lat, LINE_REACH_MI);
  return hit && { kv: lines.props[hit.i].kv, lon: hit.lon, lat: hit.lat, mi: hit.mi };
}

// Every substation within a number of miles
export function subsWithin(data: AtlasData, lon: number, lat: number, mi: number): SubHit[] {
  const out: SubHit[] = [];
  eachWithin(subGrid(data.substations), lon, lat, mi, (f, d) => out.push({ props: f.properties, lon: f.geometry.coordinates[0], lat: f.geometry.coordinates[1], mi: d }));
  return out;
}

// Operating capacity within a number of miles, in MW
export function generationWithin(data: AtlasData, lon: number, lat: number, mi: number) {
  let mw = 0;
  eachWithin(plantGrid(data.plants), lon, lat, mi, (f) => (mw += f.properties.plan === undefined ? f.properties.mw : 0));
  return mw;
}

const closest = (hits: SubHit[]) => hits.reduce<SubHit | null>((best, h) => (!best || h.mi < best.mi ? h : best), null);

// The closest substation within 40 miles. Looks close by first, because most sites have one there.
export function nearestSubstation(data: AtlasData, lon: number, lat: number): SubHit | null {
  for (const mi of [5, 15, 40]) {
    const hit = closest(subsWithin(data, lon, lat, mi));
    if (hit) return hit;
  }
  return null;
}

function kvPoints(kv: number) {
  if (kv >= 345) return 20;
  if (kv >= 220) return 16;
  if (kv >= 138) return 12;
  if (kv >= 115) return 10;
  if (kv >= 69) return 6;
  if (kv > 0) return 3;
  return 2;
}

export function analyzeSite(data: AtlasData, lon: number, lat: number, radiusMi: number): SiteReport {
  // Substations
  const near5 = subsWithin(data, lon, lat, 5);
  const nearestSub = closest(near5) ?? nearestSubstation(data, lon, lat);
  const strongestSub = near5.reduce<SubHit | null>(
    (best, h) => (!best || h.props.kv > best.props.kv || (h.props.kv === best.props.kv && h.mi < best.mi) ? h : best),
    null,
  );
  const subAtLeast: SiteReport["subAtLeast"] = {};
  for (const kv of KV_STEPS) subAtLeast[kv] = closest(near5.filter((h) => h.props.kv >= kv)) ?? undefined;

  const nearestHv = lineNear(lines220(data.lines), lon, lat);
  const nearestEhv = lineNear(lines345(data.lines), lon, lat);

  // Generation inside the radius
  const fuelMw = new Map<string, number>();
  const inRadius: (PlantProps & { mi: number })[] = [];
  const planned = { mw: 0, buildingMw: 0, ids: new Set<number>() };
  eachWithin(plantGrid(data.plants), lon, lat, radiusMi, ({ properties: p }, mi) => {
    if (p.plan !== undefined) {
      planned.mw += p.mw;
      planned.ids.add(p.id);
      if (p.stage === "under construction" || p.stage === "built, not yet running") planned.buildingMw += p.mw;
      return;
    }
    inRadius.push({ ...p, mi });
    fuelMw.set(p.fuel, (fuelMw.get(p.fuel) ?? 0) + p.mw);
  });
  const totalMw = inRadius.reduce((s, p) => s + p.mw, 0);

  // Logistics context
  const highway = highwayNear(data.highways, lon, lat);
  const place = nearestTown(data.towns, lon, lat);

  // Score, out of 100. Every input is shown in the panel.
  const subMi = nearestSub?.mi ?? Infinity;
  const hvMi = nearestHv?.mi ?? Infinity;
  const parts: ScorePart[] = [
    {
      key: "sub",
      label: "Substation distance",
      max: 25,
      points: 25 * clamp01(1 - (subMi - 1) / 9),
      detail: "Full points within 1 mile, none past 10 miles",
    },
    {
      key: "kv",
      label: "Substation voltage",
      max: 20,
      points: strongestSub ? kvPoints(strongestSub.props.kv) : 0,
      detail: "Strongest substation within 5 miles. 345 kV and up earns full points",
    },
    {
      key: "hv",
      label: "High voltage line",
      max: 30,
      points: 30 * clamp01(1 - (hvMi - 0.5) / 14.5),
      detail: "Nearest 220 kV or higher line. Full points within half a mile, none past 15 miles",
    },
    {
      key: "gen",
      label: "Nearby generation",
      max: 25,
      points: 25 * clamp01(Math.log10(1 + totalMw) / Math.log10(1 + 4000)),
      detail: `Plant capacity within ${radiusMi} miles, on a log scale. 4,000 MW earns full points`,
    },
  ];
  const score = Math.round(parts.reduce((s, p) => s + p.points, 0));
  const grade = score >= 80 ? "Excellent" : score >= 60 ? "Strong" : score >= 40 ? "Moderate" : "Weak";
  const county = countyAt(data, lon, lat);

  return {
    lon,
    lat,
    radiusMi,
    score,
    grade,
    parts,
    nearestSub,
    strongestSub,
    subAtLeast,
    nearestHv,
    nearestEhv,
    gen: {
      totalMw,
      count: new Set(inRadius.map((p) => p.id)).size,
      byFuel: [...fuelMw.entries()].map(([fuel, mw]) => ({ fuel, mw })).sort((a, b) => b.mw - a.mw),
      top: inRadius.sort((a, b) => b.mw - a.mw).slice(0, 5),
      planned: { mw: planned.mw, count: planned.ids.size, buildingMw: planned.buildingMw },
    },
    highway,
    place,
    county,
    urban: inUrban(data, lon, lat),
    capacity: capacityAt(data.capacity, lon, lat),
    utility: utilityAt(data.utilities, lon, lat, county?.slice(-2) ?? null),
    queue: queueAt(data.queue, county),
    rail: railAt(data.rail, lon, lat),
    brownfields: brownfieldsNear(data.brownfields, lon, lat),
    gas: gasAt(data.gas, lon, lat),
    port: portNear(data.ports, lon, lat),
    labor: laborAt(data.labor, county),
    parcels: parcelsNear(data.parcels, lon, lat, county),
  };
}

export function fmtMi(mi: number | undefined | null) {
  if (mi == null || !isFinite(mi)) return "n/a";
  return mi < 0.1 ? "< 0.1 mi" : mi < 10 ? `${mi.toFixed(1)} mi` : `${Math.round(mi)} mi`;
}

export function fmtMw(mw: number) {
  return mw >= 1000 ? `${(mw / 1000).toFixed(1)} GW` : `${Math.round(mw).toLocaleString()} MW`;
}

// "2027-06" -> "June 2027"
export function monthName(ym: string) {
  const [y, m] = ym.split("-").map(Number);
  return new Date(y, (m || 1) - 1, 1).toLocaleString("en-US", { month: "long", year: "numeric" });
}

export function fmtKv(kv: number) {
  return kv > 0 ? `${Math.round(kv)} kV` : "unknown kV";
}

// Each county's polygons and outer box, built once, so best spots can look up hundreds of points.
type CountyBox = { name: string; polys: number[][][][]; minX: number; minY: number; maxX: number; maxY: number };
const countyBoxes = new WeakMap<object, CountyBox[]>();

function countyIndex(data: AtlasData) {
  let boxes = countyBoxes.get(data.counties);
  if (!boxes) {
    boxes = data.counties.features.map((f) => {
      const g = f.geometry;
      const polys = (g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : []) as number[][][][];
      let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
      for (const poly of polys)
        for (const [x, y] of poly[0]) {
          if (x < minX) minX = x;
          if (y < minY) minY = y;
          if (x > maxX) maxX = x;
          if (y > maxY) maxY = y;
        }
      return { name: `${f.properties.name} County, ${f.properties.state}`, polys, minX, minY, maxX, maxY };
    });
    countyBoxes.set(data.counties, boxes);
  }
  return boxes;
}

export function countyAt(data: AtlasData, lon: number, lat: number): string | null {
  for (const c of countyIndex(data)) {
    if (lon < c.minX || lon > c.maxX || lat < c.minY || lat > c.maxY) continue;
    for (const poly of c.polys) {
      if (inRing(poly[0], lon, lat) && !poly.slice(1).some((h) => inRing(h, lon, lat))) return c.name;
    }
  }
  return null;
}

const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
// "In Dallas, TX", "Near Dallas, TX" or "6 mi SE of Dallas, TX", so nearby sites get different names.
// How far out counts as "in" grows with the town: about half its radius at a typical US density.
// Far from any town it's the county.
export function placeLabel(r: Pick<SiteReport, "lon" | "lat" | "place" | "county">) {
  const p = r.place;
  if (!p) return r.county ? `In ${countyText(r.county)}` : `${r.lat.toFixed(3)}, ${r.lon.toFixed(3)}`;
  if (p.mi < 0.005 * Math.sqrt(p.pop)) return `In ${p.name}, ${p.state}`;
  if (p.mi < 1) return `Near ${p.name}, ${p.state}`;
  const toRad = Math.PI / 180;
  const y = Math.sin((r.lon - p.lon) * toRad) * Math.cos(r.lat * toRad);
  const x = Math.cos(p.lat * toRad) * Math.sin(r.lat * toRad) - Math.sin(p.lat * toRad) * Math.cos(r.lat * toRad) * Math.cos((r.lon - p.lon) * toRad);
  const dir = COMPASS[Math.round(((Math.atan2(y, x) / toRad + 360) % 360) / 45) % 8];
  return `${Math.round(p.mi)} mi ${dir} of ${p.name}, ${p.state}`;
}
