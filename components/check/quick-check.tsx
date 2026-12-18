"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { MapView, type LayerState, type MapViewProps } from "@/components/atlas/map-view";
import { loadAtlas, type AtlasData } from "@/lib/data";
import { analyzeSite, fmtMi, placeLabel } from "@/lib/score";
import { onCoveredLand, type Spot } from "@/lib/spots";
import { answerFor, answerText, bestNearby, fmtNeed, keyFacts, LEVEL_TEXT, nextSteps, PRESETS, presetFor, type Answer, type Level, type Option } from "@/lib/answer";
import { fmtCap } from "@/lib/capacity";
import { geocode } from "@/lib/geocode";
import { zoningAt, type SiteZoning } from "@/lib/zoning";
import { floodAt, type SiteFlood } from "@/lib/flood";
import { cn } from "@/lib/utils";

// One question at the center: type a site and the power it needs, get one answer. Around it, just
// enough to act on: the substations and lines on the map, a few facts, who to call, and the best
// spots nearby. Everything else lives on the full map (app/map).

const LAYERS: LayerState = {
  hotspots: false,
  lines: true,
  substations: true,
  plants: false,
  highways: false,
  urban: true,
  counties: false,
  capacity: true,
  utilities: false,
  zoning: false,
  rail: false,
  brownfields: false,
  flood: false,
  gas: false,
  parcels: false,
};

const CARD = 440; // card width in px, kept clear when the map centers on a site
const LEVEL_CLS: Record<Level, string> = { yes: "text-primary", maybe: "text-amber", no: "text-coral" };
const TO_FIT = { yes: "good", maybe: "maybe", no: "poor" } as const;

// "40.73, -73.925" or "40.73 -73.925", lat first. Swapped if it only makes sense the other way.
function parseCoords(q: string) {
  const m = q.trim().match(/^(-?\d+(?:\.\d+)?)[,\s]+(-?\d+(?:\.\d+)?)$/);
  if (!m) return null;
  let [lat, lon] = [Number(m[1]), Number(m[2])];
  if (Math.abs(lat) > 90) [lat, lon] = [lon, lat];
  return { lat, lon };
}

type Site = { lon: number; lat: number; label: string | null };

// A label on the left, a value on the right
function Row({ label, sub, value }: { label: string; sub?: string; value: string }) {
  return (
    <div className="flex items-baseline gap-3 py-1.5">
      <div className="min-w-0 flex-1">
        <div className="text-[12px] text-muted-foreground">{label}</div>
        {sub && <div className="truncate text-[13px]">{sub}</div>}
      </div>
      <div className="num shrink-0 text-[15px] font-semibold">{value}</div>
    </div>
  );
}

// Same page, other route: keeps ?mac=1 so the Mac app still leaves room for the window buttons
function goTo(path: string) {
  location.href = path + location.search;
}

// Where the answer came from. A rule of thumb is marked plainly, never dressed up as a measurement.
function Basis({ answer, mw }: { answer: Answer; mw: number }) {
  const link = (
    <a href={answer.source.url} target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-foreground">
      {answer.source.text}
    </a>
  );
  if (answer.basis === "map")
    return (
      <p className="mt-4 text-[12px] leading-snug text-muted-foreground">
        From the utility&apos;s own capacity map: {link}. Confirm with the utility before signing anything.
      </p>
    );
  const big = answer.basis === "big";
  return (
    <div className="mt-4 rounded-xl bg-secondary/80 px-4 py-3">
      <div className="text-[13px] font-semibold text-amber">{big ? "Too big for the published numbers" : "Spare capacity not published here"}</div>
      <p className="mt-1 text-[12px] leading-snug text-muted-foreground">
        {big
          ? `${answer.utility} publishes spare capacity for its local lines, ${fmtCap(answer.localMw ?? 0)} at most within half a mile here, but ${fmtNeed(mw)} usually gets its own feed from a substation. `
          : "The utility doesn't publish how much new load its lines can take at this spot. "}
        So this answer is a rule of thumb from the voltage and distance of what&apos;s nearby, and only a load study from the utility can
        confirm it. {link}.
      </p>
    </div>
  );
}

