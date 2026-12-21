"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { AtlasData } from "@/lib/data";
import { geocode, looksLikeAddress } from "@/lib/geocode";
import { findZip, searchPlaces, type Found } from "@/lib/places";
import { cn } from "@/lib/utils";

// One box for any place: a town, address, ZIP code, county, state or coordinates. Matches show as
// you type. Only a street address leaves the computer, and only when you ask to look it up.
export function Where({ data, value, onFound, onClear }: { data: AtlasData | null; value: string; onFound: (f: Found) => void; onClear: () => void }) {
  const [text, setText] = useState(value);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [note, setNote] = useState<string | null>(null);
  const [extra, setExtra] = useState<Found[]>([]); // ZIP and address matches, which take a moment
  const input = useRef<HTMLInputElement>(null);

  // Show the picked site, however it was picked
  useEffect(() => setText(value), [value]);

  const isAddress = looksLikeAddress(text);
  const matches = useMemo(() => (data && !isAddress ? searchPlaces(data, text) : []), [data, text, isAddress]);
  const list = extra.length ? extra : matches;

  function type(t: string) {
    setText(t);
    setNote(null);
    setExtra([]);
    setActive(0);
    setOpen(true);
    const zip = t.trim();
    if (/^\d{5}$/.test(zip)) findZip(zip).then((z) => (input.current?.value.trim() !== zip ? null : z ? setExtra([z]) : setNote("No ZIP code like that in the lower 48 states.")));
  }

  function choose(f: Found) {
    setOpen(false);
    setExtra([]);
    setText(f.label);
    input.current?.blur();
    onFound(f);
  }

  async function lookUp() {
    setNote("Looking up the address");
    try {
      const hits = await geocode(text);
      if (!hits.length) return setNote("No match. Try adding the city and state, like 123 Main St, Dallas, TX.");
      setNote(null);
      const found = hits.map((h): Found => ({ ...h, kind: "address", sub: "Address" }));
      if (found.length === 1) return choose(found[0]);
      setExtra(found);
      setActive(0);
      setOpen(true);
    } catch (e) {
      setNote(`${(e as Error).message} Towns, ZIP codes and coordinates work without it.`);
    }
  }

  function enter() {
    if (list[active]) choose(list[active]);
    else if (isAddress) lookUp();
    else if (text.trim()) setNote("No place like that. Try a town and state, a street address or a ZIP code.");
  }

  const showList = open && list.length > 0;
  return (
    <div className="relative">
      <div className="flex h-12 items-center rounded-xl border border-input bg-secondary/70 pr-3.5 focus-within:border-primary">
        <input
          ref={input}
          value={text}
          onChange={(e) => type(e.target.value)}
          onFocus={(e) => {
            e.target.select();
            setOpen(true);
          }}
          onBlur={() => setTimeout(() => setOpen(false), 120)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") setActive((a) => Math.min(a + 1, list.length - 1));
            else if (e.key === "ArrowUp") setActive((a) => Math.max(a - 1, 0));
            else if (e.key === "Enter") enter();
            else if (e.key === "Escape") input.current?.blur();
            else return;
            e.preventDefault();
          }}
          role="combobox"
          aria-label="Where"
          aria-expanded={showList}
          aria-controls="where-list"
          placeholder="Town, address or ZIP code"
          spellCheck={false}
          autoComplete="off"
          className="h-full min-w-0 flex-1 bg-transparent px-3.5 text-[15px] outline-none placeholder:text-faint"
        />
        {isAddress && text !== value ? (
          <button onClick={lookUp} className="text-[13px] font-semibold text-primary">
            Look up
          </button>
        ) : (
          value && (
            <button onClick={onClear} className="text-[12.5px] text-muted-foreground hover:text-foreground">
              Clear
            </button>
          )
        )}
      </div>
      {showList && (
        <div id="where-list" role="listbox" className="absolute top-[54px] z-20 w-full overflow-hidden rounded-xl border border-input bg-popover p-1 shadow-[0_16px_40px_rgb(0_0_0/0.6)]">
          {list.map((f, i) => (
            <button
              key={`${f.kind}${f.label}${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => e.preventDefault()}
              onMouseEnter={() => setActive(i)}
              onClick={() => choose(f)}
              className={cn("flex w-full items-baseline gap-3 rounded-lg px-3 py-2 text-left", i === active && "bg-primary/[0.2]")}
            >
              <span className="min-w-0 flex-1 truncate text-[14px]">{f.label}</span>
              <span className="num shrink-0 text-[11.5px] text-faint">{f.sub}</span>
            </button>
          ))}
        </div>
      )}
      {note && <p className="mt-2 text-[12.5px] leading-snug text-amber">{note}</p>}
    </div>
  );
}
