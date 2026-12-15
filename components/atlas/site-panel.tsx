"use client";

import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { plantGroupOf } from "@/lib/constants";
import { ASSETS, assetFits, bestFit, type AssetId, type FitLevel } from "@/lib/fit";
import { fmtKv, fmtMi, fmtMw, placeLabel, type SiteReport } from "@/lib/score";
import { cn } from "@/lib/utils";
import { fmtCap } from "@/lib/capacity";
import type { ModelResult, SiteModel } from "@/lib/model";
import { ChatCard, MemoCard, ModelCard } from "./site-intel";

const gradeColor: Record<SiteReport["grade"], string> = {
  Excellent: "#4fd1c5",
  Strong: "#a3e635",
  Moderate: "#ffc93d",
  Weak: "#ff8a3d",
};

function ScoreRing({ score, grade }: { score: number; grade: SiteReport["grade"] }) {
  const r = 34, c = 2 * Math.PI * r; // drawn in an 88 unit box, scaled by CSS
  return (
    <div className="relative size-[64px] shrink-0">
      <svg viewBox="0 0 88 88" className="size-full -rotate-90">
        <circle cx="44" cy="44" r={r} fill="none" stroke="var(--muted)" strokeWidth="7" />
        <circle
          cx="44" cy="44" r={r} fill="none" stroke={gradeColor[grade]} strokeWidth="7" strokeLinecap="round"
          strokeDasharray={`${(score / 100) * c} ${c}`} style={{ transition: "stroke-dasharray .6s ease" }}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center">
        <span className="text-[20px] leading-none font-semibold tabular-nums">{score}</span>
      </div>
    </div>
  );
}

function Row({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="flex items-start gap-2.5 py-1.5">
      <div className="min-w-0 flex-1">
        <div className="text-[12px] text-muted-foreground">{label}</div>
        {sub && <div className="truncate text-[11px] text-muted-foreground/70">{sub}</div>}
      </div>
      <div className="text-right text-[13px] font-medium tabular-nums whitespace-nowrap">{value}</div>
    </div>
  );
}

const levelStyle: Record<FitLevel, { label: string; cls: string }> = {
  good: { label: "Good fit", cls: "text-[#4b9cd3]" },
  maybe: { label: "Possible", cls: "text-[#ffc93d]" },
  poor: { label: "Unlikely", cls: "text-muted-foreground" },
};

function FitCard({ report, focus }: { report: SiteReport; focus: AssetId }) {
  const fits = assetFits(report);
  const best = bestFit(fits);
  return (
    <div className="px-4 pb-4">
      <div>
        <div className="text-[11px] font-semibold text-muted-foreground">What the grid here can support</div>
        <div className="mt-0.5 text-[17px] leading-snug font-semibold">
          {best ? (
            <>
              {best.level === "good" ? "Up to a " : "Maybe a "}
              <span className="text-primary">{best.asset.name.toLowerCase()}</span>
            </>
          ) : (
            "Only small, light uses"
          )}
        </div>
        <div className="mt-3 grid divide-y divide-border/60 border-y border-border/60">
          {ASSETS.map((a) => {
            const f = fits.find((x) => x.id === a.id)!;
            return (
              <div key={a.id} className={cn("-ml-4 flex gap-2.5 border-l-2 py-2 pl-[14px]", a.id === focus ? "border-primary" : "border-transparent")}>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className={cn("text-[12.5px] font-medium", f.level === "poor" && "text-muted-foreground")}>{a.name}</span>
                    <span className="text-[10.5px] text-muted-foreground">{a.load}</span>
                  </div>
                  <div className="text-[11px] leading-snug text-muted-foreground">{f.reason}</div>
                </div>
                <span className={cn("h-fit shrink-0 text-[11px] font-medium", levelStyle[f.level].cls)}>{levelStyle[f.level].label}</span>
              </div>
            );
          })}
        </div>
        <p className="mt-2 text-[10.5px] leading-snug text-muted-foreground">Rules of thumb from typical loads. The utility confirms real capacity.</p>
      </div>
    </div>
  );
}

function capColor(mw: number) {
  return mw < 1 ? "#ff6b8a" : mw < 5 ? "#ffc93d" : "#4b9cd3";
}

// Spare capacity on the nearest SCE line. Only shown inside SCE's data.
function CapacityCard({ report }: { report: SiteReport }) {
  const cap = report.capacity;
  if (!cap) return null;
  const { nearest, best } = cap;
  return (
    <div className="mx-4 mb-4 rounded-lg border px-3 py-3">
      <div className="text-[11px] font-semibold text-muted-foreground">Spare capacity</div>
      <div className="mt-1 flex items-baseline gap-2">
        <span className="text-[22px] leading-none font-semibold tabular-nums" style={{ color: capColor(nearest.mw) }}>
          {fmtCap(nearest.mw)}
        </span>
        <span className="text-[12px] text-muted-foreground">of new load the nearest SCE line can take</span>
      </div>
      <div className="mt-2">
        <Row label="Line" sub={`${nearest.kv} kV, ${fmtMi(nearest.mi)} away`} value={nearest.circuit} />
        <Row label="Fed by substation" sub={nearest.subKv} value={nearest.sub} />
        <Row label="Most within half a mile" sub={best.circuit === nearest.circuit && best.mi === nearest.mi ? "Same line" : `${best.circuit}, ${fmtMi(best.mi)} away`} value={fmtCap(best.mw)} />
      </div>
      <p className="mt-1 text-[10.5px] leading-snug text-muted-foreground">
        From SCE&apos;s integration capacity map, June 2026 refresh. SCE says it is for information only, and a load study confirms it.
      </p>
    </div>
  );
}

