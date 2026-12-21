"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { AtlasData } from "@/lib/data";
import { geocode } from "@/lib/geocode";
import { coords, MAX_SITES, parseSiteList, rankSites, type PlacedSite, type RankedSite, type Unplaced } from "@/lib/sitelist";
import type { Need } from "@/lib/uses";

// Your own sites: saved from the map or read from a spreadsheet, kept in this browser, and ranked
// again whenever the project changes.

const STORE = "poprocks.sites.v2";
const OLD_STORE = "poprocks.shortlist.v1"; // the shortlist from version 1.3 and earlier

const sameSpot = (a: { lon: number; lat: number }, b: { lon: number; lat: number }) => Math.abs(a.lon - b.lon) < 1e-5 && Math.abs(a.lat - b.lat) < 1e-5;

function readStore(): PlacedSite[] {
  try {
    const now = localStorage.getItem(STORE);
    const list = JSON.parse(now ?? localStorage.getItem(OLD_STORE) ?? "[]") as Partial<PlacedSite>[];
    return list
      .filter((s) => typeof s.lon === "number" && typeof s.lat === "number")
      .map((s, i) => ({ row: i + 1, name: s.name ?? `Site ${i + 1}`, address: s.address ?? null, lon: s.lon!, lat: s.lat! }));
  } catch {
    return []; // storage is off, so the list lasts until the window closes
  }
}

export function useSites(data: AtlasData | null, need: Need) {
  const [sites, setSites] = useState<PlacedSite[]>([]);
  const [ranked, setRanked] = useState<RankedSite[]>([]);
  const [unplaced, setUnplaced] = useState<Unplaced[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const run = useRef(0);

  useEffect(() => setSites(readStore()), []);

  const change = useCallback((next: (old: PlacedSite[]) => PlacedSite[]) => {
    setSites((old) => {
      const list = next(old);
      try {
        localStorage.setItem(STORE, JSON.stringify(list));
      } catch {
        // storage is off
      }
      return list;
    });
  }, []);

  useEffect(() => {
    let live = true;
    if (!sites.length) setRanked([]);
    else if (data?.stage === "all") rankSites(data, sites, need).then((r) => live && setRanked(r));
    return () => {
      live = false;
    };
  }, [data, sites, need]);

  // Read a spreadsheet, looking up addresses three at a time. Returns the sites it could place.
  const add = useCallback(
    async (text: string): Promise<PlacedSite[]> => {
      const list = parseSiteList(text);
      const mine = ++run.current;
      setUnplaced([]);
      setNote(list.note);
      const lookups = list.sites.filter((s) => s.lat == null).length;
      const placed: PlacedSite[] = [], missed: Unplaced[] = [], queue = [...list.sites];
      let done = 0;
      if (lookups) setBusy(`Finding addresses, 0 of ${lookups}`);
      const worker = async () => {
        for (let s = queue.shift(); s; s = queue.shift()) {
          if (s.lat != null && s.lon != null) {
            placed.push({ ...s, lon: s.lon, lat: s.lat });
            continue;
          }
          try {
            const hit = (await geocode(s.address ?? ""))[0];
            if (hit && coords(hit.lat, hit.lon)) placed.push({ ...s, lon: hit.lon, lat: hit.lat });
            else missed.push({ input: s, why: hit ? "Outside the lower 48" : "Address not found" });
          } catch {
            missed.push({ input: s, why: "Address lookup did not respond" });
          }
          if (mine === run.current) setBusy(`Finding addresses, ${++done} of ${lookups}`);
        }
      };
      await Promise.all([worker(), worker(), worker()]);
      if (mine !== run.current) return [];
      setBusy(null);
      setUnplaced(missed.sort((a, b) => a.input.row - b.input.row));
      placed.sort((a, b) => a.row - b.row);
      change((old) => [...old, ...placed.filter((p) => !old.some((o) => sameSpot(o, p)))].slice(0, MAX_SITES));
      return placed;
    },
    [change],
  );

  return {
    sites,
    ranked,
    unplaced,
    busy,
    note,
    setNote,
    add,
    has: (at: { lon: number; lat: number }) => sites.some((s) => sameSpot(s, at)),
    save: (s: { name: string; lon: number; lat: number }) => change((old) => (old.length >= MAX_SITES ? old : [...old, { row: old.length + 1, address: null, ...s }])),
    remove: (at: { lon: number; lat: number }) => change((old) => old.filter((s) => !sameSpot(s, at))),
    clear: () => {
      change(() => []);
      setUnplaced([]);
      setNote(null);
    },
  };
}
