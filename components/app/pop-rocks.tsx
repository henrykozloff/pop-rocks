"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { MapView, type Camera, type Pin } from "@/components/map/map-view";
import { START_LAYERS } from "@/components/map/layers";
import { AnswerBand, KeyFacts, WhoToCall } from "@/components/panel/answer";
import { Details, type SiteModelResult } from "@/components/panel/details";
import { DataSources, Layers, MapKey } from "@/components/panel/layers";
import { TextButton } from "@/components/panel/parts";
import { Sites } from "@/components/panel/sites";
import { Spots, type ViewSearch } from "@/components/panel/spots";
import { Size, START_SIZES, Uses } from "@/components/panel/uses";
import { Where } from "@/components/panel/where";
import { answerFor, type Level } from "@/lib/answer";
import { loadAtlas, type AtlasData } from "@/lib/data";
import { floodAt } from "@/lib/flood";
import { blindTestFor, modelFor, runModel, siteFeatures } from "@/lib/model";
import type { Found } from "@/lib/places";
import { analyzeSite, nearestSubstation, placeLabel, type SiteReport } from "@/lib/score";
import { rankedCsv, rankSites } from "@/lib/sitelist";
import { bestInView, bestNearby, onCoveredLand, viewTooWide, type Bounds, type Spot } from "@/lib/spots";
import { reportText } from "@/lib/summary";
import { countFor, useOf, USES, type Need, type UseId } from "@/lib/uses";
import { waterAt } from "@/lib/water";
import { zoningAt } from "@/lib/zoning";
import { forgetPlace, readPlace, writePlace } from "./remember";
import { useSites } from "./use-sites";
import { useNarrow } from "./use-narrow";

// The whole app: one map and one scrolling panel. Pick a place and what you want to power, and the
// answer comes first, with everything behind it further down the panel.

const PANEL = 440; // the panel's width in px, margin included

type Site = { lon: number; lat: number; name: string | null; hint?: string };

const NO_SEARCH: ViewSearch = { spots: null, share: null, note: null };
const zoomFor: Record<Found["kind"], number> = { town: 11, county: 9.5, state: 6, zip: 11.5, coords: 12, address: 13 };

