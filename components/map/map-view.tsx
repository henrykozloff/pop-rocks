"use client";

import { useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import type { GeoJSONSource, Map as MLMap } from "maplibre-gl";
import type { AtlasData } from "@/lib/data";
import { supplySub, type Level } from "@/lib/answer";
import { LEVEL_COLOR, US_BOUNDS } from "@/lib/constants";
import { floodGeojson, floodIndex } from "@/lib/flood";
import { boxesMeet } from "@/lib/polygons";
import { fmtKv, fmtMi, type SiteReport } from "@/lib/score";
import type { Bounds } from "@/lib/spots";
import { zoningGeojson, zoningIndex } from "@/lib/zoning";
import { LAYERS, SOURCES, type LayerId, type LayerSwitches } from "./layers";
import { HOVER, popupHtml } from "./popup";
import { EMPTY, FLOOD_ZOOM, mapStyle, ZONING_ZOOM } from "./style";

export type Camera = { bounds?: Bounds; center?: [number, number]; zoom?: number; key: number };
// A numbered tag on the map: a best spot, or one of your own sites
export type Pin = { n: number; lon: number; lat: number; name: string; level: Level; mine?: boolean };

export type MapViewProps = {
  data: AtlasData;
  layers: LayerSwitches;
  report: SiteReport | null;
  mw: number;
  level: Level | null; // the answer for the picked site, which colors its pin
  pins: Pin[];
  camera: Camera | null;
  inset: { left: number; bottom: number }; // pixels the panel covers
  onPick: (lon: number, lat: number, name?: string) => void;
  view: React.RefObject<(() => Bounds) | null>; // set to a function that says what part of the map is in view
};

// Start MapLibre's worker from a blob URL. The "#.cjs" suffix tells MapLibre to run it as a classic
// worker, which works on any host, including sandboxed previews.
let worker: Promise<void> | null = null;
function prepare() {
  worker ??= Promise.all([
    fetch("vendor/maplibre-worker.js").then((r) => r.text()),
    document.fonts.load("500 24px 'Inter Variable'").catch(() => []), // the map draws its labels with it
  ]).then(([code]) => maplibregl.setWorkerUrl(`${URL.createObjectURL(new Blob([code], { type: "text/javascript" }))}#worker.cjs`));
  return worker;
}

const source = (map: MLMap, id: string) => map.getSource(id) as GeoJSONSource | undefined;

export function MapView({ data, layers, report, mw, level, pins, camera, inset, onPick, view }: MapViewProps) {
  const box = useRef<HTMLDivElement>(null);
  // Set once the map has loaded, so everything below can count on it being ready
  const [map, setMap] = useState<MLMap | null>(null);
  const filled = useRef(new Set<string>());
  const latest = useRef({ onPick, inset });
  latest.current = { onPick, inset };

  // Make the map once. Layers fill in later, as their data arrives.
  useEffect(() => {
    let gone = false;
    let made: MLMap | null = null;
    prepare().then(() => {
      if (gone || !box.current) return;
      made = makeMap(box.current, data, latest.current.inset);
      made.on("load", () => !gone && setMap(made));
      made.on("click", (e) => latest.current.onPick(e.lngLat.lng, e.lngLat.lat));
      const m = made;
      view.current = () => {
        const { left, bottom } = latest.current.inset;
        const sw = m.unproject([left, m.getContainer().clientHeight - bottom]);
        const ne = m.unproject([m.getContainer().clientWidth, 0]);
        return [sw.lng, sw.lat, ne.lng, ne.lat];
      };
    });
    const done = filled.current;
    return () => {
      gone = true;
      done.clear();
      setMap(null);
      made?.remove();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Show the layers that are on, and fill each one the first time it's needed
  useEffect(() => {
    if (!map) return;
    for (const [id, s] of Object.entries(SOURCES)) {
      if (!layers[s.layer] || filled.current.has(id)) continue;
      const features = s.build(data);
      if (!features) continue;
      source(map, id)?.setData(features);
      filled.current.add(id);
    }
    for (const l of LAYERS) for (const id of l.map) map.setLayoutProperty(id, "visibility", layers[l.id] ? "visible" : "none");
  }, [map, data, layers]);

  useMarketLayer(map, layers, "zoning", ZONING_ZOOM, zoningIndex, zoningGeojson);
  useMarketLayer(map, layers, "flood", FLOOD_ZOOM, floodIndex, floodGeojson);

  // The picked site: a pin in the color of its answer, with dotted lines to the grid around it
  useEffect(() => {
    if (!map || !report) return;
    const el = document.createElement("div");
    el.className = "site-pin";
    el.style.setProperty("--pin", level ? LEVEL_COLOR[level] : "#f1f6fc");
    el.append(document.createElement("i"), document.createElement("b"));
    const pin = new maplibregl.Marker({ element: el }).setLngLat([report.lon, report.lat]).addTo(map);
    source(map, "links")?.setData({ type: "FeatureCollection", features: linksFrom(report, mw) });
    return () => {
      pin.remove();
      source(map, "links")?.setData(EMPTY);
    };
  }, [map, report, mw, level]);

  // Numbered tags that match the lists in the panel
  useEffect(() => {
    if (!map) return;
    const markers = pins.map((p) => {
      const el = document.createElement("button");
      el.type = "button";
      el.title = p.name;
      el.className = p.mine ? "map-tag map-tag-mine" : "map-tag";
      el.style.setProperty("--pin", LEVEL_COLOR[p.level]);
      el.textContent = String(p.n);
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        latest.current.onPick(p.lon, p.lat, p.mine ? p.name : undefined);
      });
      return new maplibregl.Marker({ element: el }).setLngLat([p.lon, p.lat]).addTo(map);
    });
    return () => markers.forEach((m) => m.remove());
  }, [map, pins]);

  // Move the camera when the app asks, keeping the spot clear of the panel
  useEffect(() => {
    if (!map || !camera) return;
    const { left, bottom } = latest.current.inset;
    if (camera.bounds) map.fitBounds(camera.bounds, { padding: { top: 60, bottom: 60 + bottom, left: 60 + left, right: 60 }, maxZoom: 12, duration: 1200 });
    else if (camera.center) map.flyTo({ center: camera.center, zoom: camera.zoom ?? 11, offset: [left / 2, -bottom / 2], duration: 1200 });
  }, [map, camera]);

  return <div ref={box} className="h-full w-full" />;
}

function makeMap(container: HTMLDivElement, data: AtlasData, inset: MapViewProps["inset"]) {
  const map = new maplibregl.Map({
    container,
    style: mapStyle(data),
    bounds: [-124.5, 25, -67, 49],
    fitBoundsOptions: { padding: { top: 24, bottom: 24 + inset.bottom, left: 24 + inset.left, right: 24 } },
    maxBounds: [US_BOUNDS[0] - 40, US_BOUNDS[1] - 14, US_BOUNDS[2] + 15, US_BOUNDS[3] + 10],
    attributionControl: false,
    dragRotate: false,
    pitchWithRotate: false,
  });
  map.touchZoomRotate.disableRotation();
  map.on("error", (e) => console.error("map error", e.error?.message ?? e));
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
  map.addControl(new maplibregl.ScaleControl({ unit: "imperial" }), "bottom-right");
  // The full list is under "Where the data comes from" in the panel
  map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: "© OpenStreetMap contributors, GeoNames, HIFLD, EIA, FHWA and utility maps" }), "bottom-right");

  const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10, maxWidth: "260px" });
  map.on("load", () => {
    map.getCanvas().style.cursor = "crosshair";
  });
  map.on("mousemove", (e) => {
    const on = HOVER.filter((l) => map.getLayer(l) && map.getLayoutProperty(l, "visibility") !== "none");
    const hit = map.queryRenderedFeatures(e.point, { layers: on })[0];
    if (hit) popup.setLngLat(e.lngLat).setHTML(popupHtml(hit.layer.id, hit.properties)).addTo(map);
    else popup.remove();
  });
  map.on("mouseout", () => popup.remove());
  return map;
}

