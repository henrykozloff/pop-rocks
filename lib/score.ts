import type { AtlasData, PlantProps, SubProps } from "./data";
import { capacityAt, type SiteCapacity } from "./capacity";
import { queueAt, utilityAt, type CountyQueue, type SiteUtility } from "./grid-context";
import { inUrban } from "./model";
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

const MI_PER_DEG = 69.0;

export function milesBetween(lon1: number, lat1: number, lon2: number, lat2: number) {
  const r = 3958.8;
  const toRad = Math.PI / 180;
  const dLat = (lat2 - lat1) * toRad;
  const dLon = (lon2 - lon1) * toRad;
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * toRad) * Math.cos(lat2 * toRad) * Math.sin(dLon / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(a));
}

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

export type ScorePart = { key: string; label: string; points: number; max: number; detail: string };

export type SiteReport = {
  lon: number;
  lat: number;
  radiusMi: number;
  score: number;
  grade: "Excellent" | "Strong" | "Moderate" | "Weak";
  parts: ScorePart[];
  nearestSub: { props: SubProps; lon: number; lat: number; mi: number } | null;
  strongestSub: { props: SubProps; lon: number; lat: number; mi: number } | null;
  nearestHv: { kv: number; lon: number; lat: number; mi: number } | null;
  nearestEhv: { kv: number; lon: number; lat: number; mi: number } | null;
  gen: {
    totalMw: number;
    count: number;
    byFuel: { fuel: string; mw: number }[];
    top: (PlantProps & { mi: number })[];
    planned: { mw: number; count: number; buildingMw: number };
  };
  highway: SiteHighway | null;
  place: { name: string; state: string; mi: number; lon: number; lat: number } | null;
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

// Nearest point on a polyline (flat [x0,y0,x1,y1,...]) using a local flat projection.
export function nearestOnPolyline(coords: number[], lon: number, lat: number) {
  const kx = Math.cos((lat * Math.PI) / 180);
  let best = Infinity, bx = 0, by = 0;
  for (let i = 0; i < coords.length - 2; i += 2) {
    const ax = (coords[i] - lon) * kx, ay = coords[i + 1] - lat;
    const cx = (coords[i + 2] - lon) * kx, cy = coords[i + 3] - lat;
    const dx = cx - ax, dy = cy - ay;
    const len = dx * dx + dy * dy;
    const t = len ? clamp01(-(ax * dx + ay * dy) / len) : 0;
    const px = ax + t * dx, py = ay + t * dy;
    const d = px * px + py * py;
    if (d < best) {
      best = d;
      bx = px / kx + lon;
      by = py + lat;
    }
  }
  return { mi: Math.sqrt(best) * MI_PER_DEG, lon: bx, lat: by };
}

export function nearestLine(data: AtlasData, lon: number, lat: number, minKv: number) {
  const kx = Math.cos((lat * Math.PI) / 180);
  let best: { kv: number; lon: number; lat: number; mi: number } | null = null;
  for (const l of data.index.lines) {
    if (l.kv < minKv || l.s === "off") continue;
    if (best) {
      // Skip lines whose bounding box is already farther than the best hit.
      const dx = Math.max(l.minX - lon, 0, lon - l.maxX) * kx;
      const dy = Math.max(l.minY - lat, 0, lat - l.maxY);
      if (Math.hypot(dx, dy) * MI_PER_DEG > best.mi) continue;
    }
    const hit = nearestOnPolyline(l.coords, lon, lat);
    if (!best || hit.mi < best.mi) best = { kv: l.kv, ...hit };
  }
  return best;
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
  let nearestSub: SiteReport["nearestSub"] = null;
  let strongestSub: SiteReport["strongestSub"] = null;
  for (const f of data.substations.features) {
    const [x, y] = f.geometry.coordinates;
    if (Math.abs(y - lat) > 0.6) continue;
    const mi = milesBetween(lon, lat, x, y);
    if (!nearestSub || mi < nearestSub.mi) nearestSub = { props: f.properties, lon: x, lat: y, mi };
    if (mi <= 5 && (!strongestSub || f.properties.kv > strongestSub.props.kv || (f.properties.kv === strongestSub.props.kv && mi < strongestSub.mi)))
      strongestSub = { props: f.properties, lon: x, lat: y, mi };
  }

  const nearestHv = nearestLine(data, lon, lat, 220);
  const nearestEhv = nearestLine(data, lon, lat, 345);

  // Generation inside the radius
  const fuelMw = new Map<string, number>();
  const inRadius: (PlantProps & { mi: number })[] = [];
  const planned = { mw: 0, buildingMw: 0, ids: new Set<number>() };
  for (const f of data.plants.features) {
    const [x, y] = f.geometry.coordinates;
    if (Math.abs(y - lat) > radiusMi / 60) continue;
    const mi = milesBetween(lon, lat, x, y);
    if (mi > radiusMi) continue;
    if (f.properties.plan !== undefined) {
      planned.mw += f.properties.mw;
      planned.ids.add(f.properties.id);
      if (f.properties.stage === "under construction" || f.properties.stage === "built, not yet running") planned.buildingMw += f.properties.mw;
      continue;
    }
    inRadius.push({ ...f.properties, mi });
    fuelMw.set(f.properties.fuel, (fuelMw.get(f.properties.fuel) ?? 0) + f.properties.mw);
  }
  const totalMw = inRadius.reduce((s, p) => s + p.mw, 0);

  // Logistics context
  const highway = highwayNear(data.highways, lon, lat);
  let place: SiteReport["place"] = null;
  for (const p of data.places) {
    if (p.kind !== "city") continue;
    const mi = milesBetween(lon, lat, p.lon, p.lat);
    if (!place || mi < place.mi) place = { name: p.name, state: p.state, mi, lon: p.lon, lat: p.lat };
  }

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
    utility: utilityAt(data.utilities, lon, lat),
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

type Ring = number[][];
function inRing(ring: Ring, x: number, y: number) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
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
// "In Dallas, TX" or "6 mi SE of Dallas, TX", so nearby sites get different names.
export function placeLabel(r: Pick<SiteReport, "lon" | "lat" | "place">) {
  const p = r.place;
  if (!p) return `${r.lat.toFixed(3)}, ${r.lon.toFixed(3)}`;
  if (p.mi < 2) return `In ${p.name}, ${p.state}`;
  const toRad = Math.PI / 180;
  const y = Math.sin((r.lon - p.lon) * toRad) * Math.cos(r.lat * toRad);
  const x = Math.cos(p.lat * toRad) * Math.sin(r.lat * toRad) - Math.sin(p.lat * toRad) * Math.cos(r.lat * toRad) * Math.cos((r.lon - p.lon) * toRad);
  const dir = COMPASS[Math.round(((Math.atan2(y, x) / toRad + 360) % 360) / 45) % 8];
  return `${Math.round(p.mi)} mi ${dir} of ${p.name}, ${p.state}`;
}
