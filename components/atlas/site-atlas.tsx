"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { Button } from "@/components/ui/button";
import { TooltipProvider } from "@/components/ui/tooltip";
import { loadAtlas, type AtlasData } from "@/lib/data";
import { analyzeSite, placeLabel } from "@/lib/score";
import { modelFor, runModel, siteFeatures } from "@/lib/model";
import { zoningAt, type SiteZoning } from "@/lib/zoning";
import { floodAt, type SiteFlood } from "@/lib/flood";
import { waterAt, type SiteWater } from "@/lib/water";
import { FUELS, type Region } from "@/lib/constants";
import { ASSETS, assetFits, bestFit, type AssetId } from "@/lib/fit";
import { findBestSpots, viewTooWide, type Bounds, type Spot } from "@/lib/spots";
import { nearbyContext } from "@/lib/nearby";
import { MapKey } from "./map-key";
import { Sidebar } from "./sidebar";
import { SitePanel } from "./site-panel";
import { SearchBox } from "./search-box";
import { Shortlist, type SavedSite } from "./shortlist";
import { Setup, SETUP_KEY } from "./setup";
import { getAI } from "./site-intel";
import type { LayerState, MapViewProps } from "./map-view";

const MapView = dynamic(() => import("./map-view").then((m) => m.MapView), { ssr: false });

const STORE_KEY = "poprocks.shortlist.v1";

