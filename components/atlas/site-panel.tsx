"use client";

import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { plantGroupOf } from "@/lib/constants";
import { ASSETS, assetFits, bestFit, type AssetId, type FitLevel } from "@/lib/fit";
import { fmtKv, fmtMi, fmtMw, placeLabel, type SiteReport } from "@/lib/score";
import { cn } from "@/lib/utils";
import { fmtCap } from "@/lib/capacity";
import { fmtCents } from "@/lib/grid-context";
import { VERDICT_TEXT, type Verdict } from "@/lib/zoning";
import { railLineText, railroadName } from "@/lib/rail";
import { fmtTons } from "@/lib/ports";
import { fmtJobs, fmtWage, lqText, vsUs } from "@/lib/labor";
import { fmtAcres } from "@/lib/parcels";
import type { SubProps } from "@/lib/data";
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

// Spare capacity on the nearest line, where the utility publishes it. Elsewhere, say so plainly.
function CapacityCard({ report }: { report: SiteReport }) {
  const cap = report.capacity;
  if (!cap)
    return (
      <div className="mx-4 mb-4 rounded-lg border px-3 py-3">
        <div className="text-[11px] font-semibold text-muted-foreground">Spare capacity</div>
        <p className="mt-1 text-[12px] leading-snug">Not published for this spot.</p>
        <p className="mt-1 text-[10.5px] leading-snug text-muted-foreground">
          Pop Rocks has line by line capacity for SCE, Con Edison, National Grid (upstate New York and Massachusetts) and Rhode Island Energy so far. Here, the utility&apos;s
          load study is the only way to know.
        </p>
      </div>
    );
  const { nearest, best } = cap;
  const u = nearest.utility;
  return (
    <div className="mx-4 mb-4 rounded-lg border px-3 py-3">
      <div className="text-[11px] font-semibold text-muted-foreground">Spare capacity</div>
      <div className="mt-1 flex items-baseline gap-2">
        <span className="text-[22px] leading-none font-semibold whitespace-nowrap tabular-nums" style={{ color: capColor(nearest.mw) }}>
          {fmtCap(nearest.mw)}
        </span>
        <span className="text-[12px] text-muted-foreground">of new load the nearest {u.id} line can take</span>
      </div>
      <div className="mt-2">
        <Row label="Line" sub={`${nearest.kv} kV, ${fmtMi(nearest.mi)} away`} value={nearest.circuit} />
        {nearest.sub && <Row label="Fed by substation" sub={nearest.subKv || undefined} value={nearest.sub} />}
        <Row label="Most within half a mile" sub={best.circuit === nearest.circuit && best.mi === nearest.mi ? "Same line" : `${best.circuit}, ${fmtMi(best.mi)} away`} value={fmtCap(best.mw)} />
      </div>
      <p className="mt-1 text-[10.5px] leading-snug text-muted-foreground">
        From {u.source}. The utility says it is for information only, and a load study confirms it.
      </p>
    </div>
  );
}

const verdictCls: Record<Verdict, string> = {
  allowed: "text-[#4b9cd3]",
  conditional: "text-[#ffc93d]",
  "not allowed": "text-[#ff8a3d]",
  unlikely: "text-[#ff8a3d]",
  check: "text-muted-foreground",
};
const USE_NAMES: [AssetId, string][] = [
  ["warehouse", "Warehouse"],
  ["fleet", "Fleet depot"],
  ["factory", "Factory"],
  ["heavy", "Heavy plant"],
];

