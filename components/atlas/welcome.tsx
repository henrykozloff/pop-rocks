"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { BUILDINGS, type AssetId } from "@/lib/fit";
import { REGIONS, type Region } from "@/lib/constants";
import { cn } from "@/lib/utils";

// First run: one card that asks the question Pop Rocks answers, then opens the map on it.

// A new key, so people who saw the old three step setup see this card once.
export const WELCOME_KEY = "poprocks.welcome.v2";

// "92,000" style, so the card stays readable.
function roundCount(n: number | undefined) {
  if (!n) return "Thousands of";
  return (n >= 10000 ? Math.round(n / 1000) * 1000 : Math.round(n / 100) * 100).toLocaleString();
}

export function Welcome({
  counts,
  onDone,
}: {
  counts: Record<string, number>;
  onDone: (pick: { focus: AssetId; region: Region | null } | null) => void;
}) {
  const [focus, setFocus] = useState<AssetId>("factory");
  const [region, setRegion] = useState<Region | null>(REGIONS.find((r) => r.id === "dfw") ?? null);
  const picked = BUILDINGS.find((a) => a.id === focus);

  return (
    <div className="fixed inset-0 z-[100] grid place-items-center bg-[#0b0e14]/90 p-6 backdrop-blur-sm animate-in fade-in-0">
      <div className="relative flex max-h-full w-[560px] flex-col overflow-hidden rounded-2xl border bg-card shadow-2xl">
        <div className="min-h-0 flex-1 overflow-y-auto px-9 pt-8 pb-6">
          <div className="flex items-center gap-2.5">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="logo.png" alt="" className="size-8 rounded-[9px]" />
            <span className="text-[15px] font-semibold tracking-[-0.01em]">Pop Rocks</span>
          </div>
          <h1 className="mt-5 text-[25px] leading-tight font-semibold tracking-tight">Can the grid power your next building?</h1>
          <p className="mt-2 text-[13.5px] leading-snug text-muted-foreground">
            Pick a building and a market. Pop Rocks maps the grid nearby and pins the best spots, with spare capacity where the utility
            publishes it, so you can rule land in or out before paying for a utility study.
          </p>

          <div className="mt-6 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">What you&apos;re building</div>
          <div className="mt-1 grid">
            {BUILDINGS.map((a) => (
              <button
                key={a.id}
                onClick={() => setFocus(a.id)}
                className={cn(
                  "-ml-3 flex items-baseline justify-between border-l-2 py-1.5 pl-3 text-left",
                  focus === a.id ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
                )}
              >
                <span className={cn("text-[13px]", focus === a.id && "font-medium")}>{a.name}</span>
                <span className="num text-[11px] text-muted-foreground">{a.load}</span>
              </button>
            ))}
          </div>
          {picked && <p className="mt-2 text-[12px] leading-snug text-muted-foreground">{picked.use}.</p>}

          <div className="mt-5 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">Market</div>
          <div className="mt-1 grid grid-cols-3 gap-x-3">
            {REGIONS.map((r) => (
              <button
                key={r.id}
                onClick={() => setRegion(region?.id === r.id ? null : r)}
                title={r.note}
                className={cn(
                  "truncate py-1 text-left text-[12.5px]",
                  region?.id === r.id ? "font-medium text-primary" : "text-muted-foreground hover:text-foreground",
                )}
              >
                {r.name}
              </button>
            ))}
          </div>
          <p className="mt-4 text-[11.5px] leading-snug text-faint">
            The grid comes inside the app: {roundCount(counts.lines)} transmission lines and {roundCount(counts.plants)} power plants. No account
            needed, and any address in the lower 48 works.
          </p>
        </div>

        <div className="flex items-center gap-3 border-t px-6 py-4">
          <Button variant="ghost" onClick={() => onDone(null)}>
            Just open the map
          </Button>
          <div className="flex-1" />
          <Button onClick={() => onDone({ focus, region })}>{region ? "Find spots" : "Open the map"}</Button>
        </div>
      </div>
    </div>
  );
}