export function QuickCheck() {
  const [data, setData] = useState<AtlasData | null>(null);
  const [progress, setProgress] = useState(0);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [mwText, setMwText] = useState("25");
  const [site, setSite] = useState<Site | null>(null);
  const [mw, setMw] = useState(25);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [flyTo, setFlyTo] = useState<MapViewProps["flyTo"]>(null);
  const [options, setOptions] = useState<Option[] | null>(null);
  const [extras, setExtras] = useState<{ id: string; zoning?: SiteZoning; flood?: SiteFlood } | null>(null);
  const [copied, setCopied] = useState(false);
  const run = useRef(0);

  // The Mac app opens with ?mac=1: leave room for the window buttons.
  useEffect(() => {
    if (new URLSearchParams(location.search).has("mac")) document.documentElement.dataset.desktop = "mac";
  }, []);

  useEffect(() => {
    loadAtlas((d, t) => setProgress(d / t))
      .then(setData)
      .catch((e) => setLoadError(String(e?.message ?? e)));
  }, []);

  // Zoning and flood maps load on demand, so those facts arrive a moment after the answer
  const siteId = site ? `${site.lat.toFixed(4)},${site.lon.toFixed(4)}` : "";
  const baseReport = useMemo(() => (data && site ? analyzeSite(data, site.lon, site.lat, 25) : null), [data, site]);
  const report = useMemo(() => {
    if (!baseReport) return null;
    const x = extras?.id === siteId ? extras : null;
    return { ...baseReport, zoning: x?.zoning, flood: x?.flood };
  }, [baseReport, extras, siteId]);
  const answer = useMemo(() => (report ? answerFor(report, mw) : null), [report, mw]);
  const steps = useMemo(() => (report ? nextSteps(report, mw) : null), [report, mw]);
  const place = site?.label ?? (report ? placeLabel(report) : "");
  const typed = Number(mwText);

  useEffect(() => {
    if (!baseReport) return;
    const id = siteId;
    const { lon, lat } = baseReport;
    let live = true;
    const add = (part: { zoning?: SiteZoning; flood?: SiteFlood }) => live && setExtras((e) => ({ ...(e?.id === id ? e : {}), ...part, id }));
    zoningAt(lon, lat, baseReport.county?.slice(-2) ?? null).then((zoning) => add({ zoning }));
    floodAt(lon, lat).then((flood) => add({ flood }));
    return () => {
      live = false;
    };
  }, [baseReport, siteId]);
  const picked = typed > 0 ? presetFor(typed) : null;

  // Look for the best spots nearby once the answer is up
  useEffect(() => {
    const id = ++run.current;
    setOptions(null);
    if (!data || !site) return;
    bestNearby(data, site.lon, site.lat, mw).then((o) => id === run.current && setOptions(o));
  }, [data, site, mw]);

  const mapSpots = useMemo<Spot[] | undefined>(
    () => options?.map((o, i) => ({ n: i + 1, lon: o.lon, lat: o.lat, name: o.name, level: TO_FIT[o.answer.level], reason: o.answer.why, pct: null, score: o.report.score })),
    [options],
  );

  function go(lon: number, lat: number, label: string | null) {
    if (!data) return;
    if (!onCoveredLand(data, lon, lat)) {
      setNote("That spot is outside the lower 48 states, which is all Pop Rocks covers.");
      return;
    }
    setNote(null);
    setSite({ lon, lat, label });
    setFlyTo({ center: [lon, lat], zoom: 11, key: Date.now() });
  }

  async function check(e: React.FormEvent) {
    e.preventDefault();
    if (!(typed > 0)) {
      setNote("Type how many MW the site needs, like 25.");
      return;
    }
    setMw(typed);
    const q = query.trim();
    if (!q) {
      if (!site) setNote("Type an address or coordinates, or click the map.");
      return;
    }
    const c = parseCoords(q);
    if (c) return go(c.lon, c.lat, null);
    setBusy(true);
    setNote(null);
    try {
      const hits = await geocode(q);
      if (!hits.length) setNote("No match for that address. Try adding the city and state, or paste coordinates.");
      else go(hits[0].lon, hits[0].lat, hits[0].label);
    } catch (err) {
      setNote(`${(err as Error).message} Coordinates work everywhere, like 40.7300, -73.9250.`);
    } finally {
      setBusy(false);
    }
  }

  // Picking a building fills in its usual load and checks again
  function pick(mwFor: number) {
    setMwText(String(mwFor));
    if (site) setMw(mwFor);
  }

  async function copy() {
    if (!report || !answer) return;
    await navigator.clipboard.writeText(answerText(place, report, mw, answer, options));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  function openOption(o: Option) {
    setQuery(`${o.lat.toFixed(4)}, ${o.lon.toFixed(4)}`);
    go(o.lon, o.lat, null);
  }

  return (
    <main className="relative h-full overflow-hidden bg-[#050912]">
      {data && (
        <MapView
          data={data}
          layers={LAYERS}
          minKv={-1}
          fuels={[]}
          minMw={0}
          hotspotKv={0}
          report={report}
          flyTo={flyTo}
          inset={{ left: CARD + 24, right: 0 }}
          spots={mapSpots}
          onPick={(lon, lat) => {
            setQuery(`${lat.toFixed(4)}, ${lon.toFixed(4)}`);
            if (typed > 0) setMw(typed);
            go(lon, lat, null);
          }}
          onCursor={() => {}}
        />
      )}

      <section
        className="absolute top-3 left-3 z-20 flex max-h-[calc(100%-24px)] flex-col overflow-hidden rounded-2xl border bg-card/[0.92] shadow-[0_14px_40px_rgb(0_0_0/0.45)] backdrop-blur-xl"
        style={{ width: CARD }}
      >
        <div className="h-[3px] shrink-0 bg-candy" />
        <div className="traffic-space app-drag" />
        <div className="min-h-0 flex-1 overflow-y-auto px-7 pt-6 pb-6">
          <div className="app-drag flex items-center gap-2.5">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="logo.png" alt="" className="size-8 rounded-[9px]" />
            <span className="text-[15px] font-semibold tracking-[-0.01em]">Pop Rocks</span>
          </div>

          <h1 className="mt-6 text-[26px] leading-tight font-semibold tracking-tight">Can the grid power your site?</h1>
          <p className="mt-2 text-[13.5px] leading-snug text-muted-foreground">Type where it is and what you&apos;re building, or click the map.</p>

          <form onSubmit={check} className="mt-5 grid gap-3">
            <label className="grid gap-1">
              <span className="text-[12px] text-muted-foreground">Address or coordinates</span>
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="40.7300, -73.9250"
                className="h-11 rounded-[10px] border bg-secondary/80 px-3.5 text-[14px] outline-none placeholder:text-faint focus:border-ring"
              />
            </label>
            <div className="grid gap-1">
              <span className="text-[12px] text-muted-foreground">What you&apos;re building</span>
              <div className="-mx-1 grid grid-cols-2 gap-1">
                {PRESETS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => pick(p.mw)}
                    aria-pressed={picked?.id === p.id}
                    className={cn(
                      "flex items-baseline justify-between rounded-lg px-2.5 py-2 text-left text-[13px]",
                      picked?.id === p.id ? "bg-primary/[0.22] font-semibold text-foreground" : "text-muted-foreground hover:bg-secondary/70 hover:text-foreground",
                    )}
                  >
                    {p.name}
                    <span className={cn("num text-[11px] font-normal", picked?.id === p.id ? "text-primary" : "text-faint")}>{p.label}</span>
                  </button>
                ))}
              </div>
            </div>
            <div className="flex items-end gap-2.5">
              <label className="grid flex-1 gap-1">
                <span className="text-[12px] text-muted-foreground">Power it needs</span>
                <span className="flex h-11 items-center rounded-[10px] border bg-secondary/80 pr-3.5 focus-within:border-ring">
                  <input
                    value={mwText}
                    onChange={(e) => setMwText(e.target.value.replace(/[^\d.]/g, ""))}
                    inputMode="decimal"
                    className="num h-full min-w-0 flex-1 bg-transparent px-3.5 text-[14px] outline-none"
                  />
                  <span className="text-[13px] text-muted-foreground">MW</span>
                </span>
              </label>
              <Button type="submit" className="h-11 rounded-[10px] px-6 text-[14px]" disabled={!data || busy}>
                {busy ? "Looking up" : "Check"}
              </Button>
            </div>
          </form>
          {note && <p className="mt-3 text-[12.5px] leading-snug text-amber">{note}</p>}

          {!data && !loadError && (
            <div className="mt-6">
              <div className="h-[3px] overflow-hidden rounded-full bg-muted">
                <div className="h-full rounded-full bg-primary transition-[width]" style={{ width: `${Math.max(6, progress * 100)}%` }} />
              </div>
              <p className="mt-2 text-[12px] text-muted-foreground">Loading the US grid</p>
            </div>
          )}
          {loadError && <p className="mt-4 text-[12.5px] text-coral">The grid data did not load: {loadError}</p>}

          {report && answer && (
            <div className="mt-7">
              {/* The answer sits on a Carolina blue band, edge to edge across the card */}
              <div className="-mx-7 bg-primary/[0.12] px-7 py-6">
                <div className="text-[12px] text-muted-foreground">
                  {place}, <span className="num">{fmtNeed(mw)}</span>
                </div>
                <div className={cn("mt-1 text-[38px] leading-none font-bold tracking-tight", LEVEL_CLS[answer.level])}>{LEVEL_TEXT[answer.level]}</div>
                {/* Right under the answer, so a rule of thumb never reads like a measured number */}
                <div className={cn("mt-2 text-[12.5px] font-medium", answer.basis === "map" ? "text-primary" : "text-amber")}>
                  {answer.basis === "map" ? "From the utility's own numbers" : "Rule of thumb, not the utility's numbers"}
                </div>
                <p className="mt-2.5 text-[14px] leading-snug">{answer.why}</p>
              </div>

              <div className="mt-3 border-b py-1.5">
                {keyFacts(report, mw).map((f) => (
                  <Row key={f.label} label={f.label} sub={f.sub} value={f.value} />
                ))}
              </div>

              <Basis answer={answer} mw={mw} />

              {steps && (
                <div className="mt-6">
                  <h2 className="text-[13px] font-semibold">Who to call</h2>
                  <p className="mt-1.5 text-[13px] leading-snug">
                    {steps.utility ? `${steps.utility} serves this site.` : "Pop Rocks found no utility territory here, so start with the local utility."}{" "}
                    <span className="text-muted-foreground">{steps.price}</span>
                  </p>
                  <div className="mt-2.5 grid gap-2">
                    {steps.ask.map((q) => (
                      <p key={q} className="border-l-2 border-primary/50 pl-3 text-[12.5px] leading-snug text-muted-foreground">
                        {q}
                      </p>
                    ))}
                  </div>
                </div>
              )}

              <div className="mt-6">
                <div className="flex items-baseline justify-between">
                  <h2 className="text-[13px] font-semibold">Best spots nearby for {fmtNeed(mw)}</h2>
                  <span className="text-[11px] text-faint">Within 8 miles</span>
                </div>
                {options === null ? (
                  <p className="mt-2 text-[12px] text-muted-foreground">Checking the land around it</p>
                ) : options.length === 0 ? (
                  <p className="mt-2 text-[12px] leading-snug text-muted-foreground">Nothing within 8 miles is likely to carry {fmtNeed(mw)}.</p>
                ) : (
                  <div className="-mx-2.5 mt-1.5 grid">
                    {options.map((o, i) => (
                      <button key={i} onClick={() => openOption(o)} className="group flex items-start gap-3 rounded-lg px-2.5 py-2 text-left hover:bg-secondary/70">
                        <span className="num w-4 shrink-0 pt-[3px] text-[11px] text-faint">{String(i + 1).padStart(2, "0")}</span>
                        <span className="min-w-0 flex-1">
                          <span className="block text-[13px]">
                            {fmtMi(o.mi)} {o.dir}
                          </span>
                          <span className="block text-[11.5px] leading-snug text-muted-foreground">{o.answer.why}</span>
                        </span>
                        <span className="shrink-0 pt-px text-right">
                          <span className={cn("block text-[12px] font-semibold", LEVEL_CLS[o.answer.level])}>{LEVEL_TEXT[o.answer.level]}</span>
                          <span className="block text-[10.5px] text-faint">{o.answer.basis === "map" ? "Utility's numbers" : "Rule of thumb"}</span>
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {data && !report && (
            <p className="mt-6 text-[12px] leading-snug text-faint">
              Covers the lower 48 states. Spare capacity comes from SCE, Con Edison, National Grid and Rhode Island Energy, which publish
              it. Everywhere else the answer is a rule of thumb, and it says so.
            </p>
          )}

          <div className="mt-6 flex items-baseline justify-between gap-4 border-t pt-4 text-[12px]">
            {report && answer ? (
              <button onClick={copy} className="text-muted-foreground hover:text-foreground">
                {copied ? "Copied" : "Copy as text"}
              </button>
            ) : (
              <span className="text-faint">Checking a list of sites?</span>
            )}
            <button onClick={() => goTo("map")} className="text-primary hover:underline underline-offset-2">
              Open the full map
            </button>
          </div>
        </div>
      </section>
    </main>
  );
}
