"use client";

import { LAYERS, type LayerSwitches } from "@/components/map/layers";
import { SOURCES } from "@/lib/constants";
import { cn } from "@/lib/utils";
import { Fold, Note } from "./parts";

type Look = (typeof LAYERS)[number]["swatches"][number];

export function Swatch({ shape, color }: Pick<Look, "shape" | "color">) {
  if (shape === "line") return <span className="inline-block h-[3px] w-4 shrink-0 rounded-full" style={{ background: color }} />;
  if (shape === "dash") return <span className="inline-block w-4 shrink-0 border-t-2 border-dashed" style={{ borderColor: color }} />;
  if (shape === "ring") return <span className="inline-block size-[11px] shrink-0 rounded-full border-2" style={{ borderColor: color }} />;
  if (shape === "patch") return <span className="inline-block size-3 shrink-0 rounded-[3px] border" style={{ borderColor: color, background: `${color}40` }} />;
  return <span className="inline-block size-[9px] shrink-0 rounded-full" style={{ background: color }} />;
}

export function Layers({ on, onChange }: { on: LayerSwitches; onChange: (l: LayerSwitches) => void }) {
  return (
    <Fold title="Map layers" aside={`${Object.values(on).filter(Boolean).length} on`}>
      <div className="-mx-2.5">
        {LAYERS.map((l) => (
          <button
            key={l.id}
            role="switch"
            aria-checked={on[l.id]}
            onClick={() => onChange({ ...on, [l.id]: !on[l.id] })}
            className="flex w-full items-start gap-3 rounded-lg px-2.5 py-2 text-left hover:bg-secondary/80"
          >
            <span className="min-w-0 flex-1">
              <span className={cn("block text-[13.5px]", !on[l.id] && "text-muted-foreground")}>{l.name}</span>
              {l.hint && <span className="block text-[11.5px] leading-snug text-faint">{l.hint}</span>}
            </span>
            <span className={cn("shrink-0 text-[12.5px]", on[l.id] ? "font-semibold text-primary" : "text-faint")}>{on[l.id] ? "On" : "Off"}</span>
          </button>
        ))}
      </div>
    </Fold>
  );
}

// What the colors mean, along the bottom of the map, for the layers that are on
export function MapKey({ on }: { on: LayerSwitches }) {
  const items = LAYERS.filter((l) => on[l.id] && l.id !== "highways" && l.id !== "counties").flatMap((l) => l.swatches as readonly Look[]);
  if (!items.length) return null;
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 rounded-xl border bg-card/[0.88] px-3.5 py-2 text-[11.5px] text-muted-foreground backdrop-blur-xl">
      {items.map((s) => (
        <span key={s.color + s.name} className="flex items-center gap-2 whitespace-nowrap">
          <Swatch {...s} />
          {s.name}
        </span>
      ))}
    </div>
  );
}

export function DataSources({ built }: { built: string }) {
  return (
    <Fold title="Where the data comes from">
      <div className="grid gap-3">
        {SOURCES.map((s) => (
          <a key={s.layer} href={s.url} target="_blank" rel="noreferrer" className="group/s block">
            <span className="block text-[13px] font-semibold group-hover/s:text-primary">{s.layer}</span>
            <span className="block text-[11.5px] leading-snug text-muted-foreground">
              {s.name}. {s.detail}
            </span>
          </a>
        ))}
        <Note>Covers the lower 48 states. Data package built {built}.</Note>
      </div>
    </Fold>
  );
}
