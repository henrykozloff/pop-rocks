import type { ExpressionSpecification as Ex, LayerSpecification, StyleSpecification } from "maplibre-gl";
import type { AtlasData } from "@/lib/data";
import { FUELS, UNKNOWN_KV_COLOR, VOLTAGE_TIERS } from "@/lib/constants";
import { SOURCES } from "./layers";

// How the map is drawn: a dark blue night, big power lines glowing pink and gold, small print kept
// quiet. Layers draw bottom to top in the order they are listed.

const INK = "#050912";
const BLUE = "#4b9cd3";
const TEAL = "#22d3c0";
// MapLibre draws the labels itself from the page's own font, so no font server is needed
const FONT = ["Inter Variable"];

export const EMPTY = { type: "FeatureCollection" as const, features: [] };

// Zoning districts and flood zones show from these zooms in, so only one or two markets load at a time
export const ZONING_ZOOM = 11;
export const FLOOD_ZOOM = 10;

const zoomed = (...stops: (number | Ex)[]) => ["interpolate", ["linear"], ["zoom"], ...stops] as Ex;
const byKv = (kv: number, over: number, under: number | Ex) => ["case", [">=", ["get", "kv"], kv], over, under] as Ex;
const planned = (yes: number | string | Ex, no: number | string | Ex) => ["case", ["has", "plan"], yes, no] as Ex;

const kvColor = ["step", ["get", "kv"], UNKNOWN_KV_COLOR, 0, VOLTAGE_TIERS[2].color, 115, VOLTAGE_TIERS[1].color, 345, VOLTAGE_TIERS[0].color] as Ex;
const fuelColor = ["match", ["get", "fuel"], ...FUELS.flatMap((f) => [f.id, f.color]), "#8ea3c4"] as unknown as Ex;

const ROUND = { "line-cap": "round", "line-join": "round" } as const;
const halo = { "text-halo-color": INK, "text-halo-width": 1.6 };

const land: LayerSpecification[] = [
  { id: "bg", type: "background", paint: { "background-color": INK } },
  { id: "states-fill", type: "fill", source: "states", paint: { "fill-color": ["case", ["get", "covered"], "#0c1730", "#081020"] } },
  { id: "urban", type: "fill", source: "urban", paint: { "fill-color": "#132445", "fill-opacity": 0.85 } },
  { id: "counties", type: "line", source: "counties", minzoom: 5.5, paint: { "line-color": "#2c4675", "line-width": 0.7 } },
  { id: "zoning-fill", type: "fill", source: "zoning", minzoom: ZONING_ZOOM, paint: { "fill-color": BLUE, "fill-opacity": ["case", ["==", ["get", "ind"], 1], 0.22, 0] } },
  {
    id: "zoning-line",
    type: "line",
    source: "zoning",
    minzoom: ZONING_ZOOM,
    paint: { "line-color": ["case", ["==", ["get", "ind"], 1], BLUE, "#2e4366"], "line-width": ["case", ["==", ["get", "ind"], 1], 0.9, 0.4] },
  },
  // Floodways, where building is very restricted, are the stronger teal
  { id: "flood-fill", type: "fill", source: "flood", minzoom: FLOOD_ZOOM, paint: { "fill-color": TEAL, "fill-opacity": ["case", ["==", ["get", "fw"], 1], 0.32, 0.16] } },
  { id: "flood-line", type: "line", source: "flood", minzoom: FLOOD_ZOOM, paint: { "line-color": TEAL, "line-width": 0.5, "line-opacity": 0.6 } },
  { id: "utilities", type: "line", source: "utilities", minzoom: 5, paint: { "line-color": "#8a74d0", "line-width": zoomed(5, 0.4, 10, 1.2), "line-opacity": 0.7, "line-dasharray": [4, 2] } },
  { id: "states-line", type: "line", source: "states", paint: { "line-color": ["case", ["get", "covered"], "#2c4675", "#1a2742"], "line-width": zoomed(3, 0.6, 8, 1.4) } },
];

const routes: LayerSpecification[] = [
  { id: "highways", type: "line", source: "highways", minzoom: 5, layout: ROUND, paint: { "line-color": "#22355c", "line-width": zoomed(5, ["case", ["==", ["get", "ex"], 1], 0.8, 0.5], 10, 2.2, 14, 4) } },
  {
    id: "gas",
    type: "line",
    source: "gas",
    minzoom: 5,
    paint: { "line-color": "#b09af0", "line-opacity": zoomed(5, 0.45, 10, 0.85), "line-width": zoomed(5, 0.5, 12, 1.6), "line-dasharray": [3, 2] },
  },
  {
    // Main lines first. Spurs, sidings and yards join in once zoomed in.
    id: "rail",
    type: "line",
    source: "rail",
    minzoom: 6,
    filter: ["any", ["==", ["get", "main"], 1], [">=", ["zoom"], 9]],
    layout: ROUND,
    paint: {
      "line-color": "#c2a27a",
      "line-opacity": zoomed(6, 0.5, 10, 0.85),
      "line-width": zoomed(6, ["case", ["==", ["get", "main"], 1], 0.6, 0.3], 12, ["case", ["==", ["get", "main"], 1], 2.2, 1.2]),
    },
  },
];

