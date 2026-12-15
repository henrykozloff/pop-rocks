import type { Backtest, SiteModel } from "./model";
import { decodeCapacity, type Capacity } from "./capacity";
import { indexUtilities, type QueueFile, type Utilities, type UtilityIndex } from "./grid-context";
import { decodeRail, type Rail } from "./rail";
import { decodeBrownfields, type Brownfields } from "./brownfields";
import { decodeHighways, type Highways } from "./highways";
import { decodeGas, type Gas } from "./gas";
import { decodePorts, type Ports } from "./ports";
import { decodeParcels, type Parcels } from "./parcels";
import type { LaborFile } from "./labor";
import type { FeatureCollection, LineString, Point, Geometry } from "geojson";

export type LineProps = { id: number; kv: number; s: "in" | "uc" | "off" | "na" };
// Substations from OpenStreetMap (name, operator, voltages). est = 1 marks the few filled in from
// where transmission lines end, in places OpenStreetMap has no substation mapped.
export type SubProps = { id: number; kv: number; minKv: number; n: number; state: string; name?: string; op?: string; est?: number };
// One dot per plant and fuel, from EIA-860M. Planned plants carry "plan" (online month, like "2027-06") and "stage".
export type PlantProps = {
  id: number;
  name: string;
  mw: number;
  fuel: string;
  year: number | null;
  operator: string | null;
  state: string;
  mwh?: number;
  plan?: string | null;
  stage?: string;
};
export type Place = { name: string; kind: "city" | "county"; state: string; lon: number; lat: number; pop: number };

export type AtlasData = {
  states: FeatureCollection<Geometry, { name: string; abbr: string; covered: boolean }>;
  counties: FeatureCollection<Geometry, { name: string; state: string }>;
  urban: FeatureCollection;
  highways: Highways;
  lines: FeatureCollection<LineString, LineProps>;
  substations: FeatureCollection<Point, SubProps>;
  plants: FeatureCollection<Point, PlantProps>;
  places: Place[];
  meta: { built: string; states: string[]; counts: Record<string, number>; plantsAsOf?: string | null; substationsAsOf?: string | null };
  model: SiteModel;
  warehouseModel?: SiteModel;
  factoryModel?: SiteModel;
  capacity?: Capacity;
  utilitiesGeo?: Utilities;
  utilities?: UtilityIndex;
  queue?: QueueFile;
  rail?: Rail;
  brownfields?: Brownfields;
  gas?: Gas;
  ports?: Ports;
  labor?: LaborFile;
  parcels?: Parcels;
  backtest?: Backtest;
  index: SpatialIndex;
};

// Lightweight index used for "nearest" questions when a site is picked.
export type IndexedLine = { kv: number; coords: number[]; minX: number; minY: number; maxX: number; maxY: number; s: string };
export type SpatialIndex = { lines: IndexedLine[] };

const FILES = ["states", "counties", "urban", "highways", "lines", "substations", "plants", "places", "meta", "model"] as const;

