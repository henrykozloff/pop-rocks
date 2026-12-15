import type { AtlasData, LineProps } from "../lib/data";
import type { SiteModel } from "../lib/model";
import { decodeHighways } from "../lib/highways";

// A tiny, made up grid for tests. Every test builds only the pieces it needs,
// so a test reads like a picture: "a 345 kV substation half a mile north".

type Pt = [number, number]; // lon, lat

export type FakeGrid = {
  subs?: { at: Pt; kv: number }[];
  lines?: { path: Pt[]; kv: number; status?: LineProps["s"] }[];
  // Plants with the same id are one plant with two fuels. A plan date makes it a planned plant.
  plants?: { at: Pt; mw: number; fuel?: string; id?: number; plan?: string; stage?: string }[];
  cities?: { name: string; state: string; at: Pt; pop?: number }[];
  highways?: { name: string; path: Pt[] }[];
  // Land the app covers. Defaults to a big box around the middle of the US.
  covered?: Pt[];
};

// Haversine miles per degree of latitude, matching milesBetween in lib/score.ts
const MI_PER_DEG_LAT = (3958.8 * Math.PI) / 180;

// Move a point a number of miles north or east. Good enough for short hops.
export function north([lon, lat]: Pt, mi: number): Pt {
  return [lon, lat + mi / MI_PER_DEG_LAT];
}
export function east([lon, lat]: Pt, mi: number): Pt {
  return [lon + mi / (MI_PER_DEG_LAT * Math.cos((lat * Math.PI) / 180)), lat];
}

// A small model with one split: sites within 2 miles of a substation do better.
export const TINY_MODEL: SiteModel = {
  name: "test",
  trained: "2026-12-15",
  features: ["sub_mi"],
  labels: { sub_mi: "Substation distance" },
  base: 0,
  trees: [[0, 2, 1, -1]],
  nearbyPercentiles: [0.2, 0.4, 0.6, 0.8],
  nearbyMedians: { sub_mi: 5 },
  importance: [{ feature: "sub_mi", label: "Substation distance", share: 1 }],
  metrics: { aucModel: 0, aucRules: 0, aucNearby: 0, aucNearbyRules: 0 },
  training: { dataCenters: 0, nearbyLand: 0, randomLand: 0, states: 0 },
};

const BIG_BOX: Pt[] = [[-110, 30], [-90, 30], [-90, 45], [-110, 45], [-110, 30]];

// Lines in the app's compact form: 1e-4 degree integers in one delta chain, one piece per line
// (scripts/build_rail.py and scripts/build_highways.py write them this way).
export function chainOf(paths: Pt[][]) {
  let px = 0, py = 0;
  return paths.map((path) => {
    const d: number[] = [];
    for (const [x, y] of path) {
      const ix = Math.round(x * 1e4), iy = Math.round(y * 1e4);
      d.push(ix - px, iy - py);
      px = ix;
      py = iy;
    }
    return d;
  });
}

export function makeAtlas(g: FakeGrid = {}): AtlasData {
  const lines = (g.lines ?? []).map((l, i) => ({
    type: "Feature" as const,
    properties: { id: i, kv: l.kv, s: l.status ?? ("in" as const) },
    geometry: { type: "LineString" as const, coordinates: l.path },
  }));

  return {
    states: {
      type: "FeatureCollection",
      features: [{ type: "Feature", properties: { name: "Test", abbr: "TS", covered: true }, geometry: { type: "Polygon", coordinates: [g.covered ?? BIG_BOX] } }],
    },
    counties: { type: "FeatureCollection", features: [] },
    urban: { type: "FeatureCollection", features: [] },
    highways: decodeHighways({
      source: "test",
      url: "",
      asOf: "2025",
      classes: { "1": "interstate" },
      names: (g.highways ?? []).map((h) => h.name),
      groups: (g.highways ?? []).map((_, i) => [1, i]),
      runs: (g.highways ?? []).map(() => 1),
      c: chainOf((g.highways ?? []).map((h) => h.path)),
    }),
    lines: { type: "FeatureCollection", features: lines },
    substations: {
      type: "FeatureCollection",
      features: (g.subs ?? []).map((s, i) => ({
        type: "Feature",
        properties: { id: i, kv: s.kv, minKv: s.kv, n: 2, state: "TS" },
        geometry: { type: "Point", coordinates: s.at },
      })),
    },
    plants: {
      type: "FeatureCollection",
      features: (g.plants ?? []).map((p, i) => ({
        type: "Feature",
        properties: {
          id: p.id ?? i,
          name: `Plant ${i + 1}`,
          mw: p.mw,
          fuel: p.fuel ?? "Gas",
          year: 2010,
          operator: null,
          state: "TS",
          ...(p.plan ? { plan: p.plan, stage: p.stage ?? "proposed" } : {}),
        },
        geometry: { type: "Point", coordinates: p.at },
      })),
    },
    places: (g.cities ?? []).map((c) => ({ name: c.name, kind: "city" as const, state: c.state, lon: c.at[0], lat: c.at[1], pop: c.pop ?? 500_000 })),
    meta: { built: "test", states: ["TS"], counts: {} },
    model: TINY_MODEL,
    index: {
      lines: lines.map((f) => {
        const xs = f.geometry.coordinates.map((c) => c[0]);
        const ys = f.geometry.coordinates.map((c) => c[1]);
        return {
          kv: f.properties.kv,
          coords: f.geometry.coordinates.flat(),
          minX: Math.min(...xs),
          minY: Math.min(...ys),
          maxX: Math.max(...xs),
          maxY: Math.max(...ys),
          s: f.properties.s,
        };
      }),
    },
  };
}
