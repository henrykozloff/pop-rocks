"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { Place } from "@/lib/data";
import { cn } from "@/lib/utils";
import { geocode, looksLikeAddress } from "@/lib/geocode";

export type SearchResult = { label: string; sub: string; lon: number; lat: number; kind: "city" | "county" | "coords" | "address" | "lookup" };
type Result = SearchResult;

export function SearchBox({ places, onSelect }: { places: Place[]; onSelect: (r: Result) => void }) {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [status, setStatus] = useState<{ text: string; busy?: boolean } | null>(null);
  const [hits, setHits] = useState<Result[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);

  const results = useMemo<Result[]>(() => {
    const t = q.trim().toLowerCase();
    if (!t) return [];
    const m = t.match(/^(-?\d+(?:\.\d+)?)[,\s]+(-?\d+(?:\.\d+)?)$/);
    if (m) {
      const lat = Number(m[1]), lon = Number(m[2]);
      if (Math.abs(lat) <= 90 && Math.abs(lon) <= 180) return [{ label: `${lat.toFixed(4)}, ${lon.toFixed(4)}`, sub: "Coordinates", lon, lat, kind: "coords" }];
    }
    const lookup: Result[] = looksLikeAddress(q) ? [{ label: `Look up "${q.trim()}"`, sub: "Street address", lon: 0, lat: 0, kind: "lookup" }] : [];
    const starts = places.filter((p) => p.name.toLowerCase().startsWith(t));
    const has = places.filter((p) => !p.name.toLowerCase().startsWith(t) && p.name.toLowerCase().includes(t));
    return [...hits, ...lookup, ...[...starts, ...has].slice(0, 8).map((p): Result => ({
      label: p.name,
      sub: p.kind === "city" ? `City, ${p.state}${p.pop ? ` · ${p.pop.toLocaleString()} people` : ""}` : `County, ${p.state}`,
      lon: p.lon,
      lat: p.lat,
      kind: p.kind,
    }))];
  }, [q, places, hits]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && document.activeElement?.tagName !== "INPUT")) {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  async function lookUp() {
    setStatus({ text: "Looking up the address", busy: true });
    try {
      const found = await geocode(q);
      if (!found.length) {
        setStatus({ text: "No match. Try adding the city and state, like 123 Main St, Dallas, TX." });
        return;
      }
      setStatus(null);
      if (found.length === 1) return pick({ ...found[0], sub: "Address", kind: "address" });
      setHits(found.map((h) => ({ ...h, sub: "Address", kind: "address" })));
      setActive(0);
      setOpen(true);
      inputRef.current?.focus();
    } catch (e) {
      setStatus({ text: (e as Error).message });
    }
  }

  const pick = (r: Result) => {
    if (r.kind === "lookup") return void lookUp();
    onSelect(r);
    setHits([]);
    setQ(r.label);
    setOpen(false);
    inputRef.current?.blur();
  };

  return (
    <div className="relative w-[420px] max-w-full">
      <div className="flex h-8 items-center gap-2 rounded-[3px] border border-input bg-background px-2.5 focus-within:border-primary">
        <input
          ref={inputRef}
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setHits([]);
            setStatus(null);
            setOpen(true);
            setActive(0);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() =>
            setTimeout(() => {
              setOpen(false);
              setStatus((st) => (st?.busy ? st : null));
            }, 120)
          }
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") setActive((a) => Math.min(a + 1, results.length - 1));
            else if (e.key === "ArrowUp") setActive((a) => Math.max(a - 1, 0));
            else if (e.key === "Enter" && results[active]) pick(results[active]);
            else if (e.key === "Escape") inputRef.current?.blur();
          }}
          placeholder="Search an address, city or county"
          className="h-full flex-1 bg-transparent text-[13px] outline-none placeholder:text-faint focus-visible:outline-none"
        />
        <span className="num text-[10.5px] text-faint">⌘K</span>
      </div>
      {status && (
        <div className={cn("absolute top-10 z-50 w-full rounded-[3px] border border-input bg-popover px-3 py-2 text-[12.5px] shadow-[0_12px_28px_-14px_rgb(0_0_0/0.9)]", status.busy ? "text-muted-foreground" : "text-amber")}>
          {status.text}
        </div>
      )}
      {!status && open && results.length > 0 && (
        <div className="absolute top-10 z-50 w-full overflow-hidden rounded-[3px] border border-input bg-popover py-1 shadow-[0_12px_28px_-14px_rgb(0_0_0/0.9)] animate-in fade-in-0">
          {results.map((r, i) => {
            return (
              <button
                key={r.label + r.sub}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => pick(r)}
                onMouseEnter={() => setActive(i)}
                className={cn("flex w-full items-baseline gap-2.5 border-l-2 px-2.5 py-1.5 text-left", i === active ? "border-primary bg-primary/[0.07]" : "border-transparent")}
              >
                <span className="text-[13px]">{r.label}</span>
                <span className="ml-auto text-[11.5px] text-muted-foreground">{r.sub}</span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
