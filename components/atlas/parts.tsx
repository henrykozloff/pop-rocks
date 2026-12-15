"use client";

import { cn } from "@/lib/utils";

// Small building blocks for the side panel and the site report. Sections are labelled with a
// small heading and an optional note on the right, instead of boxed cards.

export function Heading({ children, right, className }: { children: React.ReactNode; right?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex items-baseline gap-2.5", className)}>
      <h3 className="min-w-0 flex-1 truncate text-[11.5px] font-semibold text-muted-foreground">{children}</h3>
      {right && <span className="shrink-0 text-[11px] text-faint">{right}</span>}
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