function saveFile(name: string, text: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

export function PopRocks() {
  const [data, setData] = useState<AtlasData | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [use, setUse] = useState<UseId>("warehouse");
  const [sizes, setSizes] = useState(START_SIZES);
  const [site, setSite] = useState<Site | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [layers, setLayers] = useState(START_LAYERS);
  const [camera, setCamera] = useState<Camera | null>(null);
  const [nearby, setNearby] = useState<Spot[] | null>(null);
  const [search, setSearch] = useState(NO_SEARCH);
  const [copied, setCopied] = useState(false);
  const [dragging, setDragging] = useState(false);
  const view = useRef<(() => Bounds) | null>(null);
  const searchRun = useRef(0);
  const panel = useRef<HTMLDivElement>(null);
  const narrow = useNarrow();

  const mw = sizes[use].mw;
  const need = useMemo<Need>(() => ({ use, mw }), [use, mw]);
  const mine = useSites(data, need);
  const ready = data !== null && data.stage !== "map";

  // ---------- starting up ----------

  useEffect(() => {
    // The Mac app opens with ?mac=1: leave room for the window buttons
    if (new URLSearchParams(location.search).has("mac")) document.documentElement.dataset.desktop = "mac";
    loadAtlas(setData).catch((e) => setFailed(String(e?.message ?? e)));
    // Pick up where the address bar says, so a reload keeps the site
    const last = readPlace();
    if (!last) return;
    if (last.need) resize(last.need.use, last.need.mw);
    if (last.need) setUse(last.need.use);
    setSite(last.site);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Go to that site once the grid is here
  const started = data !== null;
  useEffect(() => {
    if (started && site) setCamera({ center: [site.lon, site.lat], zoom: zoomToGrid(site, 11), key: Date.now() });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [started]);

  useEffect(() => {
    if (site) writePlace(site, need);
  }, [site, need]);

  // ---------- the site report ----------

  const base = useMemo(() => (data && ready && site ? analyzeSite(data, site.lon, site.lat, 25) : null), [data, ready, site]);

  // Zoning, flood and water files load on demand, so those facts arrive a moment after the answer
  const [extras, setExtras] = useState<Partial<SiteReport>>({});
  useEffect(() => {
    if (!site || !base) return;
    let live = true;
    const { lon, lat } = site;
    const state = base.county?.slice(-2) ?? null;
    const add = (part: Partial<SiteReport>) => live && setExtras((e) => ({ ...e, ...part }));
    setExtras({});
    zoningAt(lon, lat, state).then((zoning) => add({ zoning }));
    floodAt(lon, lat).then((flood) => add({ flood }));
    waterAt(lon, lat, state).then((water) => add({ water }));
    return () => {
      live = false;
    };
  }, [site, base]);

  const report = useMemo(() => base && { ...base, ...extras }, [base, extras]);
  const answer = useMemo(() => report && answerFor(report, mw), [report, mw]);
  const levels = useMemo(() => report && (Object.fromEntries(USES.map((u) => [u.id, answerFor(report, sizes[u.id].mw).level])) as Record<UseId, Level>), [report, sizes]);
  const scored = useMemo<SiteModelResult | null>(() => {
    const model = data && modelFor(data, use);
    return data && base && model ? { model, result: runModel(model, siteFeatures(data, base)), blind: blindTestFor(data, model) } : null;
  }, [data, base, use]);

  // ---------- best spots ----------

  useEffect(() => {
    let live = true;
    setNearby(null);
    if (data?.stage === "all" && site) bestNearby(data, site.lon, site.lat, need).then((s) => live && setNearby(s));
    return () => {
      live = false;
    };
  }, [data, site, need]);

  // The top twenty belong to one project, so a new one clears them
  useEffect(() => {
    searchRun.current++;
    setSearch(NO_SEARCH);
  }, [need]);

  async function searchView() {
    if (!data || !view.current) return;
    const bounds = view.current();
    if (viewTooWide(bounds)) return setSearch({ ...NO_SEARCH, note: "Zoom in to about the size of a metro area first." });
    const run = ++searchRun.current;
    setSearch({ spots: null, share: 0, note: null });
    const spots = await bestInView(data, bounds, need, (share) => run === searchRun.current && setSearch({ spots: null, share, note: null }));
    if (run !== searchRun.current) return;
    setSearch(spots.length ? { spots, share: null, note: null } : { ...NO_SEARCH, note: "Nothing in view is likely to carry that much. Try another area or a smaller size." });
  }

  // ---------- what people do ----------

  function resize(id: UseId, size: number) {
    setSizes((s) => ({ ...s, [id]: { mw: size, count: countFor(useOf(id), size) } }));
  }

  // Far from the grid, zoom out until the nearest substation shows
  function zoomToGrid(to: Site, zoom: number) {
    const mi = data ? (nearestSubstation(data, to.lon, to.lat)?.mi ?? 40) : 0;
    return mi > 4 ? Math.min(zoom, 12.5 - Math.log2(mi)) : zoom;
  }

  // Move to a spot and check it. zoom null keeps the map where it is.
  function go(to: Site, zoom: number | null) {
    if (data && !onCoveredLand(data, to.lon, to.lat)) return setNote("Pop Rocks covers land in the lower 48 states.");
    setNote(null);
    setCopied(false);
    setSite(to);
    if (zoom !== null) setCamera({ center: [to.lon, to.lat], zoom: zoomToGrid(to, zoom), key: Date.now() });
    panel.current?.scrollTo({ top: 0 });
  }

  function found(f: Found) {
    if (f.bounds) {
      close();
      return setCamera({ bounds: f.bounds, key: Date.now() });
    }
    const middle = f.kind === "town" || f.kind === "county" || f.kind === "zip";
    go({ lon: f.lon, lat: f.lat, name: f.kind === "coords" ? null : f.label, hint: middle ? `This is the middle of ${f.label}. Click the map to check an exact spot.` : undefined }, zoomFor[f.kind]);
  }

  function close() {
    setSite(null);
    setNote(null);
    forgetPlace();
  }

  async function addFile(text: string) {
    const placed = await mine.add(text);
    if (!placed.length) return;
    const xs = placed.map((p) => p.lon), ys = placed.map((p) => p.lat);
    setCamera({ bounds: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)], key: Date.now() });
  }

  const addSample = () =>
    fetch("sample-sites.csv")
      .then((r) => r.text())
      .then(addFile)
      .catch(() => mine.setNote("The sample did not load."));

  async function exportSpots() {
    if (!data || !search.spots) return;
    const list = search.spots.map((s) => ({ row: s.n, name: s.name, address: null, lon: s.lon, lat: s.lat }));
    saveFile("pop-rocks-best-spots.csv", rankedCsv(data, await rankSites(data, list, need), [], need));
  }

  async function copy() {
    if (!report) return;
    await navigator.clipboard.writeText(reportText(title, report, scored?.result ?? null, need, nearby));
    setCopied(true);
  }

  // Printing opens every fold first, so the page has the whole report
  function print() {
    const folds = [...(panel.current?.querySelectorAll<HTMLDetailsElement>("[data-report] details") ?? [])];
    const closed = folds.filter((f) => !f.open);
    closed.forEach((f) => (f.open = true));
    window.addEventListener("afterprint", () => closed.forEach((f) => (f.open = false)), { once: true });
    window.print();
  }

  const title = site?.name ?? (report ? placeLabel(report) : site ? `${site.lat.toFixed(4)}, ${site.lon.toFixed(4)}` : "");
  const saved = site ? mine.has(site) : false;

  const pins = useMemo<Pin[]>(() => {
    const spot = (s: Spot): Pin => ({ n: s.n, lon: s.lon, lat: s.lat, name: s.name, level: s.answer.level });
    return [
      ...mine.ranked.map((s): Pin => ({ n: s.n, lon: s.lon, lat: s.lat, name: s.name, level: s.blocked ? "no" : s.answer.level, mine: true })),
      ...(search.spots ?? (site ? nearby : null) ?? []).map(spot),
    ];
  }, [mine.ranked, search.spots, nearby, site]);

  return (
    <main
      className="relative h-full overflow-hidden bg-ink print:h-auto print:bg-white print:overflow-visible"
      onDragOver={(e) => {
        e.preventDefault();
        if (e.dataTransfer.types.includes("Files")) setDragging(true);
      }}
      onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node | null) && setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        e.dataTransfer.files[0]?.text().then(addFile);
      }}
    >
      <div className="absolute inset-0 print:hidden">
        {data && (
          <MapView
            data={data}
            layers={layers}
            report={report}
            mw={mw}
            level={answer?.level ?? null}
            pins={pins}
            camera={camera}
            inset={narrow ? { left: 0, bottom: Math.round(innerHeight * 0.58) } : { left: PANEL, bottom: 0 }}
            onPick={(lon, lat, name) => go({ lon, lat, name: name ?? null }, null)}
            view={view}
          />
        )}
        {data && !narrow && (
          <div className="pointer-events-none absolute top-3 right-14 z-10 flex" style={{ left: PANEL + 12 }}>
            <MapKey on={layers} />
          </div>
        )}
      </div>

      <div className="panel absolute z-20 flex flex-col overflow-hidden border bg-card/[0.95] shadow-[0_18px_50px_rgb(0_0_0/0.55)] backdrop-blur-xl" style={narrow ? undefined : { width: PANEL - 12 }}>
        <div className="h-1 shrink-0 bg-candy" />
        <div className="traffic-space app-drag" />
        <div ref={panel} className="min-h-0 flex-1 overflow-y-auto px-6 pt-5 pb-6 print:overflow-visible">
          <header className="app-drag flex items-center gap-3">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="logo.png" alt="" className="size-10 rounded-[11px]" />
            <span className="text-[19px] font-extrabold tracking-[-0.02em]">Pop Rocks</span>
          </header>

          {!site && (
            <div className="mt-6">
              <h1 className="text-[30px] leading-[1.08] font-extrabold tracking-[-0.03em]">Can the grid power it?</h1>
              <p className="mt-2.5 text-[14px] leading-snug text-muted-foreground">Type any US place or click the map. Pop Rocks checks the substations, power lines and plants around it.</p>
            </div>
          )}

          <div className="mt-5 print:hidden">
            <Where data={data} value={title} onFound={found} onClear={close} />
            {(note || site?.hint) && <p className={`mt-2 text-[12.5px] leading-snug ${note ? "text-amber" : "text-muted-foreground"}`}>{note ?? site?.hint}</p>}
          </div>

          <div className="mt-4">
            <Uses need={need} sizes={sizes} levels={levels} onPick={setUse} />
            <Size key={use} use={use} size={sizes[use]} onChange={(s) => setSizes((all) => ({ ...all, [use]: s }))} />
          </div>

          {failed && <p className="mt-5 text-[13px] leading-snug text-coral">The grid data did not load: {failed}</p>}
          {!failed && (!data || (site && !report)) && <p className="mt-5 text-[13px] text-muted-foreground">Loading the US grid</p>}

          {site && report && answer && (
            <div data-report className="mt-4">
              <AnswerBand place={title} report={report} need={need} answer={answer} />
              <div className="mt-3.5 flex gap-6 print:hidden">
                <TextButton strong onClick={() => (saved ? mine.remove(site) : mine.save({ name: title, lon: site.lon, lat: site.lat }))}>
                  {saved ? "Saved, remove it" : "Save this site"}
                </TextButton>
                <TextButton onClick={copy}>{copied ? "Copied" : "Copy report"}</TextButton>
                <TextButton onClick={print}>Print or PDF</TextButton>
              </div>
              <div className="mt-3.5">
                <KeyFacts report={report} need={need} />
              </div>
              <div className="mt-5">
                <WhoToCall report={report} need={need} />
              </div>
              <div className="mt-6">
                <Spots need={need} here={answer} nearby={nearby} view={search} site={site} ready={data?.stage === "all"} onOpen={openSpot} onSearch={searchView} onExport={exportSpots} onClear={() => setSearch(NO_SEARCH)} />
              </div>
              <div className="mt-6">
                <Details report={report} need={need} scored={scored} />
              </div>
            </div>
          )}

          {!site && (
            <div className="mt-5">
              <Spots need={need} here={null} nearby={null} view={search} site={null} ready={data?.stage === "all"} onOpen={openSpot} onSearch={searchView} onExport={exportSpots} onClear={() => setSearch(NO_SEARCH)} />
            </div>
          )}

          <div className={site ? "print:hidden" : "mt-6 print:hidden"}>
            <Sites
              need={need}
              ranked={mine.ranked}
              count={mine.sites.length}
              unplaced={mine.unplaced}
              busy={mine.busy}
              note={mine.note}
              open={site}
              onOpen={(s) => go({ lon: s.lon, lat: s.lat, name: s.name }, 12)}
              onRemove={mine.remove}
              onFile={(f) => f.text().then(addFile)}
              onSample={addSample}
              onExport={() => data && saveFile("pop-rocks-sites.csv", rankedCsv(data, mine.ranked, mine.unplaced, need))}
              onClear={mine.clear}
            />
            <Layers on={layers} onChange={setLayers} />
            <DataSources built={data?.meta.built ?? ""} />
          </div>

          <p className="border-t pt-4 text-[11.5px] leading-snug text-faint">Screening estimates from public data for the lower 48 states. Only the utility can confirm what a site can have.</p>
        </div>
      </div>

      {dragging && (
        <div className="pointer-events-none absolute inset-0 z-50 grid place-items-center bg-ink/70">
          <div className="rounded-2xl border border-primary bg-card px-9 py-7 text-center">
            <div className="text-[19px] font-bold">Drop to rank these sites</div>
            <div className="mt-1 text-[13px] text-muted-foreground">Addresses, or latitude and longitude, one site per row</div>
          </div>
        </div>
      )}
    </main>
  );

  function openSpot(s: Spot) {
    go({ lon: s.lon, lat: s.lat, name: null }, 12);
  }
}