const grid: LayerSpecification[] = [
  {
    id: "hotspots",
    type: "heatmap",
    source: "heat",
    maxzoom: 14,
    filter: [">=", ["get", "kv"], 115],
    paint: {
      "heatmap-weight": ["interpolate", ["linear"], ["get", "kv"], 115, 0.15, 230, 0.45, 345, 0.8, 500, 1],
      "heatmap-intensity": zoomed(3, 0.6, 10, 1.6),
      "heatmap-radius": zoomed(3, 6, 7, 18, 10, 45, 13, 90),
      "heatmap-opacity": zoomed(8, 0.85, 11, 0.6, 14, 0),
      "heatmap-color": [
        "interpolate", ["linear"], ["heatmap-density"],
        0, "rgba(0,0,0,0)",
        0.15, "rgba(40,90,170,0.35)",
        0.4, "rgba(75,156,211,0.6)",
        0.65, "rgba(255,194,26,0.75)",
        0.9, "rgba(255,61,127,0.85)",
        1, "rgba(255,236,244,0.95)",
      ],
    },
  },
  {
    // Spare capacity on local lines: pink is nearly full, blue has room
    id: "capacity",
    type: "circle",
    source: "capacity",
    minzoom: 8,
    paint: {
      "circle-color": ["case", ["<", ["get", "mw"], 1], "#ff4f7b", ["<", ["get", "mw"], 5], "#ffc21a", BLUE],
      "circle-radius": zoomed(8, 0.8, 11, 1.6, 14, 4),
      "circle-opacity": zoomed(8, 0.3, 11, 0.6, 14, 0.8),
    },
  },
  {
    // A soft glow under the bigger lines, so they read first
    id: "lines-glow",
    type: "line",
    source: "lines",
    filter: [">=", ["get", "kv"], 115],
    layout: ROUND,
    paint: {
      "line-color": kvColor,
      "line-blur": zoomed(4, 2, 10, 6, 14, 10),
      "line-opacity": zoomed(4, 0.25, 8, 0.3, 12, 0.22),
      "line-width": zoomed(4, byKv(345, 4, 2.5), 10, byKv(345, 10, 7), 14, byKv(345, 16, 12)),
    },
  },
  {
    id: "lines",
    type: "line",
    source: "lines",
    layout: { ...ROUND, "line-sort-key": ["get", "kv"] },
    paint: {
      "line-color": kvColor,
      "line-opacity": zoomed(4, byKv(115, 0.9, 0), 6.5, byKv(115, 0.85, 0.15), 8, byKv(345, 0.9, byKv(115, 0.7, 0.5))),
      "line-width": zoomed(4, byKv(345, 1.2, byKv(220, 0.8, 0.35)), 10, byKv(345, 3, byKv(220, 2.2, 1.2)), 14, byKv(345, 5, byKv(220, 4, 2.5))),
    },
  },
  // Wide and invisible, so thin lines are easy to point at
  { id: "lines-hit", type: "line", source: "lines", minzoom: 7, paint: { "line-color": "#000", "line-opacity": 0, "line-width": 10 } },
];

const points: LayerSpecification[] = [
  {
    // Bigger dot, more power. Planned plants are hollow rings.
    id: "plants",
    type: "circle",
    source: "plants",
    paint: {
      "circle-color": planned(INK, fuelColor),
      "circle-opacity": zoomed(4, ["case", [">=", ["get", "mw"], 300], 0.9, 0.12], 7, ["case", [">=", ["get", "mw"], 50], 0.9, 0.45], 9, 0.9),
      "circle-stroke-opacity": zoomed(
        5, planned(["case", [">=", ["get", "mw"], 300], 0.9, 0.2], 0),
        7, planned(["case", [">=", ["get", "mw"], 50], 0.9, 0.45], 1),
        9, planned(0.9, 1),
      ),
      "circle-stroke-color": planned(fuelColor, INK),
      "circle-stroke-width": planned(1.5, 0.8),
      "circle-radius": zoomed(4, ["interpolate", ["linear"], ["sqrt", ["get", "mw"]], 1, 1.2, 70, 7], 10, ["interpolate", ["linear"], ["sqrt", ["get", "mw"]], 1, 3, 70, 18]),
    },
  },
  { id: "terminals", type: "circle", source: "terminals", minzoom: 5, paint: { "circle-color": "#e8d5b5", "circle-stroke-color": INK, "circle-stroke-width": 1, "circle-radius": zoomed(5, 2.5, 10, 5) } },
  { id: "brownfields", type: "circle", source: "brownfields", minzoom: 9, paint: { "circle-color": "#d99550", "circle-stroke-color": INK, "circle-stroke-width": 0.6, "circle-radius": zoomed(9, 2, 14, 5) } },
  {
    id: "parcels",
    type: "circle",
    source: "parcels",
    minzoom: 11,
    paint: {
      "circle-color": "#cfd8e3",
      "circle-opacity": 0.75,
      "circle-stroke-color": INK,
      "circle-stroke-width": 0.6,
      "circle-radius": zoomed(11, ["interpolate", ["linear"], ["sqrt", ["get", "acres"]], 0, 1.5, 10, 5], 15, ["interpolate", ["linear"], ["sqrt", ["get", "acres"]], 0, 3, 10, 12]),
    },
  },
  {
    id: "substations",
    type: "circle",
    source: "substations",
    minzoom: 7,
    paint: {
      "circle-color": INK,
      "circle-opacity": zoomed(8, byKv(115, 1, 0), 10, 1),
      "circle-stroke-color": kvColor,
      "circle-stroke-opacity": zoomed(8, byKv(115, 1, 0), 10, 1),
      "circle-stroke-width": zoomed(7, 1, 12, 2),
      "circle-radius": zoomed(7, byKv(220, 2.5, 1.5), 12, byKv(220, 6, 4)),
    },
  },
  // From the picked site to the grid it would plug into
  { id: "links", type: "line", source: "links", layout: ROUND, paint: { "line-color": "#f1f6fc", "line-width": 1.8, "line-dasharray": [1, 2.2] } },
];

