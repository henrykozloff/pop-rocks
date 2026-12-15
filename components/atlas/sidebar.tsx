"use client";

import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { PLANT_GROUPS, REGIONS, SOURCES, VOLTAGE_TIERS, type Region } from "@/lib/constants";
import { ASSETS, type AssetId } from "@/lib/fit";
import type { LayerState } from "./map-view";
import type { Spot } from "@/lib/spots";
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
  spots: Spot[] | null;
  spotProgress: number | null;
  spotNote: string | null;
  onFindSpots: () => void;
  onOpenSpot: (s: Spot) => void;
};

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
  const asset = ASSETS.find((a) => a.id === p.focus)!;
  const busy = p.spotProgress != null;

  return (
    <aside className="flex w-[300px] shrink-0 flex-col border-r bg-card">
      <ScrollArea className="min-h-0 flex-1">
        <p className="px-5 pt-5 text-[12.5px] leading-[1.5] text-muted-foreground">
          Pick a building and a market to see how much power the grid nearby can deliver. Rule sites in or out in minutes, before paying
          for a utility study.
        </p>
        <section className="px-5 pt-5 pb-5">
          <Heading className="mb-1.5">Building type</Heading>
          <div className="grid">
            {ASSETS.map((a) => {
              const on = p.focus === a.id;
              return (
                <button
                  key={a.id}
                  onClick={() => p.setFocus(a.id)}
                  aria-pressed={on}
                  className={cn(
                    "-mx-5 flex items-baseline gap-3 border-l-2 py-[7px] pr-5 pl-[18px] text-left",
                    on ? "border-primary bg-primary/[0.07] text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
                  )}
                >
                  <span className={cn("text-[13.5px]", on && "font-semibold")}>{a.name}</span>
                  <span className={cn("num ml-auto shrink-0 text-[11px]", on ? "text-muted-foreground" : "text-faint")}>{a.load}</span>
                </button>
              );
            })}
          </div>
          <p className="mt-3 text-[12px] leading-[1.5] text-muted-foreground">
            {asset.atoms}. Needs {asset.needs.charAt(0).toLowerCase() + asset.needs.slice(1)}.
          </p>
        </section>

        <section className="px-5 pb-5">
          <Heading className="mb-1.5">Market</Heading>
          <div className="grid grid-cols-2 gap-x-3">
            {REGIONS.map((r) => (
              <button
                key={r.id}
                onClick={() => p.onRegion(r)}
                title={r.note}
                className={cn(
                  "truncate py-[5px] text-left text-[13px]",
                  p.activeRegion === r.id ? "font-semibold text-primary" : "text-muted-foreground hover:text-foreground",
                )}
              >
                {r.name}
              </button>
            ))}
          </div>
        </section>

        <section className="px-5 pb-5">
          <Button variant="outline" className="w-full" onClick={p.onFindSpots} disabled={busy}>
            {busy ? (
              <>
                Checking the map <span className="num font-normal">{Math.round((p.spotProgress ?? 0) * 100)}%</span>
              </>
            ) : (
              "Find the best spots in view"
            )}
          </Button>
          {p.spotNote && <p className="mt-2.5 text-[12px] leading-snug text-amber">{p.spotNote}</p>}
          {!busy && p.spots && p.spots.length > 0 && (
            <div className="mt-2 grid">
              {p.spots.map((s) => {
                const good = s.level === "good";
                return (
                  <button key={s.n} onClick={() => p.onOpenSpot(s)} className="group flex items-start gap-3 border-b border-border/70 py-2 text-left last:border-b-0">
                    {/* The same diamond the spot wears on the map */}
                    <span className={cn("mt-[5px] size-[7px] shrink-0 rotate-45", good ? "bg-primary" : "bg-amber")} />
                    <span className="min-w-0 flex-1">
                      <span className="flex items-baseline gap-2">
                        <span className="truncate text-[13px] group-hover:text-primary">{s.name}</span>
                        <span className={cn("ml-auto shrink-0 text-[11.5px]", good ? "text-primary" : "text-amber")}>{good ? "Good fit" : "Possible"}</span>
                      </span>
                      <span className="block text-[11.5px] leading-snug text-muted-foreground">{s.reason}</span>
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        <Fold title="Map layers">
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

        <Fold title="Where the data comes from">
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
    </aside>
  );
}
