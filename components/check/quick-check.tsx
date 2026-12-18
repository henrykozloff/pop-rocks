"use client";

import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { MapView, type LayerState, type MapViewProps } from "@/components/atlas/map-view";
import { loadAtlas, type AtlasData } from "@/lib/data";
import { analyzeSite, fmtKv, fmtMi, placeLabel, type SiteReport } from "@/lib/score";
import { onCoveredLand } from "@/lib/spots";
import { answerFor, fmtNeed, LEVEL_TEXT, type Answer, type Level } from "@/lib/answer";
import { fmtCap } from "@/lib/capacity";
import { geocode } from "@/lib/geocode";
import { cn } from "@/lib/utils";

// The whole app as one question: type a site and the power you need, get one answer.
// The map sits behind the card only to show where the site is and what is near it.

const LAYERS: LayerState = {
  hotspots: false,
  lines: true,
  substations: true,
  plants: false,
  highways: false,
  urban: true,
  counties: false,
  capacity: false,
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

// "40.73, -73.925" or "40.73 -73.925", lat first. Swapped if it only makes sense the other way.
function parseCoords(q: string) {
  const m = q.trim().match(/^(-?\d+(?:\.\d+)?)[,\s]+(-?\d+(?:\.\d+)?)$/);
  if (!m) return null;
  let [lat, lon] = [Number(m[1]), Number(m[2])];
  if (Math.abs(lat) > 90) [lat, lon] = [lon, lat];
  return { lat, lon };
}

type Site = { lon: number; lat: number; label: string | null };

function SubRow({ label, sub }: { label: string; sub: NonNullable<SiteReport["nearestSub"]> }) {
  const name = sub.props.est ? "Estimated from where lines end" : sub.props.name || "Unnamed";
  return (
    <div className="flex items-baseline gap-3 py-1.5">
      <div className="min-w-0 flex-1">
        <div className="text-[12px] text-muted-foreground">{label}</div>
        <div className="truncate text-[13px]">
          {name}, <span className="num">{fmtKv(sub.props.kv)}</span>
        </div>
      </div>
      <div className="num text-[15px] font-semibold">{fmtMi(sub.mi)}</div>
    </div>
  );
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
    <div className="mt-4 rounded-xl bg-amber/[0.1] px-4 py-3">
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
  const [mwText, setMwText] = useState("5");
  const [site, setSite] = useState<Site | null>(null);
  const [mw, setMw] = useState(5);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [flyTo, setFlyTo] = useState<MapViewProps["flyTo"]>(null);

  // The Mac app opens with ?mac=1: leave room for the window buttons.
  useEffect(() => {
    if (new URLSearchParams(location.search).has("mac")) document.documentElement.dataset.desktop = "mac";
  }, []);

  useEffect(() => {
    loadAtlas((d, t) => setProgress(d / t))
      .then(setData)
      .catch((e) => setLoadError(String(e?.message ?? e)));
  }, []);

  const report = useMemo(() => (data && site ? analyzeSite(data, site.lon, site.lat, 25) : null), [data, site]);
  const answer = useMemo(() => (report ? answerFor(report, mw) : null), [report, mw]);
  const strongerSub = report?.strongestSub && report.nearestSub && report.strongestSub.props.kv > report.nearestSub.props.kv ? report.strongestSub : null;

  function go(lon: number, lat: number, label: string | null) {
    if (!data) return;
    if (!onCoveredLand(data, lon, lat)) {
      setNote("That spot is outside the lower 48 states, which is all Pop Rocks covers.");
      return;
    }
    setNote(null);
    setSite({ lon, lat, label });
    setFlyTo({ center: [lon, lat], zoom: 12, key: Date.now() });
  }

  async function check(e: React.FormEvent) {
    e.preventDefault();
    const need = Number(mwText);
    if (!(need > 0)) {
      setNote("Type how many MW the site needs, like 5.");
      return;
    }
    setMw(need);
    const q = query.trim();
    if (!q) {
      if (site) return;
      setNote("Type an address or coordinates, or click the map.");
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

  return (
    <main className="relative h-full overflow-hidden bg-[#0b0e14]">
      {data ? (
        <div className="absolute inset-0 opacity-80">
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
            onPick={(lon, lat) => {
              setQuery(`${lat.toFixed(4)}, ${lon.toFixed(4)}`);
              setMw(Number(mwText) > 0 ? Number(mwText) : mw);
              go(lon, lat, null);
            }}
            onCursor={() => {}}
          />
        </div>
      ) : null}

      <section
        className="absolute top-3 left-3 z-20 flex max-h-[calc(100%-24px)] flex-col overflow-hidden rounded-2xl border bg-card/[0.92] shadow-[0_14px_40px_rgb(0_0_0/0.45)] backdrop-blur-xl"
        style={{ width: CARD }}
      >
        <div className="traffic-space app-drag" />
        <div className="min-h-0 flex-1 overflow-y-auto px-7 pt-6 pb-6">
          <div className="app-drag flex items-center gap-2.5">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="logo.png" alt="" className="size-8 rounded-[9px]" />
            <span className="text-[15px] font-semibold tracking-[-0.01em]">Pop Rocks</span>
          </div>

          <h1 className="mt-6 text-[26px] leading-tight font-semibold tracking-tight">Can the grid power your site?</h1>
          <p className="mt-2 text-[13.5px] leading-snug text-muted-foreground">Type where it is and how much power it needs.</p>

          <form onSubmit={check} className="mt-5 grid gap-2.5">
            <label className="grid gap-1">
              <span className="text-[12px] text-muted-foreground">Address or coordinates</span>
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="40.7300, -73.9250"
                className="h-11 rounded-[10px] border bg-secondary/80 px-3.5 text-[14px] outline-none placeholder:text-faint focus:border-ring"
              />
            </label>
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
            <div className="mt-7 border-t pt-6">
              <div className="text-[12px] text-muted-foreground">
                {site?.label ?? placeLabel(report)}, <span className="num">{fmtNeed(mw)}</span>
              </div>
              <div className={cn("mt-1 text-[34px] leading-none font-semibold tracking-tight", LEVEL_CLS[answer.level])}>{LEVEL_TEXT[answer.level]}</div>
              <p className="mt-3 text-[14px] leading-snug">{answer.why}</p>

              <div className="mt-5 border-y py-1.5">
                {report.nearestSub ? <SubRow label="Nearest substation" sub={report.nearestSub} /> : <div className="py-1.5 text-[13px]">No substation found nearby</div>}
                {strongerSub && <SubRow label="Strongest within 5 miles" sub={strongerSub} />}
              </div>

              <Basis answer={answer} mw={mw} />
            </div>
          )}

          {data && !report && (
            <p className="mt-6 text-[12px] leading-snug text-faint">
              Covers the lower 48 states. Spare capacity comes from SCE, Con Edison, National Grid and Rhode Island Energy, which publish
              it. You can also click anywhere on the map.
            </p>
          )}
        </div>
      </section>
    </main>
  );
}
