import type { Backtest, SiteModel } from "./model";
import { decodeCapacity, type Capacity } from "./capacity";
import { indexUtilities, type QueueFile, type ServingFile, type Utilities, type UtilityIndex } from "./grid-context";
import { decodeRail, type Rail } from "./rail";
import { decodeBrownfields, type Brownfields } from "./brownfields";
import { decodeHighways, type Highways } from "./highways";
import { decodeGas, type Gas } from "./gas";
import { decodePorts, type Ports } from "./ports";
import { decodeParcels, type Parcels } from "./parcels";
import type { LaborFile } from "./labor";
import { decodeTowns, type Town, type TownsFile } from "./places";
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
  stage: Stage;
  states: FeatureCollection<Geometry, { name: string; abbr: string; covered: boolean }>;
  counties: FeatureCollection<Geometry, { name: string; state: string }>;
  urban: FeatureCollection;
  highways: Highways;
  lines: FeatureCollection<LineString, LineProps>;
  substations: FeatureCollection<Point, SubProps>;
  plants: FeatureCollection<Point, PlantProps>;
  places: Place[]; // big cities (the site models measure distance to them) and county centers
  towns: Town[]; // every town of 1,000 people or more, biggest first
  meta: { built: string; states: string[]; counts: Record<string, number>; plantsAsOf?: string | null; substationsAsOf?: string | null };
  capacity?: Capacity;
  utilitiesGeo?: Utilities;
  utilities?: UtilityIndex;
  queue?: QueueFile;
  model?: SiteModel;
  warehouseModel?: SiteModel;
  factoryModel?: SiteModel;
  rail?: Rail;
  brownfields?: Brownfields;
  gas?: Gas;
  ports?: Ports;
  labor?: LaborFile;
  parcels?: Parcels;
  backtest?: Backtest;
};

// The data arrives in three steps, so the map shows up right away and nobody waits for a layer
// they haven't asked for:
//   map      what the map draws first
//   answers  what the power answer needs
//   all      the site models and the rest of the site report
export type Stage = "map" | "answers" | "all";

async function load<T>(name: string): Promise<T> {
  // Relative path so the same build works on a server, in the desktop app and from a folder.
  const res = await fetch(`data/${name}.json`);
  if (!res.ok) throw new Error(`Could not load ${name}.json`);
  return res.json();
}
// Older data packages may miss a file. The app then says that fact is not loaded.
const optional = <T>(name: string) => load<T>(name).catch(() => undefined);
const decoded = <T, R>(file: T | undefined, decode: (file: T) => R) => (file === undefined ? undefined : decode(file));

const NONE = { type: "FeatureCollection" as const, features: [] };

async function loadMap(): Promise<AtlasData> {
  const [states, urban, highways, lines, substations, places, towns, meta] = await Promise.all([
    load<AtlasData["states"]>("states"),
    load<AtlasData["urban"]>("urban"),
    load<Parameters<typeof decodeHighways>[0]>("highways"),
    load<CompactLines>("lines"),
    load<CompactSubs>("substations"),
    load<Place[]>("places"),
    load<TownsFile>("towns"),
    load<AtlasData["meta"]>("meta"),
  ]);
  return {
    stage: "map",
    states,
    urban,
    counties: NONE,
    plants: NONE,
    highways: decodeHighways(highways),
    lines: decodeLines(lines),
    substations: decodeSubstations(substations),
    // Tidy Natural Earth names like "Ft.  Worth"
    towns: decodeTowns(towns),
    places: places.map((p) => ({ ...p, name: p.name.replace(/\s+/g, " ").replace(/^Ft\. /, "Fort ") })),
    meta,
  };
}

async function loadAnswers(): Promise<Partial<AtlasData>> {
  const [counties, plants, utilities, serving, capacity, queue] = await Promise.all([
    load<AtlasData["counties"]>("counties"),
    load<AtlasData["plants"]>("plants"),
    optional<Utilities>("utilities"),
    optional<ServingFile>("serving"),
    optional<Parameters<typeof decodeCapacity>[0]>("capacity"),
    optional<QueueFile>("queue"),
  ]);
  return {
    stage: "answers",
    counties,
    plants,
    utilitiesGeo: utilities,
    utilities: decoded(utilities, (u) => indexUtilities(u, serving)),
    capacity: decoded(capacity, decodeCapacity),
    queue,
  };
}

async function loadRest(): Promise<Partial<AtlasData>> {
  const [model, warehouseModel, factoryModel, backtest, rail, brownfields, gas, ports, labor, parcels] = await Promise.all([
    optional<SiteModel>("model"),
    optional<SiteModel>("warehouse_model"),
    optional<SiteModel>("factory_model"),
    optional<Backtest>("backtest"),
    optional<Parameters<typeof decodeRail>[0]>("rail"),
    optional<Parameters<typeof decodeBrownfields>[0]>("brownfields"),
    optional<Parameters<typeof decodeGas>[0]>("gas"),
    optional<Parameters<typeof decodePorts>[0]>("ports"),
    optional<LaborFile>("labor"),
    optional<Parameters<typeof decodeParcels>[0]>("parcels"),
  ]);
  return {
    stage: "all",
    model,
    warehouseModel,
    factoryModel,
    backtest,
    rail: decoded(rail, decodeRail),
    brownfields: decoded(brownfields, decodeBrownfields),
    gas: decoded(gas, decodeGas),
    ports: decoded(ports, decodePorts),
    labor,
    parcels: decoded(parcels, decodeParcels),
  };
}

// Calls onData after each step with everything loaded so far
export async function loadAtlas(onData: (data: AtlasData) => void): Promise<AtlasData> {
  let data = await loadMap();
  onData(data);
  data = { ...data, ...(await loadAnswers()) };
  onData(data);
  data = { ...data, ...(await loadRest()) };
  onData(data);
  return data;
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
