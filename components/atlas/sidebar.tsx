"use client";

import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { ScrollArea } from "@/components/ui/scroll-area";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { PLANT_GROUPS, REGIONS, SOURCES, VOLTAGE_TIERS, type Region } from "@/lib/constants";
import { ASSETS, type AssetId } from "@/lib/fit";
import type { LayerState } from "./map-view";
import type { Spot } from "@/lib/spots";
import { cn } from "@/lib/utils";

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

function Heading({ children }: { children: React.ReactNode }) {
  return <h3 className="mb-2 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">{children}</h3>;
}

function Fold({ title, children, open = false }: { title: string; children: React.ReactNode; open?: boolean }) {
  return (
    <details className="group border-t" open={open}>
      <summary className="flex cursor-pointer list-none items-center justify-between px-5 py-3 text-[12px] font-medium text-muted-foreground hover:text-foreground [&::-webkit-details-marker]:hidden">
        {title}
        <span className="text-[14px] leading-none group-open:hidden">+</span>
        <span className="hidden text-[14px] leading-none group-open:inline">−</span>
      </summary>
      {children}
    </details>
  );
}

// One row, one control. Each map layer has exactly one place to change it.
function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1.5">
      <div className="px-1 text-[12.5px]">{label}</div>
      {children}
    </div>
  );
}

function Choice({ value, options, onChange }: { value: string; options: [string, string][]; onChange: (v: string) => void }) {
  return (
    <ToggleGroup type="single" value={value} onValueChange={(v) => v && onChange(v)} className="w-full">
      {options.map(([v, l]) => (
        <ToggleGroupItem key={v} value={v} className="flex-1 whitespace-nowrap px-1 text-[11.5px]">
          {l}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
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
  const switches: { key: keyof LayerState; label: string }[] = [
    { key: "hotspots", label: "Glow where the grid fits" },
    { key: "substations", label: "Substations (zoom in to see them)" },
    { key: "capacity", label: "Spare capacity where published (zoom in)" },
    { key: "zoning", label: "Industrial zoning (zoom in to a city)" },
    { key: "flood", label: "FEMA flood zones (zoom in to a city)" },
    { key: "rail", label: "Freight rail and rail to truck terminals" },
    { key: "brownfields", label: "EPA brownfields (zoom in)" },
    { key: "parcels", label: "Industrial parcels, NJ and Pittsburgh (zoom in)" },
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
        <p className="px-5 pt-5 text-[12px] leading-snug text-muted-foreground">
          Pick a building and a market to see how much power the grid nearby can deliver. Rule sites in or out in minutes, before paying
          for a utility study.
        </p>
        <section className="px-5 pt-4 pb-5">
          <Heading>Building type</Heading>
          <div className="grid">
            {ASSETS.map((a) => {
              const on = p.focus === a.id;
              return (
                <button
                  key={a.id}
                  onClick={() => p.setFocus(a.id)}
                  className={cn(
                    "-ml-3 flex items-baseline justify-between gap-3 border-l-2 py-1.5 pl-3 text-left",
                    on ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
                  )}
                >
                  <span className={cn("text-[13px]", on && "font-medium")}>{a.name}</span>
                  <span className="shrink-0 text-[11px] text-muted-foreground">{a.load}</span>
                </button>
              );
            })}
          </div>
          <p className="mt-3 text-[11.5px] leading-snug text-muted-foreground">
            {asset.atoms}. Needs {asset.needs.charAt(0).toLowerCase() + asset.needs.slice(1)}.
          </p>
        </section>

        <section className="border-t px-5 pt-5 pb-5">
          <Heading>Market</Heading>
          <div className="grid grid-cols-2 gap-x-3">
            {REGIONS.map((r) => (
              <button
                key={r.id}
                onClick={() => p.onRegion(r)}
                title={r.note}
                className={cn("truncate py-1 text-left text-[12.5px]", p.activeRegion === r.id ? "font-medium text-primary" : "text-muted-foreground hover:text-foreground")}
              >
                {r.name}
              </button>
            ))}
          </div>
        </section>

        <section className="border-t px-5 pt-5 pb-5">
          <Button variant="outline" className="w-full" onClick={p.onFindSpots} disabled={busy}>
            {busy ? `Checking the map ${Math.round((p.spotProgress ?? 0) * 100)}%` : `Find the best spots in view`}
          </Button>
          {p.spotNote && <p className="mt-2 text-[11.5px] leading-snug text-[#ffc93d]">{p.spotNote}</p>}
          {!busy && p.spots && p.spots.length > 0 && (
            <div className="mt-3 grid">
              {p.spots.map((s) => (
                <button key={s.n} onClick={() => p.onOpenSpot(s)} className="py-1.5 text-left hover:text-primary">
                  <span className="flex items-baseline gap-2">
                    <span className="truncate text-[12.5px]">{s.name}</span>
                    <span className="ml-auto shrink-0 text-[11px]" style={{ color: s.level === "good" ? "#4b9cd3" : "#ffc93d" }}>
                      {s.level === "good" ? "Good fit" : "Possible"}
                    </span>
                  </span>
                  <span className="block text-[11px] leading-snug text-muted-foreground">{s.reason}</span>
                </button>
              ))}
            </div>
          )}
        </section>

        <Fold title="Map layers">
          <div className="grid gap-4 px-4 pb-5">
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
                <div className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1 px-1">
                  {PLANT_GROUPS.map((g) => {
                    const on = groupOn(g.fuels);
                    return (
                      <button
                        key={g.id}
                        onClick={() => toggleGroup(g.fuels)}
                        className={cn("flex items-center gap-1.5 text-left text-[11.5px]", on ? "text-foreground" : "text-muted-foreground opacity-50")}
                      >
                        <span className="size-2 rounded-full" style={{ background: g.color }} />
                        {g.name}
                      </button>
                    );
                  })}
                </div>
              )}
            </Row>
            <div className="grid gap-2.5 pt-1">
              {switches.map(({ key, label }) => (
                <label key={key} className="flex cursor-pointer items-center gap-3 px-1">
                  <span className="min-w-0 flex-1 text-[12.5px]">{label}</span>
                  <Switch checked={p.layers[key]} onCheckedChange={(v) => p.setLayers({ ...p.layers, [key]: v })} />
                </label>
              ))}
            </div>
          </div>
        </Fold>

        <Fold title="Where the data comes from">
          <div className="grid gap-3 px-5 pb-5">
            {SOURCES.map((s) => (
              <a key={s.layer} href={s.url} target="_blank" rel="noreferrer" className="group/s block">
                <span className="block text-[12px] font-medium group-hover/s:text-primary">{s.layer}</span>
                <span className="block text-[11px] leading-snug text-muted-foreground">
                  {s.name}. {s.detail}
                </span>
              </a>
            ))}
            <p className="text-[10.5px] text-muted-foreground">Covers the lower 48 states. Data package built {p.built}.</p>
          </div>
        </Fold>
      </ScrollArea>
    </aside>
  );
}