export async function loadAtlas(onProgress?: (done: number, total: number) => void): Promise<AtlasData> {
  let done = 0;
  const entries = await Promise.all(
    FILES.map(async (name) => {
      // Relative path so the same build works on a server, in the desktop app and from a folder.
      const res = await fetch(`data/${name}.json`);
      if (!res.ok) throw new Error(`Could not load ${name}.json`);
      const json = await res.json();
      onProgress?.(++done, FILES.length);
      return [name, json] as const;
    }),
  );
  const raw = Object.fromEntries(entries) as Record<string, unknown>;
  // Second model, trained on Amazon fulfillment centers. Optional, so older builds still load.
  raw.warehouseModel = await fetch("data/warehouse_model.json").then((r) => (r.ok ? r.json() : undefined)).catch(() => undefined);
  // Optional files, so older data packages still load.
  const optional = (name: string) => fetch(`data/${name}.json`).then((r) => (r.ok ? r.json() : undefined)).catch(() => undefined);
  const [cap, utilities, queue, factoryModel, rail, brownfields, gas, ports, labor, parcels, backtest] = await Promise.all(
    ["capacity", "utilities", "queue", "factory_model", "rail", "brownfields", "gas", "ports", "labor", "parcels", "backtest"].map(optional),
  );
  // Spare capacity from the utilities that publish it (SCE, Con Edison, National Grid in NY, MA and RI).
  raw.capacity = cap ? decodeCapacity(cap) : undefined;
  // Which utility serves each place, with its industrial price (HIFLD territories, EIA-861).
  raw.utilitiesGeo = utilities;
  raw.utilities = utilities ? indexUtilities(utilities) : undefined;
  // Generation waiting to connect, by county (Berkeley Lab queues).
  raw.queue = queue;
  raw.factoryModel = factoryModel;
  // Freight rail and rail to truck terminals (BTS/FRA), and EPA brownfields.
  raw.rail = rail ? decodeRail(rail) : undefined;
  raw.brownfields = brownfields ? decodeBrownfields(brownfields) : undefined;
  // Gas pipelines (EIA), principal ports (Army Corps), county jobs and pay (BLS) and industrial parcels.
  raw.gas = gas ? decodeGas(gas) : undefined;
  raw.ports = ports ? decodePorts(ports) : undefined;
  raw.labor = labor;
  raw.parcels = parcels ? decodeParcels(parcels) : undefined;
  // How each site model did on regions it never saw (python/backtest.py).
  raw.backtest = backtest;
  // Interstates and freeways (FHWA National Highway System).
  raw.highways = decodeHighways(raw.highways as Parameters<typeof decodeHighways>[0]);
  // Tidy Natural Earth names like "Ft.  Worth"
  raw.places = (raw.places as Place[]).map((p) => ({ ...p, name: p.name.replace(/\s+/g, " ").replace(/^Ft\. /, "Fort ") }));
  const d = {
    ...raw,
    lines: decodeLines(raw.lines as CompactLines),
    substations: decodeSubstations(raw.substations as CompactSubs),
  } as Omit<AtlasData, "index">;
  return { ...d, index: buildIndex(d.lines) };
}

// The two big files ship as compact arrays (1e-4 degree integers) to keep the download small.
type CompactLines = { kv: number[]; s: string; c: number[][] };
type CompactSubs = { states: string[]; xy: number[]; kv: number[]; minKv: number[]; n: number[]; st: number[]; name?: string[]; op?: string[]; est?: number[] };
const STATUS: Record<string, LineProps["s"]> = { i: "in", u: "uc", o: "off", n: "na" };

function decodeLines(c: CompactLines): AtlasData["lines"] {
  const features = c.c.map((d, i) => {
    const coords: [number, number][] = [];
    let x = 0, y = 0;
    for (let k = 0; k < d.length; k += 2) {
      x += d[k];
      y += d[k + 1];
      coords.push([x / 1e4, y / 1e4]);
    }
    return {
      type: "Feature" as const,
      properties: { id: i, kv: c.kv[i], s: STATUS[c.s[i]] ?? "na" },
      geometry: { type: "LineString" as const, coordinates: coords },
    };
  });
  return { type: "FeatureCollection", features };
}

function decodeSubstations(c: CompactSubs): AtlasData["substations"] {
  const features = c.kv.map((kv, i) => ({
    type: "Feature" as const,
    properties: {
      id: i,
      kv,
      minKv: c.minKv[i],
      n: c.n[i],
      state: c.states[c.st[i]],
      ...(c.name?.[i] ? { name: c.name[i] } : {}),
      ...(c.op?.[i] ? { op: c.op[i] } : {}),
      ...(c.est?.[i] ? { est: 1 } : {}),
    },
    geometry: { type: "Point" as const, coordinates: [c.xy[2 * i] / 1e4, c.xy[2 * i + 1] / 1e4] },
  }));
  return { type: "FeatureCollection", features };
}

function buildIndex(lines: AtlasData["lines"]): SpatialIndex {
  return {
    lines: lines.features.map((f) => {
      const flat: number[] = [];
      let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
      for (const [x, y] of f.geometry.coordinates) {
        flat.push(x, y);
        if (x < minX) minX = x;
        if (y < minY) minY = y;
        if (x > maxX) maxX = x;
        if (y > maxY) maxY = y;
      }
      return { kv: f.properties.kv, coords: flat, minX, minY, maxX, maxY, s: f.properties.s };
    }),
  };
}