// The zoning district under the site and what it likely allows, from the city's own zoning map.
function ZoningCard({ report, focus }: { report: SiteReport; focus: AssetId }) {
  const z = report.zoning;
  return (
    <div className="mx-4 mb-4 rounded-lg border px-3 py-3">
      <div className="text-[11px] font-semibold text-muted-foreground">Zoning</div>
      {z === undefined ? (
        <p className="mt-1 text-[12px] text-muted-foreground">Looking up the zoning district</p>
      ) : !z ? null : z.status !== "district" ? (
        <p className="mt-1 text-[12px] leading-snug">{z.note}</p>
      ) : (
        <>
          <div className="mt-0.5 text-[15px] font-semibold">
            {z.code}
            {z.meaning && z.meaning !== z.code && <span className="font-normal text-muted-foreground">, {z.meaning}</span>}
          </div>
          <div className="text-[11px] text-muted-foreground">
            {z.cls[0].toUpperCase() + z.cls.slice(1)} district, {z.market}
          </div>
          <div className="mt-2 grid grid-cols-2 gap-x-4">
            {USE_NAMES.map(([id, name]) => {
              const v = z.verdicts[id] ?? "check";
              return (
                <div key={id} className="flex justify-between py-0.5 text-[12px]">
                  <span className={cn(id === focus ? "font-medium" : "text-muted-foreground")}>{name}</span>
                  <span className={verdictCls[v]}>{VERDICT_TEXT[v]}</span>
                </div>
              );
            })}
          </div>
          <p className="mt-2 text-[10.5px] leading-snug text-muted-foreground">
            From{" "}
            <a href={z.url} target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-foreground">
              {z.source}
            </a>
            .{z.verified ? "" : " The uses are Pop Rocks' reading of the district and are not yet checked against the city's zoning code."}
          </p>
        </>
      )}
    </div>
  );
}

const fmtPeople = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)}M people` : `${n.toLocaleString()} people`);

// Flood zone, water system, industrial parcels and nearby brownfields. Flood maps and water areas load on demand.
function LandFold({ report }: { report: SiteReport }) {
  const { flood, water, brownfields: bf, parcels: pc } = report;
  const inZone = flood?.status === "in";
  return (
    <Fold
      title="Land, flood and water"
      aside={inZone ? <span className="text-[12px] text-[#ffc93d]">Flood zone {flood.zone}</span> : undefined}
      open={inZone}
    >
      <Row
        label="FEMA 100 year flood zone"
        sub={
          flood === undefined
            ? "Looking up the flood map"
            : !flood || flood.status === "none"
              ? "Pop Rocks has FEMA flood maps for the ten Atoms markets only. Check FEMA's map for this spot."
              : flood.status === "out"
                ? `Outside the mapped 100 year zones in FEMA's ${flood.market} maps`
                : flood.text
        }
        value={flood === undefined ? "" : !flood || flood.status === "none" ? "Not loaded" : flood.status === "out" ? "No" : `Zone ${flood.zone}${flood.floodway ? ", floodway" : ""}`}
      />
      <Row
        label="Water system"
        sub={
          water === undefined
            ? "Looking up the water service area"
            : !water || water.status === "none"
              ? (water?.note ?? "")
              : `${water.name}${water.modeled ? ". Boundary estimated by EPA" : ""}${water.others.length ? `. Also mapped here: ${water.others.join(", ")}` : ""}`
        }
        value={water === undefined ? "" : water?.status === "system" ? (water.pop ? fmtPeople(water.pop) : "Size not reported") : "None mapped"}
      />
      {pc && (
        <Row
          label="Industrial parcels within 1 mile"
          sub={
            !pc.covered
              ? "Pop Rocks has tax roll parcels for New Jersey and Allegheny County only"
              : pc.nearest
                ? `Nearest: ${pc.nearest.use.toLowerCase()}, ${fmtAcres(pc.nearest.acres)}${pc.nearest.address ? `, ${pc.nearest.address}` : ""}, ${pc.nearest.town}, ${fmtMi(pc.nearest.mi)} away. ${fmtAcres(pc.acres1)} in all`
                : "None on the tax roll within 1 mile"
          }
          value={pc.covered ? String(pc.within1) : "Not loaded"}
        />
      )}
      <Row
        label="EPA brownfields within 1 mile"
        sub={bf?.nearest ? `Nearest: ${bf.nearest.name}, ${bf.nearest.city}, ${fmtMi(bf.nearest.mi)} away. ${bf.within3} within 3 miles` : "None within 3 miles"}
        value={bf ? String(bf.within1) : "n/a"}
      />
      <p className="mt-1 text-[10.5px] leading-snug text-muted-foreground">
        Flood zones from FEMA&apos;s National Flood Hazard Layer. Water service areas from EPA (version 3, 2026); about 4 in 10 are EPA
        estimates, not the utility&apos;s own map. Industrial parcels are from the New Jersey and Allegheny County tax rolls. Brownfields
        are properties assessed or cleaned up with EPA grants: old industrial land that may already have a site study.
      </p>
    </Fold>
  );
}

