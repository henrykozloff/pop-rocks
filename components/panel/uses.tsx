"use client";

import { useState } from "react";
import { LEVEL_TEXT, type Level } from "@/lib/answer";
import { countFor, fmtNeed, mwFor, useOf, USES, type Need, type UseId } from "@/lib/uses";
import { cn } from "@/lib/utils";
import { LinkOut } from "./parts";

export const LEVEL_CLS: Record<Level, string> = { yes: "text-primary", maybe: "text-amber", no: "text-coral" };

// How big each use is right now. The count is kept as typed, so 1,234 homes stays 1,234.
export type Sizes = Record<UseId, { mw: number; count: number }>;
export const START_SIZES = Object.fromEntries(USES.map((u) => [u.id, { mw: u.startMw, count: u.unit?.start ?? u.startMw }])) as Sizes;

// The six things people want to power. Before a site is picked each one shows a typical size, and
// after that its own answer, so one click on the map answers all six.
export function Uses({ need, sizes, levels, onPick }: { need: Need; sizes: Sizes; levels: Record<UseId, Level> | null; onPick: (id: UseId) => void }) {
  return (
    <div role="radiogroup" aria-label="What you want to power" className="grid grid-cols-3 gap-1.5 print:hidden">
      {USES.map((u) => {
        const on = u.id === need.use;
        const level = levels?.[u.id];
        return (
          <button
            key={u.id}
            role="radio"
            aria-checked={on}
            onClick={() => onPick(u.id)}
            className={cn("rounded-xl border px-3 py-2.5 text-left", on ? "border-primary bg-primary/[0.2]" : "border-transparent bg-secondary/60 hover:bg-secondary")}
          >
            <span className="block text-[13.5px] font-semibold">{u.name}</span>
            <span className={cn("num mt-0.5 block text-[12px]", level ? cn("font-medium", LEVEL_CLS[level]) : "text-muted-foreground")}>{level ? LEVEL_TEXT[level] : fmtNeed(sizes[u.id].mw)}</span>
          </button>
        );
      })}
    </div>
  );
}

// A number you can type in. It keeps what you typed until you leave it, so "1." and "" are fine on the way.
function NumberField({ value, label, onChange }: { value: number; label: string; onChange: (n: number) => void }) {
  const [draft, setDraft] = useState<string | null>(null);
  const shown = draft ?? value.toLocaleString("en-US", { maximumFractionDigits: 2 });
  return (
    <input
      aria-label={label}
      inputMode="decimal"
      value={shown}
      style={{ width: `calc(${Math.max(2, shown.length)}ch + 22px)` }}
      onFocus={(e) => e.target.select()}
      onChange={(e) => {
        const t = e.target.value.replace(/[^\d.,]/g, "");
        setDraft(t);
        const n = Number(t.replace(/,/g, ""));
        if (n > 0) onChange(n);
      }}
      onBlur={() => setDraft(null)}
      onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
      className="num h-8 rounded-lg border border-input bg-secondary/70 px-2.5 text-[14px] font-semibold outline-none focus:border-primary"
    />
  );
}

// "60 electric trucks need about 6 MW". Change either number and the other follows.
export function Size({ use: id, size, onChange }: { use: UseId; size: Sizes[UseId]; onChange: (s: Sizes[UseId]) => void }) {
  const [why, setWhy] = useState(false);
  const use = useOf(id);
  return (
    <div className="mt-3 print:hidden">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5 text-[13.5px]">
        {use.unit ? (
          <>
            <NumberField label={`Number of ${use.unit.many}`} value={size.count} onChange={(count) => onChange({ mw: mwFor(use, count), count })} />
            <span>{use.unit.many}, about</span>
          </>
        ) : (
          <span>It needs</span>
        )}
        <NumberField label="Megawatts" value={size.mw} onChange={(mw) => onChange({ mw, count: countFor(use, mw) })} />
        <span>MW</span>
        <button onClick={() => setWhy(!why)} aria-expanded={why} className="ml-auto text-[12px] text-muted-foreground hover:text-foreground">
          {why ? "Hide" : "Why?"}
        </button>
      </div>
      {why && (
        <p className="mt-2 text-[12px] leading-snug text-muted-foreground">
          {use.how}.{use.source && <> Source: <LinkOut href={use.source.url}>{use.source.short}</LinkOut>.</>} Type your own MW if you know it.
        </p>
      )}
    </div>
  );
}
