import type { FeatureCollection } from "geojson";
import type { AtlasData } from "@/lib/data";
import { brownfieldsGeojson } from "@/lib/brownfields";
import { capacityGeojson } from "@/lib/capacity";
import { gasGeojson } from "@/lib/gas";
import { highwaysGeojson } from "@/lib/highways";
import { parcelsGeojson } from "@/lib/parcels";
import { railGeojson, terminalsGeojson } from "@/lib/rail";

// Every layer a person can turn on, in the order the panel lists them. This one table drives the
// switches in the panel, the key on the map, and which map layers show.

// How the layer looks on the map: lines, rings, dots, dashes or shaded patches in these colors
type Swatch = { shape: "line" | "ring" | "dot" | "dash" | "patch"; color: string; name?: string };

export type LayerId = (typeof LAYERS)[number]["id"];

export const LAYERS = [
  {
    id: "lines",
    name: "Power lines",
    hint: "The big wires between towns. Lines on street poles aren't in public national data",
    on: true,
    map: ["lines", "lines-glow", "lines-hit", "line-labels"],
    swatches: [
      { shape: "line", color: "#ff3d7f", name: "345 kV and up" },
      { shape: "line", color: "#ffc21a", name: "115 to 300 kV" },
      { shape: "line", color: "#4f78b8", name: "Under 115 kV" },
    ],
  },
  { id: "substations", name: "Substations", hint: "Where a site plugs into the grid", on: true, map: ["substations", "substation-labels"], swatches: [{ shape: "ring", color: "#ffc21a", name: "Substation" }] },
  {
    id: "capacity",
    name: "Spare capacity",
    hint: "How much new load each local line can take, where the utility publishes it. Zoom in to a city",
    on: true,
    map: ["capacity"],
    swatches: [
      { shape: "dot", color: "#ff4f7b", name: "Under 1 MW spare" },
      { shape: "dot", color: "#ffc21a", name: "1 to 5 MW" },
      { shape: "dot", color: "#4b9cd3", name: "Over 5 MW" },
    ],
  },
  {
    id: "plants",
    name: "Power plants",
    hint: "Bigger dot, more power. Rings are planned",
    on: false,
    map: ["plants"],
    swatches: [
      { shape: "dot", color: "#ff7a1a", name: "Gas, coal and oil" },
      { shape: "dot", color: "#a98bff", name: "Nuclear and hydro" },
      { shape: "dot", color: "#2fe38a", name: "Solar, wind and batteries" },
    ],
  },
  { id: "hotspots", name: "Strong grid glow", hint: "Lights up where big substations cluster", on: false, map: ["hotspots"], swatches: [{ shape: "patch", color: "#ff3d7f", name: "Strong grid" }] },
  { id: "highways", name: "Freeways", hint: "Interstates and other freeways", on: true, map: ["highways", "highway-labels"], swatches: [{ shape: "line", color: "#3a5486", name: "Freeway" }] },
  { id: "rail", name: "Freight rail", hint: "Tracks, and terminals where trains meet trucks", on: false, map: ["rail", "terminals"], swatches: [{ shape: "line", color: "#c2a27a", name: "Freight rail" }] },
  { id: "gas", name: "Gas pipelines", hint: "The big transmission lines, not local mains", on: false, map: ["gas"], swatches: [{ shape: "dash", color: "#b09af0", name: "Gas pipeline" }] },
  { id: "zoning", name: "Industrial zoning", hint: "Ten metro areas so far. Zoom in to a city", on: false, map: ["zoning-fill", "zoning-line"], swatches: [{ shape: "patch", color: "#4b9cd3", name: "Zoned industrial" }] },
  { id: "flood", name: "Flood zones", hint: "FEMA 100 year zones for the same ten metros. Zoom in", on: false, map: ["flood-fill", "flood-line"], swatches: [{ shape: "patch", color: "#22d3c0", name: "Flood zone" }] },
  { id: "brownfields", name: "Brownfields", hint: "Old industrial land studied or cleaned up with EPA money. Zoom in", on: false, map: ["brownfields"], swatches: [{ shape: "dot", color: "#d99550", name: "Brownfield" }] },
  { id: "parcels", name: "Industrial parcels", hint: "New Jersey and the Pittsburgh area only. Zoom in", on: false, map: ["parcels"], swatches: [{ shape: "dot", color: "#cfd8e3", name: "Industrial parcel" }] },
  { id: "utilities", name: "Utility territories", hint: "Who sells the power where. They overlap a lot", on: false, map: ["utilities"], swatches: [{ shape: "dash", color: "#8a74d0", name: "Utility border" }] },
  { id: "counties", name: "County lines", hint: "", on: false, map: ["counties"], swatches: [{ shape: "line", color: "#2c4675", name: "County" }] },
] as const satisfies readonly { id: string; name: string; hint: string; on: boolean; map: readonly string[]; swatches: readonly Swatch[] }[];

export type LayerSwitches = Record<LayerId, boolean>;
export const START_LAYERS = Object.fromEntries(LAYERS.map((l) => [l.id, l.on])) as LayerSwitches;

// The data behind each map source, filled in the first time a layer that needs it is turned on.
// Zoning and flood zones load by market instead (see map-view.tsx).
export const SOURCES: Record<string, { layer: LayerId; build: (d: AtlasData) => FeatureCollection | null }> = {
  lines: { layer: "lines", build: (d) => d.lines },
  substations: { layer: "substations", build: (d) => d.substations },
  heat: { layer: "hotspots", build: (d) => d.substations },
  highways: { layer: "highways", build: (d) => highwaysGeojson(d.highways) },
  plants: { layer: "plants", build: (d) => (d.plants.features.length ? d.plants : null) },
  counties: { layer: "counties", build: (d) => (d.counties.features.length ? d.counties : null) },
  capacity: { layer: "capacity", build: (d) => (d.capacity ? capacityGeojson(d.capacity) : null) },
  utilities: { layer: "utilities", build: (d) => d.utilitiesGeo ?? null },
  rail: { layer: "rail", build: (d) => (d.rail ? railGeojson(d.rail) : null) },
  terminals: { layer: "rail", build: (d) => (d.rail ? terminalsGeojson(d.rail) : null) },
  gas: { layer: "gas", build: (d) => (d.gas ? gasGeojson(d.gas) : null) },
  brownfields: { layer: "brownfields", build: (d) => (d.brownfields ? brownfieldsGeojson(d.brownfields) : null) },
  parcels: { layer: "parcels", build: (d) => (d.parcels ? parcelsGeojson(d.parcels) : null) },
};