// Dotted lines from the site to the substation it would likely use and the nearest big line
function linksFrom(r: SiteReport, mw: number): GeoJSON.Feature[] {
  const sub = supplySub(r, mw) ?? r.nearestSub;
  const line = r.nearestHv;
  const ends = [
    sub && sub.mi <= 40 ? { ...sub, label: `${sub.props.kv > 0 ? `${fmtKv(sub.props.kv)} substation` : "Substation"}\n${fmtMi(sub.mi)}` } : null,
    line && line.mi <= 40 ? { ...line, label: `${fmtKv(line.kv)} line\n${fmtMi(line.mi)}` } : null,
  ];
  return ends.flatMap((e) =>
    e
      ? [
          { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[r.lon, r.lat], [e.lon, e.lat]] } },
          { type: "Feature", properties: { label: e.label }, geometry: { type: "Point", coordinates: [e.lon, e.lat] } },
        ]
      : [],
  );
}

// Zoning and flood maps come one metro at a time, loaded for the ones in view once you zoom in
function useMarketLayer(
  map: MLMap | null,
  layers: LayerSwitches,
  id: LayerId & ("zoning" | "flood"),
  zoom: number,
  index: () => Promise<{ key: string; bbox: Bounds }[]>,
  geojson: (key: string) => Promise<GeoJSON.FeatureCollection | null>,
) {
  const on = layers[id];
  useEffect(() => {
    if (!map || !on) return;
    let shown = "";
    const load = async () => {
      if (map.getZoom() < zoom - 0.5) return;
      const b = map.getBounds();
      const inView = (await index()).filter((m) => boxesMeet(m.bbox, [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()])).map((m) => m.key);
      const key = inView.join();
      if (!key || key === shown) return;
      shown = key;
      const sets = await Promise.all(inView.map(geojson));
      if (shown === key) source(map, id)?.setData({ type: "FeatureCollection", features: sets.flatMap((s) => s?.features ?? []) });
    };
    load();
    map.on("moveend", load);
    return () => {
      map.off("moveend", load);
    };
  }, [map, on, id, zoom, index, geojson]);
}
