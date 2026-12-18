"use client";

import { useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import type { GeoJSONSource, Map as MLMap, StyleSpecification, ExpressionSpecification, MapMouseEvent } from "maplibre-gl";
import type { AtlasData } from "@/lib/data";
import type { SiteReport } from "@/lib/score";
import type { Bounds, Spot } from "@/lib/spots";
import { fmtKv, fmtMi, fmtMw, monthName } from "@/lib/score";
import { capacityGeojson, fmtCap } from "@/lib/capacity";
import { FUELS, UNKNOWN_KV_COLOR, US_BOUNDS, VOLTAGE_TIERS } from "@/lib/constants";
import { zoningGeojson, zoningIndex } from "@/lib/zoning";
import { floodGeojson, floodIndex } from "@/lib/flood";
import { railGeojson, terminalsGeojson } from "@/lib/rail";
import { brownfieldsGeojson } from "@/lib/brownfields";
import { highwaysGeojson } from "@/lib/highways";
import { gasGeojson } from "@/lib/gas";
import { fmtAcres, parcelsGeojson } from "@/lib/parcels";
import { boxesMeet } from "@/lib/polygons";

export type LayerState = {
  hotspots: boolean;
  lines: boolean;
  substations: boolean;
  plants: boolean;
  highways: boolean;
  urban: boolean;
  counties: boolean;
  capacity: boolean;
  utilities: boolean;
  zoning: boolean;
  rail: boolean;
  brownfields: boolean;
  flood: boolean;
  gas: boolean;
  parcels: boolean;
};

// Zoning districts and flood zones show from these zooms in, so only one or two markets load at a time.
const ZONING_ZOOM = 11;
const FLOOD_ZOOM = 10;

export type MapViewProps = {
  data: AtlasData;
  layers: LayerState;
  minKv: number;
  fuels: string[];
  minMw: number;
  hotspotKv: number;
  report: SiteReport | null;
  flyTo: { bounds?: [number, number, number, number]; center?: [number, number]; zoom?: number; key: number } | null;
  onPick: (lon: number, lat: number) => void;
  onCursor: (info: { lon: number; lat: number; zoom: number } | null) => void;
  onView?: (b: Bounds) => void;
  spots?: Spot[];
  // Pixels covered by the floating side panel (left) and site report (right).
  inset?: { left: number; right: number };
};

const esc = (s: unknown) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

const kvColor: ExpressionSpecification = [
  "step",
  ["get", "kv"],
  UNKNOWN_KV_COLOR,
  0, VOLTAGE_TIERS[2].color,
  115, VOLTAGE_TIERS[1].color,
  345, VOLTAGE_TIERS[0].color,
];

const fuelColor = ["match", ["get", "fuel"], ...FUELS.flatMap((f) => [f.id, f.color]), "#8ea3c4"] as unknown as ExpressionSpecification;

function circlePolygon(lon: number, lat: number, miles: number, steps = 96) {
  const coords: [number, number][] = [];
  const dLat = miles / 69;
  const dLon = miles / (69 * Math.cos((lat * Math.PI) / 180));
  for (let i = 0; i <= steps; i++) {
    const a = (i / steps) * Math.PI * 2;
    coords.push([lon + dLon * Math.cos(a), lat + dLat * Math.sin(a)]);
  }
  return { type: "Feature" as const, properties: {}, geometry: { type: "Polygon" as const, coordinates: [coords] } };
}

const empty = { type: "FeatureCollection" as const, features: [] };

// Start MapLibre's worker from a blob URL. The "#.cjs" suffix tells MapLibre
// to run it as a classic worker, which works on any host, including sandboxed previews.
let workerReady: Promise<void> | null = null;
function prepareWorker() {
  workerReady ??= fetch("vendor/maplibre-worker.js")
    .then((r) => r.text())
    .then((code) => {
      const url = URL.createObjectURL(new Blob([code], { type: "text/javascript" }));
      maplibregl.setWorkerUrl(`${url}#worker.cjs`);
    });
  return workerReady;
}

export function MapView({ data, layers, minKv, fuels, minMw, hotspotKv, report, flyTo, onPick, onCursor, onView, spots, inset }: MapViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MLMap | null>(null);
  // True once the map's "load" event has fired. map.isStyleLoaded() is not used for this: it stays
  // false while large sources are still loading, and "load" never fires a second time.
  const readyRef = useRef(false);
  const siteMarker = useRef<maplibregl.Marker | null>(null);
  const labelMarkers = useRef<maplibregl.Marker[]>([]);
  const spotMarkers = useRef<maplibregl.Marker[]>([]);
  // Counts map loads, so effects that need a live map run again once it is ready.
  const [loaded, setLoaded] = useState(0);
  const cb = useRef({ onPick, onCursor, onView });
  cb.current = { onPick, onCursor, onView };
  const insetRef = useRef({ left: 0, right: 0 });
  insetRef.current = inset ?? { left: 0, right: 0 };

  // Create the map once
  useEffect(() => {
    let cancelled = false;
    let map: MLMap | null = null;
    prepareWorker().then(() => {
      if (!cancelled && containerRef.current) map = init(containerRef.current);
    });
    return () => {
      cancelled = true;
      map?.remove();
      mapRef.current = null;
      readyRef.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);

  function init(container: HTMLDivElement) {
    const style: StyleSpecification = {
      version: 8,
      sources: {
        states: { type: "geojson", data: data.states },
        counties: { type: "geojson", data: data.counties },
        urban: { type: "geojson", data: data.urban },
        highways: { type: "geojson", data: highwaysGeojson(data.highways) },
        lines: { type: "geojson", data: data.lines },
        substations: { type: "geojson", data: data.substations },
        plants: { type: "geojson", data: data.plants },
        capacity: { type: "geojson", data: data.capacity ? capacityGeojson(data.capacity) : empty },
        utilities: { type: "geojson", data: data.utilitiesGeo ?? empty },
        zoning: { type: "geojson", data: empty },
        flood: { type: "geojson", data: empty },
        rail: { type: "geojson", data: data.rail ? railGeojson(data.rail) : empty },
        terminals: { type: "geojson", data: data.rail ? terminalsGeojson(data.rail) : empty },
        brownfields: { type: "geojson", data: data.brownfields ? brownfieldsGeojson(data.brownfields) : empty },
        gas: { type: "geojson", data: data.gas ? gasGeojson(data.gas) : empty },
        parcels: { type: "geojson", data: data.parcels ? parcelsGeojson(data.parcels) : empty },
        radius: { type: "geojson", data: empty },
        connectors: { type: "geojson", data: empty },
      },
      layers: [
        { id: "bg", type: "background", paint: { "background-color": "#050912" } },
        {
          id: "states-fill",
          type: "fill",
          source: "states",
          paint: { "fill-color": ["case", ["get", "covered"], "#0c1730", "#081020"] },
        },
        { id: "urban", type: "fill", source: "urban", paint: { "fill-color": "#132445", "fill-opacity": 0.85 } },
        {
          id: "counties",
          type: "line",
          source: "counties",
          minzoom: 5.5,
          paint: { "line-color": "#16243f", "line-width": 0.6 },
        },
        {
          // Industrial zoning in Carolina blue, other districts as faint outlines.
          id: "zoning-fill",
          type: "fill",
          source: "zoning",
          minzoom: ZONING_ZOOM,
          paint: { "fill-color": "#4b9cd3", "fill-opacity": ["case", ["==", ["get", "ind"], 1], 0.22, 0] },
        },
        {
          id: "zoning-line",
          type: "line",
          source: "zoning",
          minzoom: ZONING_ZOOM,
          paint: { "line-color": ["case", ["==", ["get", "ind"], 1], "#4b9cd3", "#2e4366"], "line-width": ["case", ["==", ["get", "ind"], 1], 0.9, 0.4] },
        },
        {
          // FEMA 100 year flood zones in teal, floodways stronger.
          id: "flood-fill",
          type: "fill",
          source: "flood",
          minzoom: FLOOD_ZOOM,
          paint: { "fill-color": "#22d3c0", "fill-opacity": ["case", ["==", ["get", "fw"], 1], 0.32, 0.16] },
        },
        {
          id: "flood-line",
          type: "line",
          source: "flood",
          minzoom: FLOOD_ZOOM,
          paint: { "line-color": "#22d3c0", "line-width": 0.5, "line-opacity": 0.6 },
        },
        {
          // Who serves the power: utility service territories as thin outlines.
          id: "utilities",
          type: "line",
          source: "utilities",
          minzoom: 5,
          paint: { "line-color": "#8a74d0", "line-width": ["interpolate", ["linear"], ["zoom"], 5, 0.4, 10, 1.2], "line-opacity": 0.7, "line-dasharray": [4, 2] },
        },
        {
          id: "states-line",
          type: "line",
          source: "states",
          paint: { "line-color": ["case", ["get", "covered"], "#2c4675", "#1a2742"], "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.6, 8, 1.4] },
        },
        {
          id: "highways",
          type: "line",
          source: "highways",
          minzoom: 5,
          layout: { "line-cap": "round", "line-join": "round" },
          paint: { "line-color": "#22355c", "line-width": ["interpolate", ["linear"], ["zoom"], 5, ["case", ["==", ["get", "ex"], 1], 0.8, 0.5], 10, 2.2, 14, 4] },
        },
        {
          // Natural gas transmission pipelines: thin dashed violet lines.
          id: "gas",
          type: "line",
          source: "gas",
          minzoom: 5,
          paint: {
            "line-color": "#b09af0",
            "line-opacity": ["interpolate", ["linear"], ["zoom"], 5, 0.45, 10, 0.85],
            "line-width": ["interpolate", ["linear"], ["zoom"], 5, 0.5, 12, 1.6],
            "line-dasharray": [3, 2],
          },
        },
        {
          // Freight rail: main lines from mid zoom, spurs, sidings and yards once zoomed in.
          id: "rail",
          type: "line",
          source: "rail",
          minzoom: 6,
          filter: ["any", ["==", ["get", "main"], 1], [">=", ["zoom"], 9]],
          layout: { "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": "#c2a27a",
            "line-opacity": ["interpolate", ["linear"], ["zoom"], 6, 0.5, 10, 0.85],
            "line-width": ["interpolate", ["linear"], ["zoom"], 6, ["case", ["==", ["get", "main"], 1], 0.6, 0.3], 12, ["case", ["==", ["get", "main"], 1], 2.2, 1.2]],
          },
        },
        {
          id: "hotspots",
          type: "heatmap",
          source: "substations",
          maxzoom: 14,
          filter: [">=", ["get", "kv"], 115],
          paint: {
            "heatmap-weight": ["interpolate", ["linear"], ["get", "kv"], 115, 0.15, 230, 0.45, 345, 0.8, 500, 1],
            "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 3, 0.6, 10, 1.6],
            "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 6, 7, 18, 10, 45, 13, 90],
            "heatmap-opacity": ["interpolate", ["linear"], ["zoom"], 8, 0.85, 11, 0.6, 14, 0],
            "heatmap-color": [
              "interpolate",
              ["linear"],
              ["heatmap-density"],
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
          // Spare capacity on local lines where the utility publishes it: pink is nearly full, blue has room.
          id: "capacity",
          type: "circle",
          source: "capacity",
          minzoom: 8,
          paint: {
            "circle-color": ["case", ["<", ["get", "mw"], 1], "#ff4f7b", ["<", ["get", "mw"], 5], "#ffc21a", "#4b9cd3"],
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 0.8, 11, 1.6, 14, 4],
            "circle-opacity": ["interpolate", ["linear"], ["zoom"], 8, 0.3, 11, 0.6, 14, 0.8],
          },
        },
        {
          // A soft glow under the regional and backbone lines, so the big wires read first.
          id: "lines-glow",
          type: "line",
          source: "lines",
          filter: [">=", ["get", "kv"], 115],
          layout: { "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": kvColor,
            "line-blur": ["interpolate", ["linear"], ["zoom"], 4, 2, 10, 6, 14, 10],
            "line-opacity": ["interpolate", ["linear"], ["zoom"], 4, 0.25, 8, 0.3, 12, 0.22],
            "line-width": [
              "interpolate", ["linear"], ["zoom"],
              4, ["case", [">=", ["get", "kv"], 345], 4, 2.5],
              10, ["case", [">=", ["get", "kv"], 345], 10, 7],
              14, ["case", [">=", ["get", "kv"], 345], 16, 12],
            ],
          },
        },
        {
          id: "lines",
          type: "line",
          source: "lines",
          layout: { "line-cap": "round", "line-join": "round", "line-sort-key": ["get", "kv"] },
          paint: {
            "line-color": kvColor,
            "line-opacity": [
              "interpolate", ["linear"], ["zoom"],
              4, ["case", [">=", ["get", "kv"], 115], 0.9, 0],
              6.5, ["case", [">=", ["get", "kv"], 115], 0.85, 0.15],
              8, ["case", [">=", ["get", "kv"], 345], 0.9, [">=", ["get", "kv"], 115], 0.7, 0.5],
            ],
            "line-width": [
              "interpolate", ["linear"], ["zoom"],
              4, ["case", [">=", ["get", "kv"], 345], 1.2, [">=", ["get", "kv"], 220], 0.8, 0.35],
              10, ["case", [">=", ["get", "kv"], 345], 3, [">=", ["get", "kv"], 220], 2.2, 1.2],
              14, ["case", [">=", ["get", "kv"], 345], 5, [">=", ["get", "kv"], 220], 4, 2.5],
            ],
          },
        },
        {
          id: "lines-hit",
          type: "line",
          source: "lines",
          minzoom: 7,
          paint: { "line-color": "#000", "line-opacity": 0, "line-width": 10 },
        },
        {
          id: "radius-fill",
          type: "fill",
          source: "radius",
          paint: { "fill-color": "#4b9cd3", "fill-opacity": 0.06 },
        },
        {
          id: "radius-line",
          type: "line",
          source: "radius",
          paint: { "line-color": "#4b9cd3", "line-width": 1.2, "line-dasharray": [3, 3], "line-opacity": 0.7 },
        },
        {
          id: "plants",
          type: "circle",
          source: "plants",
          // Planned plants are hollow rings in their fuel color.
          paint: {
            "circle-color": ["case", ["has", "plan"], "#050912", fuelColor],
            "circle-opacity": [
              "interpolate", ["linear"], ["zoom"],
              4, ["case", [">=", ["get", "mw"], 300], 0.9, 0.12],
              7, ["case", [">=", ["get", "mw"], 50], 0.9, 0.45],
              9, 0.9,
            ],
            "circle-stroke-opacity": [
              "interpolate", ["linear"], ["zoom"],
              5, ["case", ["has", "plan"], ["case", [">=", ["get", "mw"], 300], 0.9, 0.2], 0],
              7, ["case", ["has", "plan"], ["case", [">=", ["get", "mw"], 50], 0.9, 0.45], 1],
              9, ["case", ["has", "plan"], 0.9, 1],
            ],
            "circle-stroke-color": ["case", ["has", "plan"], fuelColor, "#050912"],
            "circle-stroke-width": ["case", ["has", "plan"], 1.5, 0.8],
            "circle-radius": [
              "interpolate", ["linear"], ["zoom"],
              4, ["interpolate", ["linear"], ["sqrt", ["get", "mw"]], 1, 1.2, 70, 7],
              10, ["interpolate", ["linear"], ["sqrt", ["get", "mw"]], 1, 3, 70, 18],
            ],
          },
        },
        {
          // Rail to truck terminals: sand colored dots with a dark edge.
          id: "terminals",
          type: "circle",
          source: "terminals",
          minzoom: 5,
          paint: {
            "circle-color": "#e8d5b5",
            "circle-stroke-color": "#050912",
            "circle-stroke-width": 1,
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 5, 2.5, 10, 5],
          },
        },
        {
          // EPA brownfields: old industrial land, small ochre dots once zoomed in.
          id: "brownfields",
          type: "circle",
          source: "brownfields",
          minzoom: 9,
          paint: {
            "circle-color": "#d99550",
            "circle-stroke-color": "#050912",
            "circle-stroke-width": 0.6,
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 2, 14, 5],
          },
        },
        {
          // Industrial parcels on the tax roll (New Jersey and Allegheny County): pale squares by size, once zoomed in.
          id: "parcels",
          type: "circle",
          source: "parcels",
          minzoom: 11,
          paint: {
            "circle-color": "#cfd8e3",
            "circle-opacity": 0.75,
            "circle-stroke-color": "#050912",
            "circle-stroke-width": 0.6,
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, ["interpolate", ["linear"], ["sqrt", ["get", "acres"]], 0, 1.5, 10, 5], 15, ["interpolate", ["linear"], ["sqrt", ["get", "acres"]], 0, 3, 10, 12]],
          },
        },
        {
          id: "substations",
          type: "circle",
          source: "substations",
          minzoom: 7,
          paint: {
            "circle-opacity": ["interpolate", ["linear"], ["zoom"], 8, ["case", [">=", ["get", "kv"], 115], 1, 0], 10, 1],
            "circle-stroke-opacity": ["interpolate", ["linear"], ["zoom"], 8, ["case", [">=", ["get", "kv"], 115], 1, 0], 10, 1],
            "circle-color": "#050912",
            "circle-stroke-color": kvColor,
            "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 7, 1, 12, 2],
            "circle-radius": ["interpolate", ["linear"], ["zoom"], 7, ["case", [">=", ["get", "kv"], 220], 2.5, 1.5], 12, ["case", [">=", ["get", "kv"], 220], 6, 4]],
          },
        },
        {
          id: "connectors",
          type: "line",
          source: "connectors",
          paint: { "line-color": "#e6fffb", "line-width": 1.6, "line-dasharray": [2, 2] },
        },
      ],
    };

    const map = new maplibregl.Map({
      container,
      style,
      bounds: [-123, 28, -72, 44],
      fitBoundsOptions: { padding: { top: 40, bottom: 40, left: 40 + insetRef.current.left, right: 40 + insetRef.current.right } },
      maxBounds: [US_BOUNDS[0] - 15, US_BOUNDS[1] - 10, US_BOUNDS[2] + 15, US_BOUNDS[3] + 8],
      attributionControl: false,
      dragRotate: false,
      pitchWithRotate: false,
    });
    mapRef.current = map;
    map.on("error", (e) => console.error("map error", e.error?.message ?? e));
    map.touchZoomRotate.disableRotation();
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "imperial" }), "bottom-right");
    map.addControl(
      new maplibregl.AttributionControl({
        compact: true,
        // The full list is under "Where the data comes from" in the side panel.
        customAttribution: "© OpenStreetMap contributors, HIFLD, EIA, Berkeley Lab, BTS, FHWA, FEMA, EPA, utility, county and city maps",
      }),
      "bottom-right",
    );

    const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10, maxWidth: "260px" });

    map.on("load", () => {
      readyRef.current = true;
      setLoaded((n) => n + 1);
      map.getCanvas().style.cursor = "crosshair";

      // City labels as HTML so the map needs no font server
      labelMarkers.current = data.places
        .filter((p) => p.kind === "city" && p.pop >= 60000)
        .map((p) => {
          const el = document.createElement("div");
          el.className = "pointer-events-none select-none whitespace-nowrap text-[11.5px] font-semibold tracking-[0.01em] text-[#a9bddb]";
          el.style.textShadow = "0 0 3px #050912, 0 0 6px #050912";
          el.textContent = p.name;
          el.dataset.pop = String(p.pop);
          return new maplibregl.Marker({ element: el, anchor: "center" }).setLngLat([p.lon, p.lat]).addTo(map);
        });
      const updateLabels = () => {
        const z = map.getZoom();
        const minPop = z < 5 ? 3_000_000 : z < 6.5 ? 900_000 : z < 8 ? 300_000 : z < 9.5 ? 120_000 : 0;
        for (const m of labelMarkers.current) {
          const el = m.getElement();
          el.style.display = Number(el.dataset.pop) >= minPop ? "" : "none";
        }
      };
      updateLabels();
      map.on("zoomend", updateLabels);
    });

    // The part of the map you can see between the floating panels
    const sendView = () => {
      const { left, right } = insetRef.current;
      const box = map.getContainer();
      const sw = map.unproject([left, box.clientHeight]);
      const ne = map.unproject([Math.max(left + 1, box.clientWidth - right), 0]);
      cb.current.onView?.([sw.lng, sw.lat, ne.lng, ne.lat]);
    };
    map.on("load", sendView);
    map.on("moveend", sendView);
    map.on("click", (e: MapMouseEvent) => cb.current.onPick(e.lngLat.lng, e.lngLat.lat));
    map.on("mousemove", (e: MapMouseEvent) => {
      cb.current.onCursor({ lon: e.lngLat.lng, lat: e.lngLat.lat, zoom: map.getZoom() });
      const hits = map.queryRenderedFeatures(e.point, {
        layers: ["plants", "substations", "terminals", "brownfields", "parcels", "lines-hit", "capacity", "rail", "gas", "highways", "zoning-fill", "flood-fill"].filter(
          (l) => map.getLayer(l) && map.getLayoutProperty(l, "visibility") !== "none",
        ),
      });
      if (!hits.length) {
        popup.remove();
        return;
      }
      const f = hits[0];
      const p = f.properties as Record<string, unknown>;
      let html = "";
      if (f.layer.id === "plants") {
        const size = `${fmtMw(Number(p.mw))}${p.mwh ? ` / ${Math.round(Number(p.mwh)).toLocaleString()} MWh` : ""}`;
        const when = p.plan
          ? `<div style="color:#a9bddb">${p.plan !== "null" ? `Due ${esc(monthName(String(p.plan)))} (${esc(p.stage)})` : `Date not reported (${esc(p.stage)})`}</div>`
          : "";
        html =
          `<div style="font-weight:600">${esc(p.name)}</div>` +
          `<div style="color:#a9bddb">${p.plan ? `Planned ${esc(String(p.fuel).toLowerCase())}` : `${esc(p.fuel)} plant`}, ${esc(size)}${!p.plan && p.year ? `, since ${esc(p.year)}` : ""}</div>` +
          when +
          (p.operator && p.operator !== "null" ? `<div style="color:#a9bddb">${esc(p.operator)}</div>` : "");
      } else if (f.layer.id === "substations") {
        const kv = `${esc(fmtKv(Number(p.kv)))}${Number(p.minKv) > 0 && p.minKv !== p.kv ? ` / ${esc(fmtKv(Number(p.minKv)))}` : ""}`;
        const named = p.name && p.name !== "null" ? String(p.name) : "";
        const op = p.op && p.op !== "null" ? String(p.op) : "";
        html = Number(p.est)
          ? `<div style="font-weight:600">Substation (estimated)</div><div style="color:#a9bddb">${kv}, placed where ${esc(p.n)} lines end</div>`
          : `<div style="font-weight:600">${esc(named || "Substation")}</div><div style="color:#a9bddb">${kv}${op ? `, ${esc(op)}` : ""}</div>`;
      } else if (f.layer.id === "capacity") {
        html = `<div style="font-weight:600">${esc(fmtCap(Number(p.mw)))} of spare load</div><div style="color:#a9bddb">${esc(p.utility)} line ${esc(p.circuit)}, ${esc(p.kv)} kV</div>`;
      } else if (f.layer.id === "zoning-fill") {
        html = `<div style="font-weight:600">Zoning ${esc(p.code)}</div><div style="color:#a9bddb">${esc(p.cls)} district</div>`;
      } else if (f.layer.id === "flood-fill") {
        html = `<div style="font-weight:600">FEMA flood zone ${esc(p.zone)}</div><div style="color:#a9bddb">${Number(p.fw) ? "Floodway, building is very restricted" : "100 year flood zone"}</div>`;
      } else if (f.layer.id === "rail") {
        html = `<div style="font-weight:600">Freight rail</div><div style="color:#a9bddb">${esc(p.owner)} ${esc(p.kind)}</div>`;
      } else if (f.layer.id === "terminals") {
        html = `<div style="font-weight:600">${esc(p.name)}</div><div style="color:#a9bddb">Rail to truck terminal, ${esc(p.city)} ${esc(p.state)}${p.railroad ? `, ${esc(p.railroad)}` : ""}</div>`;
      } else if (f.layer.id === "brownfields") {
        html = `<div style="font-weight:600">${esc(p.name)}</div><div style="color:#a9bddb">EPA brownfield, ${esc(p.city)} ${esc(p.state)}</div>`;
      } else if (f.layer.id === "parcels") {
        html = `<div style="font-weight:600">${esc(p.use)}, ${esc(fmtAcres(Number(p.acres)))}</div><div style="color:#a9bddb">${p.address ? `${esc(p.address)}, ` : ""}${esc(p.town)}</div>`;
      } else if (f.layer.id === "gas") {
        html = `<div style="font-weight:600">Natural gas pipeline</div><div style="color:#a9bddb">${esc(p.operator)}, ${esc(p.kind)}</div>`;
      } else if (f.layer.id === "highways") {
        html = `<div style="font-weight:600">${esc(p.name)}</div><div style="color:#a9bddb">${Number(p.ex) ? "Interstate" : "Freeway or expressway"}</div>`;
      } else {
        const st = { in: "In service", uc: "Under construction", off: "Inactive", na: "Status not reported" }[String(p.s)] ?? "";
        html = `<div style="font-weight:600">Transmission line, ${esc(fmtKv(Number(p.kv)))}</div><div style="color:#a9bddb">${esc(st)}</div>`;
      }
      popup.setLngLat(e.lngLat).setHTML(html).addTo(map);
    });
    map.on("mouseout", () => {
      popup.remove();
      cb.current.onCursor(null);
    });

    return map;
  }

  // Layer visibility and filters
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      const vis = (id: string, on: boolean) => map.getLayer(id) && map.setLayoutProperty(id, "visibility", on ? "visible" : "none");
      vis("hotspots", layers.hotspots);
      vis("lines", layers.lines);
      vis("lines-glow", layers.lines);
      vis("lines-hit", layers.lines);
      vis("substations", layers.substations);
      vis("plants", layers.plants);
      vis("highways", layers.highways);
      vis("urban", layers.urban);
      vis("counties", layers.counties);
      vis("capacity", layers.capacity);
      vis("utilities", layers.utilities);
      vis("zoning-fill", layers.zoning);
      vis("zoning-line", layers.zoning);
      vis("flood-fill", layers.flood);
      vis("flood-line", layers.flood);
      vis("rail", layers.rail);
      vis("terminals", layers.rail);
      vis("brownfields", layers.brownfields);
      vis("gas", layers.gas);
      vis("parcels", layers.parcels);
      const kvFilter: ExpressionSpecification = minKv < 0 ? ["literal", true] as unknown as ExpressionSpecification : [">=", ["get", "kv"], minKv];
      map.setFilter("lines", kvFilter);
      map.setFilter("lines-glow", [">=", ["get", "kv"], Math.max(minKv, 115)]);
      map.setFilter("lines-hit", kvFilter);
      map.setFilter("substations", kvFilter);
      map.setFilter("hotspots", [">=", ["get", "kv"], Math.max(hotspotKv, 1)]);
      map.setFilter("plants", ["all", ["in", ["get", "fuel"], ["literal", fuels]], [">=", ["get", "mw"], minMw]]);
    };
    if (readyRef.current) apply();
    else map.once("load", apply);
  }, [layers, minKv, fuels, minMw, hotspotKv, loaded]);

  // Zoning districts for the markets in view, loaded once you zoom in close enough to read them.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !layers.zoning) return;
    let shown = "";
    const load = async () => {
      if (map.getZoom() < ZONING_ZOOM - 0.5) return;
      const b = map.getBounds();
      const keys = (await zoningIndex())
        .filter((m) => m.bbox[0] < b.getEast() && m.bbox[2] > b.getWest() && m.bbox[1] < b.getNorth() && m.bbox[3] > b.getSouth())
        .map((m) => m.key);
      const key = keys.join(",");
      if (!keys.length || key === shown) return;
      shown = key;
      const sets = await Promise.all(keys.map(zoningGeojson));
      if (shown !== key) return;
      (map.getSource("zoning") as GeoJSONSource | undefined)?.setData({ type: "FeatureCollection", features: sets.flatMap((s) => s?.features ?? []) });
    };
    if (!readyRef.current) return;
    load();
    map.on("moveend", load);
    return () => {
      map.off("moveend", load);
    };
  }, [layers.zoning, loaded]);

  // Flood zones for the markets in view, loaded once you zoom in.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !layers.flood) return;
    let shown = "";
    const load = async () => {
      if (map.getZoom() < FLOOD_ZOOM - 0.5) return;
      const b = map.getBounds();
      const view = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()];
      const keys = (await floodIndex()).filter((m) => boxesMeet(m.bbox, view)).map((m) => m.key);
      const key = keys.join(",");
      if (!keys.length || key === shown) return;
      shown = key;
      const sets = await Promise.all(keys.map(floodGeojson));
      if (shown !== key) return;
      (map.getSource("flood") as GeoJSONSource | undefined)?.setData({ type: "FeatureCollection", features: sets.flatMap((s) => s?.features ?? []) });
    };
    if (!readyRef.current) return;
    load();
    map.on("moveend", load);
    return () => {
      map.off("moveend", load);
    };
  }, [layers.flood, loaded]);

  // Selected site: pin, radius ring and connector lines
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      siteMarker.current?.remove();
      document.querySelectorAll("[data-connector-label]").forEach((n) => n.remove());
      const radius = map.getSource("radius") as GeoJSONSource | undefined;
      const conn = map.getSource("connectors") as GeoJSONSource | undefined;
      if (!report) {
        radius?.setData(empty);
        conn?.setData(empty);
        return;
      }
      const el = document.createElement("div");
      el.innerHTML = `<div style="position:relative;width:22px;height:22px"><span style="position:absolute;inset:0;border-radius:999px;background:#4b9cd3;opacity:.4;animation:pin-pulse 1.8s ease-out infinite"></span><span style="position:absolute;inset:5px;border-radius:999px;background:#4b9cd3;border:2px solid #050912;box-shadow:0 0 0 1.5px #4b9cd3"></span></div>`;
      siteMarker.current = new maplibregl.Marker({ element: el }).setLngLat([report.lon, report.lat]).addTo(map);
      radius?.setData({ type: "FeatureCollection", features: [circlePolygon(report.lon, report.lat, report.radiusMi)] });
      const targets: { lon: number; lat: number; label: string }[] = [];
      if (report.nearestSub) targets.push({ lon: report.nearestSub.lon, lat: report.nearestSub.lat, label: `Substation ${fmtMi(report.nearestSub.mi)}` });
      if (report.nearestHv) targets.push({ lon: report.nearestHv.lon, lat: report.nearestHv.lat, label: `${fmtKv(report.nearestHv.kv)} line ${fmtMi(report.nearestHv.mi)}` });
      conn?.setData({
        type: "FeatureCollection",
        features: targets.map((t) => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[report.lon, report.lat], [t.lon, t.lat]] } })),
      });
      for (const t of targets) {
        const lab = document.createElement("div");
        lab.dataset.connectorLabel = "1";
        lab.className = "num pointer-events-none whitespace-nowrap rounded border border-[#2a4272] bg-[#050912]/90 px-1.5 pt-[3px] pb-[1px] text-[10.5px] text-[#e6fffb]";
        lab.textContent = t.label;
        new maplibregl.Marker({ element: lab, anchor: "bottom", offset: [0, -6] }).setLngLat([t.lon, t.lat]).addTo(map);
      }
    };
    if (readyRef.current) apply();
    else map.once("load", apply);
  }, [report]);

  // Small numbered markers for the best spots, or for your own ranked sites
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      spotMarkers.current.forEach((m) => m.remove());
      spotMarkers.current = (spots ?? []).map((sp) => {
        const el = document.createElement("button");
        el.type = "button";
        el.title = sp.name;
        // A small rounded tag with the spot's number from the side panel list
        el.className = "num grid h-5 min-w-[26px] cursor-pointer place-items-center rounded-md border-[1.5px] bg-[#060b16]/90 px-1 text-[10.5px] font-semibold text-[#f1f6fc] shadow-[0_4px_12px_rgb(0_0_0/0.5)]";
        el.style.borderColor = sp.level === "good" ? "#4b9cd3" : sp.level === "maybe" ? "#ffbb33" : "#5a6f96";
        el.textContent = String(sp.n).padStart(2, "0");
        for (const ev of ["mousedown", "mouseup", "click", "dblclick"]) el.addEventListener(ev, (e) => e.stopPropagation());
        el.addEventListener("click", () => cb.current.onPick(sp.lon, sp.lat));
        return new maplibregl.Marker({ element: el }).setLngLat([sp.lon, sp.lat]).addTo(map);
      });
    };
    if (readyRef.current) apply();
    else map.once("load", apply);
  }, [spots]);

  // Camera moves requested by the app (regions, search)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !flyTo) return;
    const { left, right } = insetRef.current;
    if (flyTo.bounds) map.fitBounds(flyTo.bounds, { padding: { top: 60, bottom: 60, left: 60 + left, right: 60 + right }, duration: 1400 });
    // Center the spot in the part of the map the panels leave open
    else if (flyTo.center) map.flyTo({ center: flyTo.center, zoom: flyTo.zoom ?? 10, offset: [(left - right) / 2, 0], duration: 1400 });
  }, [flyTo]);

  return (
    <div className="absolute inset-0">
      <div ref={containerRef} className="h-full w-full" style={{ position: "absolute", inset: 0 }} />
    </div>
  );
}