// Jobs and pay in the county for factory, warehouse and trucking work (BLS QCEW).
function LaborFold({ report, focus }: { report: SiteReport; focus: AssetId }) {
  const l = report.labor;
  const lead = l?.rows.find((r) => r.id === (focus === "factory" || focus === "heavy" ? "manufacturing" : focus === "kitchen" ? "all" : "warehousing"));
  return (
    <Fold title="Jobs and pay in the county" aside={lead?.wage ? <span className="text-[12px] tabular-nums text-foreground">{fmtWage(lead.wage)}</span> : undefined}>
      {l ? (
        <>
          {l.rows.map((r) => (
            <Row
              key={r.id}
              label={r.name}
              sub={
                r.jobs == null || r.wage == null
                  ? "Not published by BLS here: too few employers"
                  : `${fmtWage(r.wage)} on average, ${vsUs(r.wage, r.usWage)}${r.lq != null ? `. ${lqText(r.lq)[0].toUpperCase()}${lqText(r.lq).slice(1)}` : ""}`
              }
              value={r.jobs == null ? "Hidden" : `${fmtJobs(r.jobs)} jobs`}
            />
          ))}
          <p className="mt-1 text-[10.5px] leading-snug text-muted-foreground">
            Private employers in {l.county}, from the BLS Quarterly Census of Employment and Wages, {l.asOf}. Share of jobs compares how much
            of the county&apos;s work is in that industry with the US as a whole.
          </p>
        </>
      ) : (
        <p className="text-[12px] text-muted-foreground">
          No county jobs data for this spot. BLS now reports Connecticut by planning region, which Pop Rocks can&apos;t match to counties yet.
        </p>
      )}
    </Fold>
  );
}