export function SiteAtlas() {
  const [data, setData] = useState<AtlasData | null>(null);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [layers, setLayers] = useState<LayerState>({ hotspots: true, lines: true, substations: true, plants: true, highways: false, urban: true, counties: false, capacity: true, utilities: false, zoning: true, rail: true, brownfields: false, flood: true, gas: false, parcels: true });
  const [focus, setFocus] = useState<AssetId>("factory");
  const [sideOpen, setSideOpen] = useState(true);
  const [minKv, setMinKv] = useState(-1);
  const [fuels, setFuels] = useState<string[]>(FUELS.map((f) => f.id));
  const [minMw, setMinMw] = useState(0);
  const [radius, setRadius] = useState(25);
  const [site, setSite] = useState<{ lon: number; lat: number } | null>(null);
  const [flyTo, setFlyTo] = useState<MapViewProps["flyTo"]>(null);
  const [activeRegion, setActiveRegion] = useState<string | null>(null);
  const [cursor, setCursor] = useState<{ lon: number; lat: number; zoom: number } | null>(null);
  const [shortlist, setShortlist] = useState<SavedSite[]>([]);
  const [showList, setShowList] = useState(false);
  const [spots, setSpots] = useState<Spot[] | null>(null);
  const [spotProgress, setSpotProgress] = useState<number | null>(null);
  const [spotNote, setSpotNote] = useState<string | null>(null);
  const view = useRef<Bounds | null>(null);
  const pendingSpots = useRef(false);
  const [setupStep, setSetupStep] = useState<number | null>(null);
  const [aiName, setAiName] = useState<string | null | undefined>(undefined);

  // First run shows the setup; the bottom bar can reopen its AI step later.
  useEffect(() => {
    try {
      if (!localStorage.getItem(SETUP_KEY)) setSetupStep(0);
    } catch {
      /* storage not available */
    }
    const refresh = () => getAI().then((a) => setAiName(a?.model ?? null));
    refresh();
    window.addEventListener("poprocks-ai", refresh);
    return () => window.removeEventListener("poprocks-ai", refresh);
  }, []);
  const finishSetup = () => {
    setSetupStep(null);
    try {
      localStorage.setItem(SETUP_KEY, "done");
    } catch {
      /* storage not available */
    }
    getAI(true).then((a) => setAiName(a?.model ?? null));
  };
  const spotRun = useRef(0);

  // Best spots belong to one building type, so a new pick clears them.
  useEffect(() => {
    spotRun.current++;
    setSpots(null);
    setSpotNote(null);
    setSpotProgress(null);
  }, [focus]);

  const findSpots = useCallback(async () => {
    if (!data || !view.current) return;
    if (viewTooWide(view.current)) {
      setSpots(null);
      setSpotNote("Zoom in to a metro area first, or pick a market above.");
      return;
    }
    const run = ++spotRun.current;
    setSpotNote(null);
    setSpots(null);
    setSpotProgress(0);
    const found = await findBestSpots(data, view.current, focus, (share) => run === spotRun.current && setSpotProgress(share));
    if (run !== spotRun.current) return;
    setSpotProgress(null);
    setSpots(found);
    if (!found.length) setSpotNote(`Nothing here clears the bar for a ${ASSETS.find((a) => a.id === focus)!.name.toLowerCase()}. Try another market or a smaller building.`);
  }, [data, focus]);

  useEffect(() => {
    loadAtlas((d, t) => setProgress(d / t))
      .then(setData)
      .catch((e) => setError(String(e?.message ?? e)));
    try {
      const raw = localStorage.getItem(STORE_KEY);
      if (raw) setShortlist(JSON.parse(raw));
    } catch {
      /* storage not available */
    }
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify(shortlist));
    } catch {
      /* storage not available */
    }
  }, [shortlist]);

  // The Mac desktop app opens with ?mac=1: leave room for the window buttons.
  useEffect(() => {
    if (new URLSearchParams(location.search).has("mac")) document.documentElement.dataset.desktop = "mac";
  }, []);

  // Zoning, flood zone and water files load on demand, so those facts arrive a moment after the
  // rest of the report.
  type Extras = { id: string; zoning?: SiteZoning; flood?: SiteFlood; water?: SiteWater };
  const [extras, setExtras] = useState<Extras | null>(null);
  const siteId = site ? `${site.lat.toFixed(4)},${site.lon.toFixed(4)}` : "";

  const baseReport = useMemo(() => (data && site ? analyzeSite(data, site.lon, site.lat, radius) : null), [data, site, radius]);
  const report = useMemo(() => {
    if (!baseReport) return null;
    const x = extras?.id === siteId ? extras : null;
    return { ...baseReport, zoning: x?.zoning, flood: x?.flood, water: x?.water };
  }, [baseReport, extras, siteId]);

  useEffect(() => {
    if (!baseReport) return;
    const id = siteId;
    const { lon, lat } = baseReport;
    const state = baseReport.county?.slice(-2) ?? null;
    let live = true;
    const add = (part: Omit<Extras, "id">) => live && setExtras((e) => ({ ...(e?.id === id ? e : {}), ...part, id }));
    zoningAt(lon, lat, state).then((zoning) => add({ zoning }));
    floodAt(lon, lat).then((flood) => add({ flood }));
    waterAt(lon, lat, state).then((water) => add({ water }));
    return () => {
      live = false;
    };
    // These do not depend on the generation radius.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [siteId, data]);

  // Each building type has its own model: warehouses and depots, factories, and heavy plants
  // (judged against data centers, the closest public stand-in for very big power users).
  const activeModel = data ? modelFor(data, focus) : null;
  const features = useMemo(
    () => (data && baseReport ? siteFeatures(data, baseReport) : null),
    // The model's inputs do not depend on the generation radius.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [data, site],
  );
  const modelResult = useMemo(() => (activeModel && features ? runModel(activeModel, features) : null), [activeModel, features]);

  const chatContext = useMemo(() => (data && report ? nearbyContext(data, report, modelResult) : ""), [data, report, modelResult]);

  const isSaved = shortlist.some((s) => s.id === siteId);

  const toggleSave = useCallback(() => {
    if (!report) return;
    if (shortlist.some((s) => s.id === siteId)) {
      setShortlist((l) => l.filter((s) => s.id !== siteId));
      return;
    }
    const name = placeLabel(report);
    setShortlist((l) => [
      ...l,
      {
        id: siteId,
        name,
        county: report.county,
        lon: report.lon,
        lat: report.lat,
        score: report.score,
        grade: report.grade,
        match: data?.model && features ? runModel(data.model, features).percentile : null,
        whMatch: data?.warehouseModel && features ? runModel(data.warehouseModel, features).percentile : null,
        facMatch: data?.factoryModel && features ? runModel(data.factoryModel, features).percentile : null,
        zoning: report.zoning?.status === "district" ? `${report.zoning.code}, ${report.zoning.cls}` : null,
        flood: report.flood?.status === "in" ? `Zone ${report.flood.zone}${report.flood.floodway ? " floodway" : ""}` : report.flood?.status === "out" ? "No" : null,
        railMi: report.rail?.line?.mi ?? null,
        water: report.water?.status === "system" ? report.water.name : null,
        utility: report.utility?.name ?? null,
        cents: report.utility?.cents ?? null,
        queueMw: report.queue?.mw ?? null,
        fit: (() => {
          const b = bestFit(assetFits(report));
          return b ? `${b.level === "good" ? "" : "Maybe "}${b.asset.name}` : "Light use only";
        })(),
        subMi: report.nearestSub?.mi ?? null,
        subKv: report.nearestSub?.props.kv ?? null,
        hvMi: report.nearestHv?.mi ?? null,
        hvKv: report.nearestHv?.kv ?? null,
        genMw: report.gen.totalMw,
        radiusMi: report.radiusMi,
        hwyMi: report.highway?.mi ?? null,
      },
    ]);
    setShowList(true);
  }, [report, data, features, shortlist, siteId]);

  const onRegion = (r: Region) => {
    setActiveRegion(r.id);
    setFlyTo({ bounds: r.bounds, key: Date.now() });
  };

  if (error)
    return (
      <div className="grid h-full place-items-center p-8 text-center">
        <div>
          <p className="font-medium">The map data did not load.</p>
          <p className="mt-1 text-sm text-muted-foreground">{error}</p>
        </div>
      </div>
    );

  return (
    <TooltipProvider>
      <div className="flex h-full flex-col">
        {/* Toolbar */}
        <header className="app-toolbar relative z-30 flex h-12 shrink-0 items-center gap-4 border-b bg-card px-3">
          <Button size="sm" variant="ghost" className="w-[86px] text-muted-foreground" onClick={() => setSideOpen((v) => !v)}>
            {sideOpen ? "Hide panel" : "Show panel"}
          </Button>
          <div className="flex w-[236px] items-center gap-2.5">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="logo.png" alt="" className="size-8 -my-1 rounded-[5px]" />
            <div className="leading-none">
              <div className="text-[16px] font-extrabold tracking-[-0.02em]">Pop Rocks</div>
              <div className="mt-[3px] text-[10.5px] text-muted-foreground">Industrial site and power atlas</div>
            </div>
          </div>
          {data && (
            <SearchBox
              places={data.places}
              onSelect={(r) => {
                setActiveRegion(null);
                setSite({ lon: r.lon, lat: r.lat });
                setFlyTo({ center: [r.lon, r.lat], zoom: r.kind === "county" ? 9 : r.kind === "address" ? 13 : 10.5, key: Date.now() });
              }}
            />
          )}
          <div className="ml-auto flex items-center gap-2">
            <Button size="sm" variant={showList ? "secondary" : "outline"} onClick={() => setShowList((v) => !v)} aria-pressed={showList}>
              Shortlist
              <span className={`num text-[11.5px] font-normal ${shortlist.length ? "" : "opacity-50"}`}>{shortlist.length}</span>
            </Button>
          </div>
        </header>

        <div className="flex min-h-0 flex-1">
          {sideOpen && (
          <Sidebar
            focus={focus}
            setFocus={setFocus}
            layers={layers}
            setLayers={setLayers}
            minKv={minKv}
            setMinKv={setMinKv}
            fuels={fuels}
            setFuels={setFuels}
            minMw={minMw}
            setMinMw={setMinMw}
            activeRegion={activeRegion}
            onRegion={onRegion}
            built={data?.meta.built ?? ""}
            spots={spots}
            spotProgress={spotProgress}
            spotNote={spotNote}
            onFindSpots={findSpots}
            onOpenSpot={(sp) => {
              setSite({ lon: sp.lon, lat: sp.lat });
              setFlyTo({ center: [sp.lon, sp.lat], zoom: 11.5, key: Date.now() });
            }}
          />
          )}

          <main className="relative min-w-0 flex-1 overflow-hidden bg-[#0b0e14]" data-panel={report ? "open" : "closed"}>
            {data ? (
              <MapView
                data={data}
                layers={layers}
                minKv={minKv}
                fuels={fuels}
                minMw={minMw}
                hotspotKv={ASSETS.find((a) => a.id === focus)!.hotspotKv}
                report={report}
                flyTo={flyTo}
                onPick={(lon, lat) => setSite({ lon, lat })}
                onCursor={setCursor}
                onView={(b) => {
                  view.current = b;
                  if (pendingSpots.current) {
                    pendingSpots.current = false;
                    findSpots();
                  }
                }}
                spots={spots ?? undefined}
              />
            ) : (
              <div className="absolute inset-0 grid place-items-center">
                <div className="w-72 text-center">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src="mascot.jpg" alt="" className="mx-auto size-28 mix-blend-lighten" />
                  <p className="mt-2 text-[14px] font-bold">Loading grid data</p>
                  <div className="mt-3 h-[3px] bg-muted">
                    <div className="h-full bg-primary transition-[width]" style={{ width: `${Math.max(6, progress * 100)}%` }} />
                  </div>
                  <p className="mt-2 text-[11.5px] leading-snug text-muted-foreground">Transmission lines, substations and plants for the lower 48 states</p>
                </div>
              </div>
            )}

            {data && (
              <div className="pointer-events-none absolute bottom-10 left-3 z-10">
                <MapKey collapse={!!report || !!spots?.length} />
              </div>
            )}

            {showList && (
              <Shortlist
                sites={shortlist}
                onOpen={(s) => {
                  setSite({ lon: s.lon, lat: s.lat });
                  setFlyTo({ center: [s.lon, s.lat], zoom: 11, key: Date.now() });
                }}
                onRemove={(id) => setShortlist((l) => l.filter((s) => s.id !== id))}
                onClose={() => setShowList(false)}
                panelOpen={!!report}
              />
            )}
            {report && (
              <SitePanel report={report} model={activeModel!} result={modelResult} focus={focus} saved={isSaved} onSave={toggleSave} onClose={() => setSite(null)} radius={radius} setRadius={setRadius} chatContext={chatContext} />
            )}
          </main>
        </div>

        {/* Status bar */}
        <footer className="flex h-6 shrink-0 items-center gap-5 border-t bg-card px-3 text-[10.5px] text-faint">
          <span>{data ? "Runs offline" : "Loading"}</span>
          {data && (
            <span>
              <span className="num">{data.meta.counts.lines.toLocaleString()}</span> lines, <span className="num">{data.meta.counts.substations.toLocaleString()}</span>{" "}
              substations, <span className="num">{data.meta.counts.plants.toLocaleString()}</span> plants
            </span>
          )}
          <button onClick={() => setSetupStep(1)} className="hover:text-foreground" title="Set up the local AI">
            {aiName === undefined ? (
              "Local AI"
            ) : aiName ? (
              <>
                Local AI <span className="num text-muted-foreground">{aiName.replace(/^hf\.co\/[^/]+\//, "")}</span>
              </>
            ) : (
              <span className="text-amber">Local AI not set up</span>
            )}
          </button>
          <span className="ml-auto font-mono tracking-[-0.02em]">{cursor ? `${cursor.lat.toFixed(4)}, ${cursor.lon.toFixed(4)}  z${cursor.zoom.toFixed(1)}` : ""}</span>
        </footer>
      </div>
      {setupStep !== null && data && (
        <Setup
          startStep={setupStep}
          counts={data.meta.counts}
          onClose={finishSetup}
          onDone={(pick) => {
            finishSetup();
            if (!pick) return;
            setFocus(pick.focus);
            if (pick.region) {
              pendingSpots.current = true;
              onRegion(pick.region);
            }
          }}
        />
      )}
    </TooltipProvider>
  );
}