// Labels skip themselves when there is no room, most important first
const labels: LayerSpecification[] = [
  {
    id: "line-labels",
    type: "symbol",
    source: "lines",
    minzoom: 10.5,
    filter: [">=", ["get", "kv"], 69],
    layout: { "symbol-placement": "line", "symbol-spacing": 320, "text-field": ["concat", ["to-string", ["round", ["get", "kv"]]], " kV"], "text-font": FONT, "text-size": 10.5, "symbol-sort-key": ["-", 0, ["get", "kv"]] },
    paint: { "text-color": "#f1f6fc", ...halo, "text-halo-width": 2.2 },
  },
  {
    id: "highway-labels",
    type: "symbol",
    source: "highways",
    minzoom: 8.5,
    layout: { "symbol-placement": "line", "symbol-spacing": 420, "text-field": ["get", "name"], "text-font": FONT, "text-size": 10 },
    paint: { "text-color": "#7d95bf", ...halo },
  },
  {
    id: "substation-labels",
    type: "symbol",
    source: "substations",
    minzoom: 11.5,
    filter: ["all", ["has", "name"], [">=", ["get", "kv"], ["step", ["zoom"], 115, 13, 0]]],
    layout: { "text-field": ["get", "name"], "text-font": FONT, "text-size": 10.5, "text-variable-anchor": ["top", "bottom", "left", "right"], "text-radial-offset": 0.9, "text-max-width": 9, "symbol-sort-key": ["-", 0, ["get", "kv"]] },
    paint: { "text-color": "#c9d7ec", ...halo },
  },
  {
    id: "towns",
    type: "symbol",
    source: "towns",
    // Bigger towns first, smaller ones as you zoom in
    filter: [">=", ["get", "pop"], ["step", ["zoom"], 450_000, 5, 300_000, 6, 150_000, 7, 60_000, 8, 25_000, 9, 10_000, 10, 4_000, 11, 0]],
    layout: {
      "text-field": ["get", "name"],
      "text-font": FONT,
      "text-size": zoomed(3, ["interpolate", ["linear"], ["get", "pop"], 0, 9.5, 3_000_000, 13], 12, ["interpolate", ["linear"], ["get", "pop"], 0, 11.5, 1_000_000, 17]),
      "text-max-width": 8,
      "text-padding": 6,
      "symbol-sort-key": ["-", 0, ["get", "pop"]],
    },
    paint: { "text-color": ["interpolate", ["linear"], ["get", "pop"], 0, "#8fa6c8", 500_000, "#d5e2f5"], ...halo },
  },
  {
    id: "link-labels",
    type: "symbol",
    source: "links",
    filter: ["==", ["geometry-type"], "Point"],
    layout: { "text-field": ["get", "label"], "text-font": FONT, "text-size": 12, "text-variable-anchor": ["top", "bottom", "left", "right"], "text-radial-offset": 1.3, "text-justify": "auto", "text-max-width": 14, "text-allow-overlap": false },
    paint: { "text-color": "#ffffff", "text-halo-color": INK, "text-halo-width": 2.4 },
  },
];

export function mapStyle(data: AtlasData): StyleSpecification {
  const geojson = (d: GeoJSON.FeatureCollection) => ({ type: "geojson" as const, data: d });
  const towns = {
    type: "FeatureCollection" as const,
    features: data.towns.map((t) => ({ type: "Feature" as const, properties: { name: t.name, pop: t.pop }, geometry: { type: "Point" as const, coordinates: [t.lon, t.lat] } })),
  };
  return {
    version: 8,
    sources: {
      states: geojson(data.states),
      urban: geojson(data.urban),
      towns: geojson(towns),
      links: geojson(EMPTY),
      zoning: geojson(EMPTY),
      flood: geojson(EMPTY),
      ...Object.fromEntries(Object.keys(SOURCES).map((id) => [id, geojson(EMPTY)])),
    },
    layers: [...land, ...routes, ...grid, ...points, ...labels],
  };
}