function Fold({ title, aside, children, open = false }: { title: string; aside?: React.ReactNode; children: React.ReactNode; open?: boolean }) {
  return (
    <details className="group border-t" open={open}>
      <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-[12px] font-medium text-muted-foreground hover:text-foreground [&::-webkit-details-marker]:hidden">
        <span className="w-3 text-[14px] leading-none group-open:hidden">+</span>
        <span className="hidden w-3 text-[14px] leading-none group-open:inline">−</span>
        <span className="flex-1">{title}</span>
        {aside}
      </summary>
      <div className="px-4 pb-4">{children}</div>
    </details>
  );
}

export function SitePanel({ report, model, result, focus, saved, onSave, onClose, radius, setRadius, chatContext }: { report: SiteReport; model: SiteModel; result: ModelResult | null; focus: AssetId; saved: boolean; onSave: () => void; onClose: () => void; radius: number; setRadius: (r: number) => void; chatContext: string }) {
  const title = placeLabel(report);
  const fuelColor = (f: string) => plantGroupOf(f).color;
  const byGroup = Object.values(
    report.gen.byFuel.reduce<Record<string, { name: string; color: string; mw: number }>>((acc, f) => {
      const g = plantGroupOf(f.fuel);
      acc[g.id] ??= { name: g.name, color: g.color, mw: 0 };
      acc[g.id].mw += f.mw;
      return acc;
    }, {}),
  ).sort((a, b) => b.mw - a.mw);
  return (
    <aside className="pointer-events-auto absolute top-3 right-3 bottom-3 z-20 flex w-[380px] flex-col overflow-hidden rounded-xl border bg-card/97 shadow-2xl backdrop-blur animate-in slide-in-from-right-4 fade-in-0 duration-300">
      <div className="flex items-start gap-2 px-4 pt-4 pb-3">
        <div className="min-w-0 flex-1">
          <div className="text-[11px] font-semibold text-muted-foreground">Site report</div>
          <h2 className="truncate text-[17px] font-semibold">{title}</h2>
          <div className="text-[11px] text-muted-foreground tabular-nums">
            {report.county ?? "County not found"} · {report.lat.toFixed(4)}, {report.lon.toFixed(4)}
          </div>
        </div>
        <Button variant="ghost" size="sm" onClick={onClose} aria-label="Close site report" className="text-muted-foreground">
          Close
        </Button>
      </div>
      <ScrollArea className="min-h-0 flex-1">
        <FitCard report={report} focus={focus} />
        <CapacityCard report={report} />

        <div className="mx-4 mb-4 grid grid-cols-2 gap-4">
          <div className="flex items-center gap-3">
            <ScoreRing score={report.score} grade={report.grade} />
            <div className="min-w-0">
              <div className="flex items-center gap-1 text-[11px] font-semibold text-muted-foreground">
                Power score
              </div>
              <div className="text-[15px] font-semibold" style={{ color: gradeColor[report.grade] }}>
                {report.grade}
              </div>
            </div>
          </div>
          {result ? (
            <ModelCard model={model} result={result} compact />
          ) : (
            <div className="text-[11px] text-muted-foreground">Site model not loaded</div>
          )}
        </div>

        <div className="border-t">
          <MemoCard report={report} result={result} />
        </div>
        <div className="border-t">
          <ChatCard context={chatContext} siteKey={`${report.lat},${report.lon}`} />
        </div>

        <Fold title="How the power score is built">
          <p className="mb-3 text-[11px] leading-snug text-muted-foreground">
            0 to 100, from distance to the grid, grid voltage and nearby power plants. It does not confirm spare capacity on its own.
          </p>
          <div className="grid gap-2.5">
            {report.parts.map((p) => (
              <div key={p.key}>
                <div className="mb-1 flex justify-between text-[12px]">
                  <span className="text-muted-foreground">{p.label}</span>
                  <span className="tabular-nums">
                    {Math.round(p.points)}
                    <span className="text-muted-foreground">/{p.max}</span>
                  </span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                  <div className="h-full rounded-full bg-primary transition-[width] duration-500" style={{ width: `${(p.points / p.max) * 100}%` }} />
                </div>
                <div className="mt-1 text-[10.5px] text-muted-foreground">{p.detail}</div>
              </div>
            ))}
          </div>
        </Fold>
        {result && (
          <Fold title="Why the model rates it this way">
            <ModelCard model={model} result={result} />
          </Fold>
        )}


        <Fold title="Grid access" aside={<span className="text-[12px] tabular-nums text-foreground">{fmtMi(report.nearestSub?.mi)}</span>} open>
          <Row
            label="Nearest substation"
            sub={report.nearestSub ? `${fmtKv(report.nearestSub.props.kv)}, ${report.nearestSub.props.n} line ends` : undefined}
            value={fmtMi(report.nearestSub?.mi)}
          />
          <Row
            label="Strongest within 5 mi"
            sub={report.strongestSub ? `${fmtMi(report.strongestSub.mi)} away` : "None found"}
            value={report.strongestSub ? fmtKv(report.strongestSub.props.kv) : "n/a"}
          />
          <Row label="Nearest regional line (220 kV+)" sub={report.nearestHv ? fmtKv(report.nearestHv.kv) : undefined} value={fmtMi(report.nearestHv?.mi)} />
          <Row label="Nearest backbone line (345 kV+)" sub={report.nearestEhv ? fmtKv(report.nearestEhv.kv) : undefined} value={fmtMi(report.nearestEhv?.mi)} />
        </Fold>

        <Fold title={`Power plants within ${report.radiusMi} mi`} aside={<span className="text-[12px] tabular-nums text-foreground">{fmtMw(report.gen.totalMw)}</span>}>
          <div className="mb-3 flex items-center gap-1 text-[11px]">
            <span className="mr-1 text-muted-foreground">Count plants within</span>
            {[10, 25, 50].map((r) => (
              <button
                key={r}
                onClick={() => setRadius(r)}
                className={cn("px-1.5 py-0.5 tabular-nums", r === radius ? "font-medium text-primary" : "text-muted-foreground hover:text-foreground")}
              >
                {r} mi
              </button>
            ))}
          </div>
          {report.gen.totalMw > 0 ? (
            <>
              <div className="flex h-2 overflow-hidden rounded-full bg-muted">
                {byGroup.map((g) => (
                  <div key={g.name} style={{ width: `${(g.mw / report.gen.totalMw) * 100}%`, background: g.color }} title={`${g.name} ${fmtMw(g.mw)}`} />
                ))}
              </div>
              <div className="mt-2 grid gap-1">
                {byGroup.map((g) => (
                  <span key={g.name} className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                    <span className="size-2 rounded-full" style={{ background: g.color }} />
                    <span className="flex-1">{g.name}</span>
                    <span className="tabular-nums text-foreground/80">{fmtMw(g.mw)}</span>
                  </span>
                ))}
              </div>
              <div className="mt-3 grid gap-0.5 border-t pt-2">
                {report.gen.top.map((p) => (
                  <div key={`${p.id}-${p.fuel}`} className="flex items-center gap-2 py-1 text-[12px]">
                    <span className="size-2 shrink-0 rounded-full" style={{ background: fuelColor(p.fuel) }} />
                    <span className="min-w-0 flex-1 truncate">{p.name}</span>
                    <span className="text-[11px] text-muted-foreground tabular-nums">{fmtMi(p.mi)}</span>
                    <span className="w-16 text-right tabular-nums">{fmtMw(p.mw)}</span>
                  </div>
                ))}
              </div>
              <div className="mt-1 text-[11px] text-muted-foreground">{report.gen.count} plants in range</div>
            </>
          ) : (
            <p className="text-[12px] text-muted-foreground">No plants in range. Try a wider distance above.</p>
          )}
          {report.gen.planned.mw > 0 && (
            <div className="mt-1 text-[11px] text-muted-foreground">
              {report.gen.totalMw > 0 ? "Plus " : ""}
              {fmtMw(report.gen.planned.mw)} planned at {report.gen.planned.count} {report.gen.planned.count === 1 ? "site" : "sites"}
              {report.gen.planned.buildingMw > 0 ? `, ${fmtMw(report.gen.planned.buildingMw)} of it under construction` : ""}.
            </div>
          )}
        </Fold>

        <Fold title="Roads and nearby city" aside={<span className="text-[12px] tabular-nums text-foreground">{fmtMi(report.highway?.mi)}</span>}>
          <Row label="Nearest major highway" sub={report.highway?.name || undefined} value={fmtMi(report.highway?.mi)} />
          <Row label="Nearest city" sub={report.place ? `${report.place.name}, ${report.place.state}` : undefined} value={fmtMi(report.place?.mi)} />
        </Fold>
        <p className="border-t px-4 py-3 text-[10px] leading-snug text-muted-foreground">
          Screening estimate from public data. Substations are estimated from where transmission lines end. Confirm load capacity with the
          utility before signing anything.
        </p>
      </ScrollArea>
      <div className="flex gap-2 border-t p-3">
        <Button className={cn("flex-1")} variant={saved ? "secondary" : "default"} onClick={onSave}>
          {saved ? "On shortlist" : "Add to shortlist"}
        </Button>
      </div>
    </aside>
  );
}