function subLabel(p: SubProps) {
  const what = p.est ? "estimated from line ends" : p.name || "unnamed";
  return `${fmtKv(p.kv)}, ${what}`;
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
        <ZoningCard report={report} focus={focus} />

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


        <Fold title="Utility, price and queue" aside={<span className="text-[12px] tabular-nums text-foreground">{report.utility?.cents ? fmtCents(report.utility.cents) : ""}</span>} open>
          <Row
            label="Utility"
            sub={report.utility ? [report.utility.type, report.utility.others.length ? `Also nearby: ${report.utility.others.join(", ")}` : ""].filter(Boolean).join(". ") : "No service territory found here"}
            value={report.utility?.name ?? "Unknown"}
          />
          <Row
            label="Industrial power price"
            sub={
              !report.utility?.cents
                ? "No price published"
                : report.utility.basis === "s"
                  ? `State average for ${report.utility.priceYear}, this utility only delivers power here`
                  : `This utility's ${report.utility.priceYear} average`
            }
            value={report.utility?.cents ? fmtCents(report.utility.cents) : "n/a"}
          />
          <Row
            label="Waiting to connect in the county"
            sub={
              report.queue
                ? report.queue.projects
                  ? `${report.queue.projects} projects in the queue as of ${report.queue.asOf}, ${fmtMw(report.queue.signedMw)} with signed agreements`
                  : `No active projects as of ${report.queue.asOf}`
                : "County queue not available"
            }
            value={report.queue ? fmtMw(report.queue.mw) : "n/a"}
          />
          <p className="mt-1 text-[10.5px] leading-snug text-muted-foreground">
            Prices from EIA-861. The queue is new generators and batteries waiting for grid studies, from Berkeley Lab. A crowded queue often
            means a busy local grid and slower studies.
          </p>
        </Fold>

        <Fold title="Grid access" aside={<span className="text-[12px] tabular-nums text-foreground">{fmtMi(report.nearestSub?.mi)}</span>} open>
          <Row
            label="Nearest substation"
            sub={report.nearestSub ? subLabel(report.nearestSub.props) : undefined}
            value={fmtMi(report.nearestSub?.mi)}
          />
          <Row
            label="Strongest within 5 mi"
            sub={report.strongestSub ? `${fmtMi(report.strongestSub.mi)} away${report.strongestSub.props.name ? `, ${report.strongestSub.props.name}` : ""}` : "None found"}
            value={report.strongestSub ? fmtKv(report.strongestSub.props.kv) : "n/a"}
          />
          <Row label="Nearest regional line (220 kV+)" sub={report.nearestHv ? fmtKv(report.nearestHv.kv) : undefined} value={fmtMi(report.nearestHv?.mi)} />
          <Row label="Nearest backbone line (345 kV+)" sub={report.nearestEhv ? fmtKv(report.nearestEhv.kv) : undefined} value={fmtMi(report.nearestEhv?.mi)} />
          {report.gas !== undefined && (
            <>
              <Row
                label="Nearest gas pipeline"
                sub={report.gas ? `${report.gas.operator}, ${report.gas.kind}` : "None within 60 miles"}
                value={report.gas ? fmtMi(report.gas.mi) : "Over 60 mi"}
              />
              <p className="mt-1 text-[10.5px] leading-snug text-muted-foreground">
                Gas pipelines are the big interstate and intrastate lines on EIA&apos;s map. The local gas company&apos;s mains are not in public
                data.
              </p>
            </>
          )}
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

        <LandFold report={report} />

        <Fold title="Rail, roads and ports" aside={<span className="text-[12px] tabular-nums text-foreground">{fmtMi(report.rail?.line?.mi ?? report.highway?.mi)}</span>}>
          {report.rail && (
            <>
              <Row
                label="Nearest freight rail"
                sub={report.rail.line ? railLineText(report.rail.line) : "None within 60 miles"}
                value={report.rail.line && report.rail.line.mi <= 60 ? fmtMi(report.rail.line.mi) : "Over 60 mi"}
              />
              {report.rail.terminal && (
                <Row
                  label="Nearest rail to truck terminal"
                  sub={`${report.rail.terminal.name}, ${report.rail.terminal.city} ${report.rail.terminal.state}${report.rail.terminal.railroad ? ` (${report.rail.terminal.railroad.split(/,\s*/).map(railroadName).join(", ")})` : ""}`}
                  value={fmtMi(report.rail.terminal.mi)}
                />
              )}
            </>
          )}
          <Row
            label="Nearest interstate or freeway"
            sub={report.highway?.name || undefined}
            value={report.highway && report.highway.mi <= 60 ? fmtMi(report.highway.mi) : "Over 60 mi"}
          />
          {report.port && (
            <Row
              label="Nearest principal port"
              sub={`${report.port.name}, ranked ${report.port.rank} in the US by cargo (${fmtTons(report.port.tons)} in ${report.port.asOf})`}
              value={report.port.inside ? "In port area" : fmtMi(report.port.mi)}
            />
          )}
          <Row label="Nearest city" sub={report.place ? `${report.place.name}, ${report.place.state}` : undefined} value={fmtMi(report.place?.mi)} />
          <p className="mt-1 text-[10.5px] leading-snug text-muted-foreground">
            Freeways from FHWA&apos;s National Highway System. Ports are the Army Corps of Engineers&apos; 150 principal ports, measured to the
            edge of the area the Corps counts cargo in.
          </p>
        </Fold>
        <LaborFold report={report} focus={focus} />
        <p className="border-t px-4 py-3 text-[10px] leading-snug text-muted-foreground">
          Screening estimate from public data. Substations come from OpenStreetMap, and where it has none they are estimated from where
          transmission lines end. Confirm load capacity with the utility before signing anything.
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
