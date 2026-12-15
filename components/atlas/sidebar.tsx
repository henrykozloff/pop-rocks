"use client";

import { useEffect, useRef } from "react";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { PLANT_GROUPS, REGIONS, SOURCES, VOLTAGE_TIERS, type Region } from "@/lib/constants";
import { BUILDINGS, type AssetId } from "@/lib/fit";
import type { LayerState } from "./map-view";
import type { Spot } from "@/lib/spots";
import { blindTestText, type BlindTest } from "@/lib/model";
import type { RankedSite } from "@/lib/sitelist";
import type { SiteList } from "./site-atlas";
import { cn } from "@/lib/utils";
import { Choice, Fold, Heading, Toggle } from "./parts";

type Props = {
  focus: AssetId;
  setFocus: (a: AssetId) => void;
  layers: LayerState;
  setLayers: (l: LayerState) => void;
  minKv: number;
  setMinKv: (v: number) => void;
  fuels: string[];
  setFuels: (f: string[]) => void;
  minMw: number;
  setMinMw: (v: number) => void;
  activeRegion: string | null;
  onRegion: (r: Region) => void;
  built: string;
  counts: Record<string, number> | null;
  aiName: string | null | undefined;
  onSetupAI: () => void;
  onHide: () => void;
  site: { lon: number; lat: number } | null;
  spots: Spot[] | null;
  spotProgress: number | null;
  spotNote: string | null;
  onFindSpots: () => void;
  onOpenSpot: (s: Spot) => void;
  blind: BlindTest | null;
  ranked: RankedSite[] | null;
  siteList: SiteList | null;
  listBusy: string | null;
  listNote: string | null;
  onListFile: (f: File) => void;
  onSampleList: () => void;
  onExportList: () => void;
  onClearList: () => void;
  onOpenRanked: (r: RankedSite) => void;
  onExportSpots: () => void;
};

const MODEL_NAMES: Record<string, string> = { "data center": "data center model", warehouse: "warehouse and depot model", factory: "factory model" };

// Typical load of each building type in MW, drawn on a log scale from 0.5 to 200 MW so the
// small and big buildings both read. Heavy plants have no top end, so their bar runs off the right.
const LOAD: Partial<Record<AssetId, [number, number]>> = { warehouse: [1, 5], fleet: [2, 10], factory: [10, 50], heavy: [50, 200] };
const at = (mw: number) => ((Math.log10(mw) - Math.log10(0.5)) / (Math.log10(200) - Math.log10(0.5))) * 100;

// One row, one control. Each map layer has exactly one place to change it.
function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1.5">
      <div className="text-[12.5px] text-foreground">{label}</div>
      {children}
    </div>
  );
}

