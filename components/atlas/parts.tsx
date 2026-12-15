"use client";

import { cn } from "@/lib/utils";

// Small building blocks shared by the side panel, the site report and the first run screens.
// Sections are labelled with a hairline rule instead of boxed cards; values that are figures are
// set in the mono face so they line up down a column.

// "2.9 mi", "345 kV", "< 0.1 mi", "$1,306/wk", "6.5¢/kWh" read as figures; "In port area" does not.
export const isFigure = (v: string) => /^[<>~$−-]?\s?\d/.test(v);

export function Heading({ children, right, className }: { children: React.ReactNode; right?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <h3 className="shrink-0 text-[11.5px] font-semibold text-muted-foreground">{children}</h3>
      <span className="h-px min-w-4 flex-1 bg-border" />
      {right}
    </div>
  );
}

export function Fold({
  title,
  aside,
  children,
  open = false,
  className,
}: {
  title: string;
  aside?: React.ReactNode;
  children: React.ReactNode;
  open?: boolean;
  className?: string;
}) {
  return (
    <details className={cn("group border-t", className)} open={open}>
      <summary className="flex cursor-pointer list-none items-baseline gap-2.5 px-5 py-3 text-[12.5px] font-semibold text-muted-foreground select-none hover:text-foreground [&::-webkit-details-marker]:hidden">
        <span className="num w-2.5 text-[13px] leading-none text-faint group-open:hidden">+</span>
        <span className="num hidden w-2.5 text-[13px] leading-none text-faint group-open:inline">−</span>
        <span className="flex-1">{title}</span>
        {aside}
      </summary>
      <div className="px-5 pb-4">{children}</div>
    </details>
  );
}

// One fact: what it is on the left, the figure on the right, the detail underneath.
export function Row({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="flex items-baseline gap-4 border-b border-border/70 py-[7px] last:border-b-0">
      <div className="min-w-0 flex-1">
        <div className="text-[12.5px] text-foreground/90">{label}</div>
        {sub && <div className="mt-0.5 text-[11.5px] leading-snug text-muted-foreground">{sub}</div>}
      </div>
      <div className={cn("max-w-[48%] shrink-0 text-right text-[12.5px]", isFigure(value) ? "num font-medium" : "font-semibold")}>{value}</div>
    </div>
  );
}

// A 0 to 100 reading on a ruled scale, like the dial on a meter laid flat.
export function Meter({ value, color = "var(--primary)", className }: { value: number; color?: string; className?: string }) {
  const v = Math.max(0, Math.min(100, value));
  return (
    <div className={cn("relative h-[9px]", className)} role="img" aria-label={`${Math.round(v)} out of 100`}>
      <span className="absolute inset-x-0 bottom-0 h-px bg-input" />
      {Array.from({ length: 11 }, (_, i) => (
        <span key={i} className="absolute bottom-0 w-px bg-input" style={{ left: `calc(${i * 10}% - ${i === 10 ? 1 : 0}px)`, height: i % 5 === 0 ? 8 : 4 }} />
      ))}
      <span className="absolute bottom-0 left-0 h-[3px] transition-[width] duration-500" style={{ width: `${v}%`, background: color }} />
    </div>
  );
}

// Pick one of a few plain-word options. The chosen one is underlined in Carolina blue.
export function Choice({ value, options, onChange }: { value: string; options: [string, string][]; onChange: (v: string) => void }) {
  return (
    <div role="radiogroup" className="flex flex-wrap gap-x-4 gap-y-1">
      {options.map(([v, l]) => (
        <button
          key={v}
          role="radio"
          aria-checked={value === v}
          onClick={() => onChange(v)}
          className={cn(
            "border-b pb-px text-[12.5px] whitespace-nowrap",
            value === v ? "border-primary font-semibold text-primary" : "border-transparent text-muted-foreground hover:text-foreground",
          )}
        >
          {l}
        </button>
      ))}
    </div>
  );
}

// A map layer you can turn on or off, written out as On or Off instead of a pill switch.
export function Toggle({ label, hint, on, onChange }: { label: string; hint?: string; on: boolean; onChange: (on: boolean) => void }) {
  return (
    <button role="switch" aria-checked={on} onClick={() => onChange(!on)} className="group flex w-full items-baseline gap-3 py-[5px] text-left">
      <span className={cn("min-w-0 flex-1 text-[12.5px]", on ? "text-foreground" : "text-muted-foreground group-hover:text-foreground")}>
        {label}
        {hint && <span className="ml-1.5 text-[11px] text-faint">{hint}</span>}
      </span>
      <span className={cn("num w-7 shrink-0 text-right text-[11px]", on ? "font-medium text-primary" : "text-faint")}>{on ? "On" : "Off"}</span>
    </button>
  );
}
