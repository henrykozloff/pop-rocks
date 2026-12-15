"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { fmtKv, fmtMi } from "@/lib/score";

export type SavedSite = {
  id: string;
  name: string;
  county: string | null;
  lon: number;
  lat: number;
  score: number;
  grade: string;
  match?: number | null;
  whMatch?: number | null;
  facMatch?: number | null;
  fit?: string | null;
  zoning?: string | null;
  utility?: string | null;
  cents?: number | null;
  queueMw?: number | null;
  flood?: string | null;
  railMi?: number | null;
  water?: string | null;
  subMi: number | null;
  subKv: number | null;
  hvMi: number | null;
  hvKv: number | null;
  genMw: number;
  radiusMi: number;
  hwyMi: number | null;
};

const HEAD = ["Site", "Best fit", "County", "Lat", "Lon", "Score", "Grade", "Data center model", "Warehouse model", "Factory model", "Zoning", "100 year flood zone", "Utility", "Industrial cents per kWh", "County queue MW", "Water system", "Substation mi", "Substation kV", "220kV+ line mi", "Line kV", "Gen MW in radius", "Radius mi", "Freeway mi", "Freight rail mi"];
const toRows = (sites: SavedSite[]) =>
  sites.map((s) => [s.name, s.fit ?? "", s.county ?? "", s.lat.toFixed(5), s.lon.toFixed(5), s.score, s.grade, s.match ?? "", s.whMatch ?? "", s.facMatch ?? "", s.zoning ?? "", s.flood ?? "", s.utility ?? "", s.cents ?? "", s.queueMw != null ? Math.round(s.queueMw) : "", s.water ?? "", s.subMi?.toFixed(2) ?? "", s.subKv ?? "", s.hvMi?.toFixed(2) ?? "", s.hvKv ?? "", Math.round(s.genMw), s.radiusMi, s.hwyMi?.toFixed(2) ?? "", s.railMi?.toFixed(2) ?? ""]);

export function Shortlist({ sites, onOpen, onRemove, onClose, panelOpen = false, sideOpen = false }: { panelOpen?: boolean; sideOpen?: boolean; sites: SavedSite[]; onOpen: (s: SavedSite) => void; onRemove: (id: string) => void; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  const sorted = [...sites].sort((a, b) => b.score - a.score);

  const copy = async () => {
    const tsv = [HEAD, ...toRows(sorted)].map((r) => r.join("\t")).join("\n");
    try {
      await navigator.clipboard.writeText(tsv);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard not allowed here */
    }
  };
  const download = () => {
    const csv = [HEAD, ...toRows(sorted)].map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "pop-rocks-shortlist.csv";
    a.click();
  };

  return (
    <div className={`absolute bottom-3 z-30 ${sideOpen ? "left-[364px]" : "left-3"} ${panelOpen ? "right-[432px]" : "right-3"}`}>
      <div className="max-h-[42vh] overflow-hidden rounded-2xl border bg-card/[0.92] shadow-[0_14px_40px_rgb(0_0_0/0.45)] backdrop-blur-xl animate-in slide-in-from-bottom-3 fade-in-0">
      <div className="flex items-baseline gap-3 border-b px-4 py-2">
        <h3 className="text-[13.5px] font-bold">Shortlist</h3>
        <span className="text-[11.5px] text-muted-foreground">
          <span className="num">{sites.length}</span> {sites.length === 1 ? "site" : "sites"}, ranked by power readiness. Export adds every column
        </span>
        <div className="ml-auto flex gap-1">
          <Button size="xs" variant="ghost" onClick={copy} disabled={!sites.length}>
            {copied ? "Copied" : "Copy table"}
          </Button>
          <Button size="xs" variant="ghost" onClick={download} disabled={!sites.length}>
            Export CSV
          </Button>
          <Button size="xs" variant="ghost" onClick={onClose}>
            Close
          </Button>
        </div>
      </div>
      {sites.length === 0 ? (
        <p className="px-4 py-6 text-center text-[12.5px] text-muted-foreground">Click a spot on the map, then press Add to shortlist to compare sites side by side.</p>
      ) : (
        <div className="max-h-[260px] overflow-auto">
          <table className="w-full text-[12.5px]">
            <thead className="sticky top-0 bg-card text-[11.5px] text-muted-foreground">
              <tr className="[&>th]:px-[9px] [&>th]:py-1.5 [&>th]:font-semibold [&>th]:text-left [&>th]:whitespace-nowrap">
                <th>#</th>
                <th>Site</th>
                <th>Best fit</th>
                <th className="!text-right">Score</th>
                <th className="!text-right">DC model</th>
                <th className="!text-right">Warehouse model</th>
                <th className="!text-right">Factory model</th>
                <th>Zoning</th>
                <th className="!text-right">Substation</th>
                <th className="!text-right">220 kV+ line</th>
                <th className="!text-right">Freeway</th>
                <th className="!text-right">Rail</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {sorted.map((s, i) => (
                <tr key={s.id} onClick={() => onOpen(s)} className="cursor-pointer border-t hover:bg-primary/[0.06] [&>td]:px-[9px] [&>td]:py-1.5 [&>td]:whitespace-nowrap">
                  <td className="num text-faint">{i + 1}</td>
                  <td>
                    <div className="font-semibold">{s.name}</div>
                    <div className="text-[11.5px] text-muted-foreground">{s.county}</div>
                  </td>
                  <td className="whitespace-nowrap">{s.fit ?? "n/a"}</td>
                  <td className="num text-right font-semibold">{s.score}</td>
                  <td className="num text-right">{s.match ?? "n/a"}</td>
                  <td className="num text-right">{s.whMatch ?? "n/a"}</td>
                  <td className="num text-right">{s.facMatch ?? "n/a"}</td>
                  <td className="max-w-[160px] leading-snug !whitespace-normal">{s.zoning ?? "n/a"}</td>
                  <td className="num text-right">
                    {fmtMi(s.subMi)} <span className="text-faint">{s.subKv ? fmtKv(s.subKv) : ""}</span>
                  </td>
                  <td className="num text-right">
                    {fmtMi(s.hvMi)} <span className="text-faint">{s.hvKv ? fmtKv(s.hvKv) : ""}</span>
                  </td>
                  <td className="num text-right">{fmtMi(s.hwyMi)}</td>
                  <td className="num text-right">{s.railMi != null ? fmtMi(s.railMi) : "n/a"}</td>
                  <td className="text-right">
                    <Button
                      size="xs"
                      variant="ghost"
                      aria-label={`Remove ${s.name}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        onRemove(s.id);
                      }}
                    >
                      Remove
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      </div>
    </div>
  );
}