export function Sidebar(p: Props) {
  const lineValue = !p.layers.lines ? "off" : String(p.minKv);
  const setLines = (v: string) => {
    if (v === "off") return p.setLayers({ ...p.layers, lines: false });
    p.setLayers({ ...p.layers, lines: true });
    p.setMinKv(Number(v));
  };
  const plantValue = !p.layers.plants ? "off" : String(p.minMw);
  const setPlants = (v: string) => {
    if (v === "off") return p.setLayers({ ...p.layers, plants: false });
    p.setLayers({ ...p.layers, plants: true });
    p.setMinMw(Number(v));
  };
  const groupOn = (fuels: readonly string[]) => fuels.every((f) => p.fuels.includes(f));
  const toggleGroup = (fuels: readonly string[]) =>
    p.setFuels(groupOn(fuels) ? p.fuels.filter((f) => !fuels.includes(f)) : [...new Set([...p.fuels, ...fuels])]);
  const switches: { key: keyof LayerState; label: string; hint?: string }[] = [
    { key: "hotspots", label: "Glow where the grid fits" },
    { key: "substations", label: "Substations", hint: "zoom in" },
    { key: "capacity", label: "Spare capacity where published", hint: "zoom in" },
    { key: "zoning", label: "Industrial zoning", hint: "zoom in to a city" },
    { key: "flood", label: "FEMA flood zones", hint: "zoom in to a city" },
    { key: "rail", label: "Freight rail and rail to truck terminals" },
    { key: "brownfields", label: "EPA brownfields", hint: "zoom in" },
    { key: "parcels", label: "Industrial parcels, NJ and Pittsburgh", hint: "zoom in" },
    { key: "gas", label: "Natural gas pipelines" },
    { key: "utilities", label: "Utility service areas" },
    { key: "highways", label: "Interstates and freeways" },
    { key: "urban", label: "Built up areas" },
    { key: "counties", label: "County lines" },
  ];
  const layersOn = Object.values(p.layers).filter(Boolean).length;
  const asset = BUILDINGS.find((a) => a.id === p.focus) ?? BUILDINGS[0];
  const busy = p.spotProgress != null;
  const isOpen = (s: { lon: number; lat: number }) => p.site?.lon === s.lon && p.site?.lat === s.lat;
  const fileInput = useRef<HTMLInputElement>(null);
  const listing = p.listBusy != null;
  // Bring a freshly ranked list into view
  const listTop = useRef<HTMLDivElement>(null);
  const listFile = p.ranked ? p.siteList?.file : null;
  useEffect(() => {
    if (listFile) listTop.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [listFile]);
  const spotsTop = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (p.spots?.length) spotsTop.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [p.spots]);

  return (
    <aside className="absolute top-3 bottom-3 left-3 z-20 flex w-[340px] flex-col overflow-hidden rounded-2xl border bg-card/[0.86] shadow-[0_14px_40px_rgb(0_0_0/0.45)] backdrop-blur-xl animate-in fade-in-0 slide-in-from-left-2 duration-200">
      {/* Room for the Mac window buttons, which also drags the window */}
      <div className="traffic-space app-drag" />
      <div className="app-drag flex items-center gap-3 px-5 pt-4 pb-3">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="logo.png" alt="" className="size-8 rounded-[9px]" />
        <div className="min-w-0 flex-1 leading-none">
          <div className="text-[15px] font-semibold tracking-[-0.01em]">Pop Rocks</div>
          <div className="mt-[4px] text-[11px] text-muted-foreground">Grid and land for Atoms sites</div>
        </div>
        <button onClick={p.onHide} className="text-[12px] text-muted-foreground hover:text-foreground">
          Hide
        </button>
      </div>

      <ScrollArea className="min-h-0 flex-1">
        <p className="px-5 pt-1 text-[12.5px] leading-[1.55] text-muted-foreground">
          Pick a building and a market to see how much power the grid nearby can deliver. Rule sites in or out in minutes, before paying
          for a utility study.
        </p>

        <section className="px-5 pt-5">
          <Heading right="Load, MW" className="mb-1.5">
            What you&apos;re building
          </Heading>
          <div className="-mx-2.5 grid">
            {BUILDINGS.map((a) => {
              const on = p.focus === a.id;
              const [lo, hi] = LOAD[a.id] ?? [0.5, 1];
              return (
                <button
                  key={a.id}
                  onClick={() => p.setFocus(a.id)}
                  aria-pressed={on}
                  className={cn(
                    "flex items-center gap-3 rounded-lg px-2.5 py-[9px] text-left",
                    on ? "bg-primary/[0.14]" : "hover:bg-secondary/70",
                  )}
                >
                  <span className={cn("w-[86px] shrink-0 text-[13px]", on ? "font-semibold text-primary" : "text-foreground")}>{a.name}</span>
                  <span className="relative h-1 flex-1 rounded-full bg-border">
                    <span
                      className={cn("absolute inset-y-0 rounded-full", on ? "bg-primary" : "bg-faint")}
                      style={{ left: `${at(lo)}%`, width: `${at(hi) - at(lo)}%` }}
                    />
                  </span>
                  <span className={cn("num w-[78px] shrink-0 text-right text-[11px]", on ? "text-foreground/85" : "text-faint")}>{a.load}</span>
                </button>
              );
            })}
          </div>
          <div className="flex gap-3 text-[10px] text-faint">
            <span className="w-[86px] shrink-0" />
            <span className="num relative h-3.5 flex-1">
              {[1, 10, 100].map((mw) => (
                <span key={mw} className="absolute -translate-x-1/2" style={{ left: `${at(mw)}%` }}>
                  {mw}
                </span>
              ))}
            </span>
            <span className="w-[78px] shrink-0" />
          </div>
          <p className="mt-2 text-[12px] leading-[1.5] text-muted-foreground">
            {asset.atoms}. Needs {asset.needs.charAt(0).toLowerCase() + asset.needs.slice(1)}.
          </p>
          {p.blind && (
            <p className="mt-2 text-[12px] leading-[1.5] text-muted-foreground">
              <span className="text-foreground">Blind tested.</span> The {MODEL_NAMES[p.blind.kind] ?? "site model"} was hidden from one region
              at a time: {blindTestText(p.blind)}.
            </p>
          )}
        </section>

        <section className="px-5 pt-6">
          <Heading className="mb-1.5">Market</Heading>
          <div className="-mx-2.5 grid grid-cols-2 gap-x-1.5 gap-y-0.5">
            {REGIONS.map((r) => (
              <button
                key={r.id}
                onClick={() => p.onRegion(r)}
                title={r.note}
                className={cn(
                  "truncate rounded-lg px-2.5 py-[7px] text-left text-[13px]",
                  p.activeRegion === r.id ? "bg-primary/[0.14] font-semibold text-foreground" : "text-muted-foreground hover:bg-secondary/70 hover:text-foreground",
                )}
              >
                {r.name}
              </button>
            ))}
          </div>
        </section>

        <section className="px-5 pt-6 pb-5">
          <Button className="h-10 w-full rounded-[10px] text-[13px]" onClick={p.onFindSpots} disabled={busy}>
            {busy ? (
              <>
                Checking the map <span className="num font-normal">{Math.round((p.spotProgress ?? 0) * 100)}%</span>
              </>
            ) : (
              "Find the best spots in view"
            )}
          </Button>
          <Button variant="secondary" className="mt-2 h-10 w-full rounded-[10px] text-[13px]" onClick={() => fileInput.current?.click()} disabled={listing || !p.counts}>
            {p.listBusy ?? "Rank your own sites from a CSV"}
          </Button>
          <input
            ref={fileInput}
            type="file"
            accept=".csv,.tsv,.txt,text/csv"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) p.onListFile(f);
              e.target.value = "";
            }}
          />
          <p className="mt-2 text-[11.5px] leading-snug text-faint">
            Addresses or lat and lon, one site per row. You can also drop the file on the map, or{" "}
            <button onClick={p.onSampleList} disabled={listing || !p.counts} className="underline underline-offset-2 hover:text-foreground">
              try a sample list
            </button>
            .
          </p>
          {p.spotNote && <p className="mt-2.5 text-[12px] leading-snug text-amber">{p.spotNote}</p>}
          {p.listNote && <p className="mt-2.5 text-[12px] leading-snug text-amber">{p.listNote}</p>}
          {/* While a new building re-ranks the list, the old order stays up */}
          {p.ranked && p.siteList && (
            <div ref={listTop} className="mt-5 scroll-mt-3">
              <Heading right={p.siteList.file} className="mb-1">
                Your sites, ranked for a {asset.name.toLowerCase()}
              </Heading>
              <div className="-mx-2.5 grid">
                {p.ranked.map((s) => {
                  const color = s.blocked ? "text-coral" : s.level === "good" ? "text-primary" : s.level === "maybe" ? "text-amber" : "text-faint";
                  const fit = s.blocked ? "Zoned against it" : s.level === "good" ? "Good fit" : s.level === "maybe" ? "Possible" : "Unlikely";
                  return (
                    <button
                      key={s.input.row}
                      onClick={() => p.onOpenRanked(s)}
                      className={cn("group flex items-start gap-3 rounded-lg px-2.5 py-2 text-left", isOpen(s) ? "bg-primary/[0.14]" : "hover:bg-secondary/70")}
                    >
                      <span className="num w-4 shrink-0 pt-[3px] text-[11px] text-faint">{String(s.n).padStart(2, "0")}</span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[13px] group-hover:text-foreground">{s.name}</span>
                        <span className="block text-[11.5px] leading-snug text-muted-foreground">
                          <span className={color}>{fit}.</span> {s.reason}
                        </span>
                        {s.facts && <span className="block text-[11px] leading-snug text-faint">{s.facts}</span>}
                      </span>
                      <span className={cn("num shrink-0 pt-px text-right text-[14px] font-semibold", color)} title={s.pct != null ? `The site model rates it ${s.pct} of 100` : undefined}>
                        {s.pct ?? ""}
                      </span>
                    </button>
                  );
                })}
              </div>
              {p.siteList.unplaced.length > 0 && (
                <div className="mt-2 grid gap-0.5 text-[11px] leading-snug text-faint">
                  {p.siteList.unplaced.map((u) => (
                    <div key={u.input.row}>
                      Row {u.input.row}, {u.input.name}: {u.why.toLowerCase()}
                    </div>
                  ))}
                </div>
              )}
              <div className="mt-3 flex gap-5 text-[12.5px]">
                <button onClick={p.onExportList} className="font-semibold text-primary hover:underline underline-offset-2">
                  Export ranked CSV
                </button>
                <button onClick={p.onClearList} className="text-muted-foreground hover:text-foreground">
                  Clear
                </button>
              </div>
              <p className="mt-1.5 text-[10.5px] leading-snug text-faint">
                Ranked by fit for a {asset.name.toLowerCase()}, then the site model, then the power score. Sites zoned against it go last.
                The CSV names the source and date of every column.
              </p>
            </div>
          )}
          {!busy && p.spots && p.spots.length > 0 && (
            <div ref={spotsTop} className="mt-5 scroll-mt-3">
              <Heading right={`Top ${p.spots.length} in view`} className="mb-1">
                Best spots for a {asset.name.toLowerCase()}
              </Heading>
              <div className="-mx-2.5 grid">
                {p.spots.map((s) => {
                  const good = s.level === "good";
                  return (
                    <button
                      key={s.n}
                      onClick={() => p.onOpenSpot(s)}
                      className={cn("group flex items-center gap-3 rounded-lg px-2.5 py-2 text-left", isOpen(s) ? "bg-primary/[0.14]" : "hover:bg-secondary/70")}
                    >
                      {/* The same number the spot wears on the map */}
                      <span className="num w-4 shrink-0 text-[11px] text-faint">{String(s.n).padStart(2, "0")}</span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[13px] group-hover:text-foreground">{s.name}</span>
                        <span className="block text-[11.5px] leading-snug text-muted-foreground">{s.reason}</span>
                        {s.facts && <span className="block text-[11px] leading-snug text-faint">{s.facts}</span>}
                      </span>
                      <span
                        className={cn("num shrink-0 text-right", s.pct != null ? "text-[14px] font-semibold" : "text-[11.5px]", good ? "text-primary" : "text-amber")}
                        title={s.pct != null ? `${good ? "Good fit" : "Possible"}. The site model rates it ${s.pct} of 100` : undefined}
                      >
                        {s.pct ?? (good ? "Good fit" : "Possible")}
                      </span>
                    </button>
                  );
                })}
              </div>
              <div className="mt-3 flex gap-5 text-[12.5px]">
                <button onClick={p.onExportSpots} className="font-semibold text-primary underline-offset-2 hover:underline">
                  Export ranked CSV
                </button>
              </div>
              <p className="mt-1.5 text-[10.5px] leading-snug text-faint">
                The top {p.spots.length} of {asset.name.toLowerCase()} sites the grid in view can likely carry, spread apart, with spots zoned
                against it left out. Spare capacity shows where the utility publishes it.
              </p>
            </div>
          )}
        </section>

        <Fold title="Map layers" aside={<span className="num text-[11.5px] font-normal text-faint">{layersOn} on</span>}>
          <div className="grid gap-4">
            <Row label="Transmission lines">
              <Choice
                value={lineValue}
                onChange={setLines}
                options={[
                  ["off", "Off"],
                  [String(VOLTAGE_TIERS[0].min), "345 kV+"],
                  [String(VOLTAGE_TIERS[1].min), "115 kV+"],
                  ["-1", "All"],
                ]}
              />
            </Row>
            <Row label="Power plants">
              <Choice
                value={plantValue}
                onChange={setPlants}
                options={[
                  ["off", "Off"],
                  ["1000", "1 GW+"],
                  ["300", "0.3 GW+"],
                  ["0", "All"],
                ]}
              />
              {p.layers.plants && (
                <div className="mt-1.5 grid grid-cols-2 gap-x-3 gap-y-1">
                  {PLANT_GROUPS.map((g) => {
                    const on = groupOn(g.fuels);
                    return (
                      <button
                        key={g.id}
                        onClick={() => toggleGroup(g.fuels)}
                        aria-pressed={on}
                        className={cn("flex items-baseline gap-2 text-left text-[12px] leading-snug", on ? "text-foreground" : "text-faint line-through decoration-faint/60")}
                      >
                        <span className="size-2 shrink-0 translate-y-[-1px] rounded-full" style={{ background: on ? g.color : "var(--input)" }} />
                        {g.name}
                      </button>
                    );
                  })}
                </div>
              )}
            </Row>
            <div className="grid border-t pt-2">
              {switches.map(({ key, label, hint }) => (
                <Toggle key={key} label={label} hint={hint} on={p.layers[key]} onChange={(v) => p.setLayers({ ...p.layers, [key]: v })} />
              ))}
            </div>
          </div>
        </Fold>

        <Fold title="Where the data comes from" aside={p.built ? <span className="num text-[11.5px] font-normal text-faint">{p.built}</span> : undefined}>
          <div className="grid gap-3">
            {SOURCES.map((s) => (
              <a key={s.layer} href={s.url} target="_blank" rel="noreferrer" className="group/s block">
                <span className="block text-[12.5px] font-semibold group-hover/s:text-primary">{s.layer}</span>
                <span className="block text-[11.5px] leading-snug text-muted-foreground">
                  {s.name}. {s.detail}
                </span>
              </a>
            ))}
            <p className="text-[11px] text-faint">
              Covers the lower 48 states. Data package built <span className="num">{p.built}</span>.
            </p>
          </div>
        </Fold>
      </ScrollArea>

      <footer className="border-t px-5 py-3 text-[10.5px] leading-[1.6] text-faint">
        <div>
          {p.counts ? "Runs offline. " : "Loading the grid. "}
          <button onClick={p.onSetupAI} className="hover:text-foreground" title="Set up the local AI">
            {p.aiName === undefined ? (
              "Local AI"
            ) : p.aiName ? (
              <>
                Local AI ready: <span className="text-muted-foreground">{p.aiName.replace(/^hf\.co\/[^/]+\//, "")}</span>
              </>
            ) : (
              <span className="text-amber">Local AI not set up</span>
            )}
          </button>
        </div>
        {p.counts && (
          <div className="num">
            {p.counts.lines.toLocaleString()} lines, {p.counts.substations.toLocaleString()} substations, {p.counts.plants.toLocaleString()} plants
          </div>
        )}
      </footer>
    </aside>
  );
}
