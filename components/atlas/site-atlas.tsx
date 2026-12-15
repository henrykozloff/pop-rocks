"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { Button } from "@/components/ui/button";
import { TooltipProvider } from "@/components/ui/tooltip";
import { loadAtlas, type AtlasData } from "@/lib/data";
import { analyzeSite, placeLabel } from "@/lib/score";
import { blindTestFor, modelFor, runModel, siteFeatures } from "@/lib/model";
import { coords, parseSiteList, rankSites, rankedCsv, type InputSite, type RankedSite, type Unplaced } from "@/lib/sitelist";
import { geocode } from "@/lib/geocode";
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

type Placed = InputSite & { lon: number; lat: number };
export type SiteList = { file: string; placed: Placed[]; unplaced: Unplaced[]; note: string | null };

function saveFile(name: string, text: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  a.download = name;
  a.click();
}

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
  // name is set when the site came from your own list
  const [site, setSite] = useState<{ lon: number; lat: number; name?: string } | null>(null);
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
  // Your own sites, from a CSV. One ranked list is on the map at a time: yours or the best spots.
  const [siteList, setSiteList] = useState<SiteList | null>(null);
  const [ranked, setRanked] = useState<RankedSite[] | null>(null);
  const [listBusy, setListBusy] = useState<string | null>(null);
  const [listNote, setListNote] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const listRun = useRef(0);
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
    listRun.current++;
    setSiteList(null);
    setRanked(null);
    setListBusy(null);
    setListNote(null);
    setSpotNote(null);
    setSpots(null);
    setSpotProgress(0);
    const found = await findBestSpots(data, view.current, focus, (share) => run === spotRun.current && setSpotProgress(share));
    if (run !== spotRun.current) return;
    setSpotProgress(null);
    setSpots(found);
    if (!found.length) setSpotNote(`Nothing here clears the bar for a ${ASSETS.find((a) => a.id === focus)!.name.toLowerCase()}. Try another market or a smaller building.`);
  }, [data, focus]);

  // Read a CSV of sites, look up any addresses (three at a time), then rank them below.
  const loadList = useCallback(
    async (file: string, text: string) => {
      if (!data) return;
      const parsed = parseSiteList(text);
      const run = ++listRun.current;
      spotRun.current++;
      setSpots(null);
      setSpotNote(null);
      setSpotProgress(null);
      setRanked(null);
      setSiteList(null);
      setListNote(parsed.note);
      if (!parsed.sites.length) return;
      const lookups = parsed.sites.filter((s) => s.lat == null).length;
      let looked = 0;
      setListBusy(lookups ? `Finding addresses 0 of ${lookups}` : "Scoring");
      const placed: Placed[] = [];
      const unplaced: Unplaced[] = [];
      const queue = [...parsed.sites];
      const worker = async () => {
        for (let s = queue.shift(); s; s = queue.shift()) {
          if (s.lat != null && s.lon != null) {
            placed.push({ ...s, lon: s.lon, lat: s.lat });
            continue;
          }
          try {
            const hit = (await geocode(s.address ?? ""))[0];
            const c = hit ? coords(hit.lat, hit.lon) : null;
            if (hit && c) placed.push({ ...s, lon: hit.lon, lat: hit.lat });
            else unplaced.push({ input: s, why: hit ? "Outside the lower 48" : "Address not found" });
          } catch {
            unplaced.push({ input: s, why: "Address lookup did not respond" });
          }
          looked++;
          if (run === listRun.current) setListBusy(`Finding addresses ${looked} of ${lookups}`);
        }
      };
      await Promise.all([worker(), worker(), worker()]);
      if (run !== listRun.current) return;
      placed.sort((a, b) => a.row - b.row);
      unplaced.sort((a, b) => a.input.row - b.input.row);
      setSiteList({ file, placed, unplaced, note: parsed.note });
      if (!placed.length) {
        setListBusy(null);
        return;
      }
      const xs = placed.map((p) => p.lon), ys = placed.map((p) => p.lat);
      const [w, s, e, n] = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
      setActiveRegion(null);
      setFlyTo(placed.length === 1 || (e - w < 0.02 && n - s < 0.02) ? { center: [placed[0].lon, placed[0].lat], zoom: 11, key: Date.now() } : { bounds: [w, s, e, n], key: Date.now() });
    },
    [data],
  );

  // Rank the list for the building picked, again whenever the pick changes.
  useEffect(() => {
    if (!data || !siteList?.placed.length) return;
    const run = ++listRun.current;
    setListBusy("Scoring 0%");
    rankSites(data, siteList.placed, focus, (share) => run === listRun.current && setListBusy(`Scoring ${Math.round(share * 100)}%`)).then((r) => {
      if (run !== listRun.current) return;
      setRanked(r);
      setListBusy(null);
    });
  }, [data, siteList, focus]);

  const clearList = () => {
    listRun.current++;
    setSiteList(null);
    setRanked(null);
    setListBusy(null);
    setListNote(null);
  };

  const exportList = () => {
    if (!data || !ranked || !siteList) return;
    saveFile(`pop-rocks-ranked-${focus}.csv`, rankedCsv(data, ranked, siteList.unplaced, focus));
  };

  // The best spots in view, as the same ranked CSV as your own list
  const exportSpots = async () => {
    if (!data || !spots?.length) return;
    const asList = spots.map((s) => ({ row: s.n, name: s.name, address: null, lon: s.lon, lat: s.lat }));
    saveFile(`pop-rocks-best-${focus}-spots.csv`, rankedCsv(data, await rankSites(data, asList, focus), [], focus));
  };

  const loadSample = () =>
    fetch("sample-sites.csv")
      .then((r) => r.text())
      .then((t) => loadList("sample-sites.csv", t))
      .catch(() => setListNote("The sample list did not load."));

  // Dropping a file anywhere on the window ranks it. Stop the desktop app from opening the file instead.
  useEffect(() => {
    const stop = (e: DragEvent) => e.preventDefault();
    window.addEventListener("dragover", stop);
    window.addEventListener("drop", stop);
    return () => {
      window.removeEventListener("dragover", stop);
      window.removeEventListener("drop", stop);
    };
  }, []);

  // What the map numbers: your ranked list, or else the best spots in view.
  const mapSpots = useMemo<Spot[] | undefined>(
    () =>
      ranked
        ? ranked.map((r) => ({ n: r.n, lon: r.lon, lat: r.lat, name: r.name, level: r.blocked ? "poor" : r.level, reason: r.reason, pct: r.pct, score: r.report.score }))
        : (spots ?? undefined),
    [ranked, spots],
  );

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
    const name = site?.name ?? placeLabel(report);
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
          const b = bestFit(assetFits(report).filter((f) => f.id !== "kitchen"));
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
  }, [report, data, features, shortlist, siteId, site?.name]);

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

  // The side panel and the site report float over the map. The map keeps what you are
  // looking at in the uncovered middle.
  const inset = { left: sideOpen ? 352 : 0, right: report ? 432 : 0 };
  const leftEdge = sideOpen ? "left-[364px]" : "left-3";

  return (
    <TooltipProvider>
      <main
        className="relative h-full overflow-hidden bg-[#0b0e14]"
        data-panel={report ? "open" : "closed"}
        data-side={sideOpen ? "open" : "closed"}
        onDragOver={(e) => {
          if (!data || !e.dataTransfer.types.includes("Files")) return;
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          const f = e.dataTransfer.files[0];
          if (f) f.text().then((t) => loadList(f.name, t));
        }}
      >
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
            inset={inset}
            onPick={(lon, lat) => setSite({ lon, lat })}
            onCursor={setCursor}
            onView={(b) => {
              view.current = b;
              if (pendingSpots.current) {
                pendingSpots.current = false;
                findSpots();
              }
            }}
            spots={mapSpots}
          />
        ) : (
          <div className="absolute inset-0 grid place-items-center">
            <div className="w-72 text-center">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="mascot.jpg" alt="" className="mx-auto size-28 mix-blend-lighten" />
              <p className="mt-2 text-[14px] font-bold">Loading grid data</p>
              <div className="mt-3 h-[3px] overflow-hidden rounded-full bg-muted">
                <div className="h-full rounded-full bg-primary transition-[width]" style={{ width: `${Math.max(6, progress * 100)}%` }} />
              </div>
              <p className="mt-2 text-[11.5px] leading-snug text-muted-foreground">Transmission lines, substations and plants for the lower 48 states</p>
            </div>
          </div>
        )}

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
            counts={data?.meta.counts ?? null}
            aiName={aiName}
            onSetupAI={() => setSetupStep(1)}
            onHide={() => setSideOpen(false)}
            site={site}
            spots={spots}
            spotProgress={spotProgress}
            spotNote={spotNote}
            onFindSpots={findSpots}
            onOpenSpot={(sp) => {
              setSite({ lon: sp.lon, lat: sp.lat });
              setFlyTo({ center: [sp.lon, sp.lat], zoom: 11.5, key: Date.now() });
            }}
            blind={data ? blindTestFor(data, modelFor(data, focus)) : null}
            ranked={ranked}
            siteList={siteList}
            listBusy={listBusy}
            listNote={listNote}
            onListFile={(f) => f.text().then((t) => loadList(f.name, t))}
            onSampleList={loadSample}
            onExportList={exportList}
            onClearList={clearList}
            onExportSpots={exportSpots}
            onOpenRanked={(r) => {
              setSite({ lon: r.lon, lat: r.lat, name: r.name });
              setFlyTo({ center: [r.lon, r.lat], zoom: 12, key: Date.now() });
            }}
          />
        )}

        {/* Search, with the spot under the pointer beside it */}
        <div className={`pointer-events-none absolute top-3 z-30 flex items-center gap-3 right-[140px] ${leftEdge}`}>
          {!sideOpen && (
            <div className="show-panel app-drag pointer-events-auto flex h-10 shrink-0 items-center gap-2.5 rounded-xl border bg-card/[0.86] pr-3.5 pl-2 shadow-[0_14px_40px_rgb(0_0_0/0.45)] backdrop-blur-xl">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="logo.png" alt="" className="size-7 rounded-[8px]" />
              <span className="text-[13px] font-semibold">Pop Rocks</span>
              <button onClick={() => setSideOpen(true)} className="text-[12px] text-muted-foreground hover:text-foreground">
                Show panel
              </button>
            </div>
          )}
          {data && (
            <div className="pointer-events-auto w-[420px] min-w-0 shrink">
              <SearchBox
                places={data.places}
                onSelect={(r) => {
                  setActiveRegion(null);
                  setSite({ lon: r.lon, lat: r.lat });
                  setFlyTo({ center: [r.lon, r.lat], zoom: r.kind === "county" ? 9 : r.kind === "address" ? 13 : 10.5, key: Date.now() });
                }}
              />
            </div>
          )}
          {cursor && (
            <span className="num hidden shrink-0 rounded-md bg-[#0b0e14]/60 px-1.5 py-0.5 text-[10.5px] text-faint xl:block">
              {cursor.lat.toFixed(4)}, {cursor.lon.toFixed(4)}&nbsp;&nbsp;z{cursor.zoom.toFixed(1)}
            </span>
          )}
        </div>

        <button
          onClick={() => setShowList((v) => !v)}
          aria-pressed={showList}
          className={`absolute top-3 right-3 z-30 flex h-10 items-center gap-2.5 rounded-xl border px-4 text-[13px] font-semibold shadow-[0_14px_40px_rgb(0_0_0/0.45)] backdrop-blur-xl ${showList ? "border-primary/50 bg-primary/[0.16]" : "bg-card/[0.86] hover:border-input"}`}
        >
          Shortlist
          <span className={`num text-[12.5px] ${shortlist.length ? "text-primary" : "text-faint"}`}>{shortlist.length}</span>
        </button>

        {data && (
          <div className={`pointer-events-none absolute bottom-3 z-10 ${leftEdge}`}>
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
            sideOpen={sideOpen}
          />
        )}
        {report && (
          <SitePanel report={report} model={activeModel!} result={modelResult} blind={data ? blindTestFor(data, activeModel) : null} name={site?.name} focus={focus} saved={isSaved} onSave={toggleSave} onClose={() => setSite(null)} radius={radius} setRadius={setRadius} chatContext={chatContext} />
        )}
        {dragging && (
          <div className="pointer-events-none absolute inset-0 z-50 grid place-items-center bg-[#0b0e14]/55 backdrop-blur-[2px]">
            <div className="rounded-2xl border border-primary/50 bg-card/[0.94] px-9 py-7 text-center shadow-[0_14px_40px_rgb(0_0_0/0.45)]">
              <div className="text-[17px] font-semibold">Drop to rank these sites</div>
              <div className="mt-1 text-[12.5px] text-muted-foreground">
                For a {ASSETS.find((a) => a.id === focus)!.name.toLowerCase()}, with the same rules and models as the site report
              </div>
            </div>
          </div>
        )}
      </main>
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
