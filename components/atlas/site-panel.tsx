"use client";

import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { plantGroupOf } from "@/lib/constants";
import { ASSETS, BUILDINGS, assetFits, bestFit, type AssetId, type FitLevel } from "@/lib/fit";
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
import type { BlindTest, ModelResult, SiteModel } from "@/lib/model";
import { SRC, capacitySource, modelSource, tag, zoningSource, type Source } from "@/lib/sources";
import { ModelCard, SummaryCard } from "./site-intel";
import { Fold, Heading } from "./parts";

// Carolina blue when the grid is ready, amber when it might be, coral when it likely isn't.
const gradeColor: Record<SiteReport["grade"], string> = {
  Excellent: "#4b9cd3",
  Strong: "#4b9cd3",
  Moderate: "#f2b544",
  Weak: "#ee6c4d",
};

// The power score as a round gauge with a rounded end
function ScoreRing({ score, grade }: { score: number; grade: SiteReport["grade"] }) {
  const r = 38, c = 2 * Math.PI * r; // drawn in an 88 unit box
  return (
    <div className="relative size-[88px] shrink-0">
      <svg viewBox="0 0 88 88" className="size-full -rotate-90">
        <circle cx="44" cy="44" r={r} fill="none" stroke="var(--border)" strokeWidth="7" />
        <circle
          cx="44" cy="44" r={r} fill="none" stroke={gradeColor[grade]} strokeWidth="7" strokeLinecap="round"
          strokeDasharray={`${(score / 100) * c} ${c}`} style={{ transition: "stroke-dasharray .6s ease" }}
        />
      </svg>
      <div className="absolute inset-0 grid place-content-center text-center">
        <span className="num text-[26px] leading-none font-semibold">{score}</span>
        <span className="mt-1 text-[10.5px] leading-none text-faint">of 100</span>
      </div>
    </div>
  );
}

// One fact: what it is on the left, the number on the right with its source and date under it.
function Row({ label, value, sub, src }: { label: string; value: string; sub?: string; src?: string }) {
  return (
    <div className="flex items-start gap-2.5 py-1.5">
      <div className="min-w-0 flex-1">
        <div className="text-[12px] text-muted-foreground">{label}</div>
        {sub && <div className="truncate text-[11px] text-muted-foreground/70">{sub}</div>}
      </div>
      <div className="text-right">
        <div className="text-[13px] font-medium tabular-nums whitespace-nowrap">{value}</div>
        {src && <div className="text-[10px] whitespace-nowrap text-faint">{src}</div>}
      </div>
    </div>
  );
}

const levelStyle: Record<FitLevel, { label: string; text: string; bar: string }> = {
  good: { label: "Good fit", text: "text-primary", bar: "bg-primary" },
  maybe: { label: "Possible", text: "text-amber", bar: "bg-amber" },
  poor: { label: "Unlikely", text: "text-faint", bar: "bg-border" },
};

// The answer for the building you picked, with the score, the reason and the site model in one block.
const ANSWER: Record<FitLevel, { text: string; cls: string }> = {
  good: { text: "Likely yes", cls: "text-primary" },
  maybe: { text: "Possibly", cls: "text-amber" },
  poor: { text: "Unlikely", cls: "text-coral" },
};

function Hero({ report, model, result, focus }: { report: SiteReport; model: SiteModel; result: ModelResult | null; focus: AssetId }) {
  const fits = assetFits(report);
  const asset = ASSETS.find((a) => a.id === focus)!;
  const mine = fits.find((f) => f.id === focus)!;
  const best = bestFit(fits.filter((f) => f.id !== "kitchen"));
  return (
    <div className="mx-4 rounded-xl bg-secondary/80 p-4">
      <div className="mb-3 text-[12px] text-muted-foreground">
        Can the grid here power a {asset.name.toLowerCase()} <span className="num">({asset.load})</span>?
      </div>
      <div className="flex items-center gap-4">
        <ScoreRing score={report.score} grade={report.grade} />
        <div className="min-w-0 flex-1">
          <div className={cn("text-[21px] leading-tight font-semibold", ANSWER[mine.level].cls)}>{ANSWER[mine.level].text}</div>
          <div className="mt-0.5 text-[12px] leading-snug text-muted-foreground">{mine.reason}</div>
          <div className="mt-1 text-[10px] text-faint">
            Power score <span className="num">{report.score}</span>, {report.grade.toLowerCase()}.{" "}
            {best && best.asset.id !== focus ? `Biggest it can likely carry: ${best.level === "good" ? "a" : "maybe a"} ${best.asset.name.toLowerCase()}. ` : ""}
            From OSM, HIFLD and {tag(SRC.plants)}
          </div>
          {result ? <ModelCard model={model} result={result} compact /> : <div className="mt-3 text-[11px] text-faint">Site model not loaded</div>}
        </div>
      </div>
    </div>
  );
}

// One rounded bar per building type: blue for a good fit, amber for possible.
function FitLadder({ report, focus }: { report: SiteReport; focus: AssetId }) {
  const fits = assetFits(report);
  return (
    <section className="px-5 pt-5">
      <Heading right="Rule of thumb" className="mb-2.5">
        Fit by building
      </Heading>
      <div className="grid grid-cols-4 gap-1.5">
        {BUILDINGS.map((a) => {
          const f = fits.find((x) => x.id === a.id)!;
          return (
            <div key={a.id} title={f.reason}>
              <div className={cn("h-1.5 rounded-full", levelStyle[f.level].bar)} />
              <div className={cn("mt-2 truncate text-[12px]", a.id === focus ? "font-semibold text-foreground" : "text-foreground/85")}>{a.name}</div>
              <div className={cn("text-[11px]", levelStyle[f.level].text)}>{levelStyle[f.level].label}</div>
            </div>
          );
        })}
      </div>
      <p className="mt-3 text-[10.5px] leading-snug text-faint">Rules of thumb from typical loads. The utility confirms real capacity.</p>
    </section>
  );
}

// Four distances an analyst asks for first
function Figures({ report }: { report: SiteReport }) {
  const far = (mi: number | undefined) => (mi != null && mi > 60 ? "60+ mi" : fmtMi(mi));
  const items = [
    { value: fmtMi(report.nearestSub?.mi), label: "Substation", sub: report.nearestSub ? fmtKv(report.nearestSub.props.kv) : "", src: "OSM, Dec 2026" },
    { value: fmtMi(report.nearestHv?.mi), label: "Power line", sub: report.nearestHv ? `${fmtKv(report.nearestHv.kv)}` : "220 kV+", src: "HIFLD, undated" },
    { value: far(report.highway?.mi), label: "Freeway", sub: report.highway?.name ?? "", src: "FHWA, 2025" },
    { value: report.rail ? far(report.rail.line?.mi ?? Infinity) : "n/a", label: "Freight rail", sub: report.rail?.line ? railroadName(report.rail.line.owner) : "", src: "BTS, Oct 2026" },
  ];
  return (
    <section className="mx-5 mt-5 grid grid-cols-4 border-y py-3">
      {items.map((it, i) => (
        <div key={it.label} className={cn("min-w-0", i > 0 && "border-l pl-3")}>
          <div className="num truncate text-[18px] leading-none font-semibold">{it.value}</div>
          <div className="mt-1.5 text-[11px] text-muted-foreground">{it.label}</div>
          <div className="truncate text-[10.5px] text-faint" title={it.sub}>
            {it.sub || " "}
          </div>
          <div className="mt-1 truncate text-[10px] text-faint/80" title={it.src}>
            {it.src}
          </div>
        </div>
      ))}
    </section>
  );
}

function capColor(mw: number) {
  return mw < 1 ? "#ee6c4d" : mw < 5 ? "#f2b544" : "#4b9cd3";
}

// Spare capacity on the nearest line, where the utility publishes it. Elsewhere, say so plainly.
function CapacityCard({ report }: { report: SiteReport }) {
  const cap = report.capacity;
  return (
    <section className="px-5 pt-5">
      <Heading right={report.utility?.name} className="mb-1.5">
        Spare capacity
      </Heading>
      {!cap ? (
        <>
          <p className="text-[13px]">
            <span className="font-semibold text-amber">Not published</span> for this spot.
          </p>
          <p className="mt-1 text-[11px] leading-snug text-muted-foreground">
            Pop Rocks has line by line capacity for SCE, Con Edison, National Grid (upstate New York and Massachusetts) and Rhode Island Energy so far. Here, the
            utility&apos;s load study is the only way to know.
          </p>
        </>
      ) : (
        <>
          <div className="flex items-baseline gap-2">
            <span className="num text-[22px] leading-none font-semibold whitespace-nowrap" style={{ color: capColor(cap.nearest.mw) }}>
              {fmtCap(cap.nearest.mw)}
            </span>
            <span className="text-[12px] text-muted-foreground">of new load the nearest {cap.nearest.utility.id} line can take</span>
          </div>
          <div className="mt-0.5 text-[10px] text-faint">{tag(capacitySource(cap.nearest.utility))}</div>
          <div className="mt-2">
            <Row label="Line" sub={`${cap.nearest.kv} kV, ${fmtMi(cap.nearest.mi)} away`} value={cap.nearest.circuit} />
            {cap.nearest.sub && <Row label="Fed by substation" sub={cap.nearest.subKv || undefined} value={cap.nearest.sub} />}
            <Row
              label="Most within half a mile"
              sub={cap.best.circuit === cap.nearest.circuit && cap.best.mi === cap.nearest.mi ? "Same line" : `${cap.best.circuit}, ${fmtMi(cap.best.mi)} away`}
              value={fmtCap(cap.best.mw)}
              src={tag(capacitySource(cap.best.utility))}
            />
          </div>
          <p className="mt-1 text-[10.5px] leading-snug text-muted-foreground">
            From {cap.nearest.utility.source}. The utility says it is for information only, and a load study confirms it.
          </p>
        </>
      )}
    </section>
  );
}

const verdictCls: Record<Verdict, string> = {
  allowed: "text-primary",
  conditional: "text-amber",
  "not allowed": "text-coral",
  unlikely: "text-coral",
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
  if (z === null) return null;
  return (
    <section className="px-5 pt-5">
      <Heading right={z?.status === "district" ? tag(zoningSource(z)) : undefined} className="mb-1.5">
        Zoning
      </Heading>
      {z === undefined ? (
        <p className="text-[12px] text-muted-foreground">Looking up the zoning district</p>
      ) : z.status !== "district" ? (
        <p className="text-[12px] leading-snug">{z.note}</p>
      ) : (
        <>
          <div className="text-[15px] font-semibold">
            {z.code}
            {z.meaning && z.meaning !== z.code && <span className="font-normal text-muted-foreground">, {z.meaning}</span>}
          </div>
          <div className="text-[11px] text-muted-foreground">{z.cls[0].toUpperCase() + z.cls.slice(1)} district</div>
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
            , {zoningSource(z).asOf}.{z.verified ? "" : " The uses are Pop Rocks' reading of the district and are not yet checked against the city's zoning code."}
          </p>
        </>
      )}
    </section>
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
              ? "Pop Rocks has FEMA flood maps for the ten preset markets only. Check FEMA's map for this spot."
              : flood.status === "out"
                ? `Outside the mapped 100 year zones in FEMA's ${flood.market} maps`
                : flood.text
        }
        value={flood === undefined ? "" : !flood || flood.status === "none" ? "Not loaded" : flood.status === "out" ? "No" : `Zone ${flood.zone}${flood.floodway ? ", floodway" : ""}`}
        src={flood && flood.status !== "none" ? tag(SRC.flood) : undefined}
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
        src={water ? tag(SRC.water) : undefined}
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
          src={pc.covered ? tag(SRC.parcels) : undefined}
        />
      )}
      <Row
        label="EPA brownfields within 1 mile"
        sub={bf?.nearest ? `Nearest: ${bf.nearest.name}, ${bf.nearest.city}, ${fmtMi(bf.nearest.mi)} away. ${bf.within3} within 3 miles` : "None within 3 miles"}
        value={bf ? String(bf.within1) : "n/a"}
        src={bf ? tag(SRC.brownfields) : undefined}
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
              src={`BLS QCEW, ${l.asOf}`}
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

// The data behind each part of the power score
const PART_SOURCE: Record<string, string> = {
  sub: tag(SRC.substations),
  kv: tag(SRC.substations),
  hv: tag(SRC.lines),
  gen: tag(SRC.plants),
};

function subLabel(p: SubProps) {
  const what = p.est ? "estimated from line ends" : p.name || "unnamed";
  return `${fmtKv(p.kv)}, ${what}`;
}


// Every source behind this report, once each, with its date and a link.
function reportSources(report: SiteReport, model: SiteModel): Source[] {
  const r = report;
  const list: (Source | null | false | undefined)[] = [
    SRC.substations,
    SRC.lines,
    SRC.plants,
    r.capacity && capacitySource(r.capacity.nearest.utility),
    r.capacity && capacitySource(r.capacity.best.utility),
    r.zoning?.status === "district" && zoningSource(r.zoning),
    r.utility && SRC.utility,
    r.utility?.cents ? { ...SRC.price, asOf: r.utility.priceYear } : null,
    r.queue && { ...SRC.queue, asOf: r.queue.asOf },
    r.flood && r.flood.status !== "none" && SRC.flood,
    r.water?.status === "system" && SRC.water,
    r.rail && SRC.rail,
    r.highway && SRC.highways,
    r.port && { ...SRC.ports, asOf: r.port.asOf },
    r.gas !== undefined && SRC.gas,
    r.brownfields && SRC.brownfields,
    r.parcels?.covered && SRC.parcels,
    r.labor && { ...SRC.labor, asOf: r.labor.asOf },
    SRC.places,
    modelSource(model),
  ];
  const seen = new Set<string>();
  return list.filter((x): x is Source => !!x && !seen.has(x.name) && !!seen.add(x.name));
}

function SourcesFold({ report, model }: { report: SiteReport; model: SiteModel }) {
  const list = reportSources(report, model);
  return (
    <Fold title="Sources for this report" aside={<span className="num text-[12px] text-foreground">{list.length}</span>}>
      <div className="grid gap-1.5">
        {list.map((x) => (
          <a key={x.name} href={x.url} target="_blank" rel="noreferrer" className="group/s flex items-baseline gap-3 text-[12px] leading-snug">
            <span className="min-w-0 flex-1 text-muted-foreground group-hover/s:text-foreground">{x.name}</span>
            <span className="num shrink-0 text-faint">{x.asOf}</span>
          </a>
        ))}
      </div>
      <p className="mt-2.5 text-[10.5px] leading-snug text-faint">
        Every figure in this report names its source and date. All of it is public data; the full list with download links is in the
        project&apos;s data manifest. Pop Rocks says so where a source has no date or no data, instead of guessing.
      </p>
    </Fold>
  );
}

export function SitePanel({ report, model, result, blind, name, focus, saved, onSave, onClose, radius, setRadius }: { report: SiteReport; model: SiteModel; result: ModelResult | null; blind: BlindTest | null; name?: string; focus: AssetId; saved: boolean; onSave: () => void; onClose: () => void; radius: number; setRadius: (r: number) => void }) {
  const title = name ?? placeLabel(report);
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
    <aside className="pointer-events-auto absolute top-16 right-3 bottom-3 z-20 flex w-[408px] flex-col overflow-hidden rounded-2xl border bg-card/[0.86] shadow-[0_14px_40px_rgb(0_0_0/0.45)] backdrop-blur-xl animate-in slide-in-from-right-4 fade-in-0 duration-300">
      <div className="flex items-start gap-2 px-5 pt-4 pb-4">
        <div className="min-w-0 flex-1">
          <div className="text-[11px] font-semibold text-muted-foreground">Site report</div>
          <h2 className="mt-0.5 truncate text-[19px] leading-tight font-semibold">{title}</h2>
          <div className="mt-0.5 flex gap-3 text-[11px] text-muted-foreground">
            <span className="truncate">{report.county ?? "County not found"}</span>
            <span className="num shrink-0 text-faint">
              {report.lat.toFixed(4)}, {report.lon.toFixed(4)}
            </span>
          </div>
        </div>
        <button onClick={onClose} aria-label="Close site report" className="pt-0.5 text-[12px] text-muted-foreground hover:text-foreground">
          Close
        </button>
      </div>
      <ScrollArea className="min-h-0 flex-1">
        <Hero report={report} model={model} result={result} focus={focus} />
        <FitLadder report={report} focus={focus} />
        <Figures report={report} />
        <CapacityCard report={report} />
        <ZoningCard report={report} focus={focus} />

        <div className="mt-5 border-t">
          <SummaryCard title={title} report={report} result={result} focus={focus} />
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
                <div className="mt-1 text-[10.5px] text-muted-foreground">
                  {p.detail}. <span className="text-faint">{PART_SOURCE[p.key]}</span>
                </div>
              </div>
            ))}
          </div>
        </Fold>
        {result && (
          <Fold title="Why the model rates it this way">
            <ModelCard model={model} result={result} blind={blind} />
          </Fold>
        )}


        <Fold title="Utility, price and queue" aside={<span className="text-[12px] tabular-nums text-foreground">{report.utility?.cents ? fmtCents(report.utility.cents) : ""}</span>} open>
          <Row
            label="Utility"
            sub={report.utility ? [report.utility.type, report.utility.others.length ? `Also nearby: ${report.utility.others.join(", ")}` : ""].filter(Boolean).join(". ") : "No service territory found here"}
            value={report.utility?.name ?? "Unknown"}
            src={report.utility ? tag(SRC.utility) : undefined}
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
            src={report.utility?.cents ? `EIA-861, ${report.utility.priceYear}` : undefined}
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
            src={report.queue ? `Berkeley Lab, ${report.queue.asOf}` : undefined}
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
            src={tag(SRC.substations)}
          />
          <Row
            label="Strongest within 5 mi"
            sub={report.strongestSub ? `${fmtMi(report.strongestSub.mi)} away${report.strongestSub.props.name ? `, ${report.strongestSub.props.name}` : ""}` : "None found"}
            value={report.strongestSub ? fmtKv(report.strongestSub.props.kv) : "n/a"}
            src={tag(SRC.substations)}
          />
          <Row label="Nearest regional line (220 kV+)" sub={report.nearestHv ? fmtKv(report.nearestHv.kv) : undefined} value={fmtMi(report.nearestHv?.mi)} src={tag(SRC.lines)} />
          <Row label="Nearest backbone line (345 kV+)" sub={report.nearestEhv ? fmtKv(report.nearestEhv.kv) : undefined} value={fmtMi(report.nearestEhv?.mi)} src={tag(SRC.lines)} />
          {report.gas !== undefined && (
            <>
              <Row
                label="Nearest gas pipeline"
                sub={report.gas ? `${report.gas.operator}, ${report.gas.kind}` : "None within 60 miles"}
                value={report.gas ? fmtMi(report.gas.mi) : "Over 60 mi"}
                src={tag(SRC.gas)}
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
              <div className="mt-1 text-[11px] text-muted-foreground">
                {report.gen.count} plants in range. Capacity from {tag(SRC.plants)}
              </div>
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
                src={tag(SRC.rail)}
              />
              {report.rail.terminal && (
                <Row
                  label="Nearest rail to truck terminal"
                  sub={`${report.rail.terminal.name}, ${report.rail.terminal.city} ${report.rail.terminal.state}${report.rail.terminal.railroad ? ` (${report.rail.terminal.railroad.split(/,\s*/).map(railroadName).join(", ")})` : ""}`}
                  value={fmtMi(report.rail.terminal.mi)}
                  src={tag(SRC.rail)}
                />
              )}
            </>
          )}
          <Row
            label="Nearest interstate or freeway"
            sub={report.highway?.name || undefined}
            value={report.highway && report.highway.mi <= 60 ? fmtMi(report.highway.mi) : "Over 60 mi"}
            src={tag(SRC.highways)}
          />
          {report.port && (
            <Row
              label="Nearest principal port"
              sub={`${report.port.name}, ranked ${report.port.rank} in the US by cargo (${fmtTons(report.port.tons)} in ${report.port.asOf})`}
              value={report.port.inside ? "In port area" : fmtMi(report.port.mi)}
              src={`Army Corps, ${report.port.asOf}`}
            />
          )}
          <Row label="Nearest city" sub={report.place ? `${report.place.name}, ${report.place.state}` : undefined} value={fmtMi(report.place?.mi)} src={tag(SRC.places)} />
          <p className="mt-1 text-[10.5px] leading-snug text-muted-foreground">
            Freeways from FHWA&apos;s National Highway System. Ports are the Army Corps of Engineers&apos; 150 principal ports, measured to the
            edge of the area the Corps counts cargo in.
          </p>
        </Fold>
        <LaborFold report={report} focus={focus} />
        <SourcesFold report={report} model={model} />
        <p className="border-t px-5 py-3 text-[10px] leading-snug text-muted-foreground">
          Screening estimate from public data. Substations come from OpenStreetMap, and where it has none they are estimated from where
          transmission lines end. Confirm load capacity with the utility before signing anything.
        </p>
      </ScrollArea>
      <div className="border-t p-3">
        <Button className="h-10 w-full rounded-[10px]" variant={saved ? "secondary" : "default"} onClick={onSave}>
          {saved ? "On shortlist" : "Add to shortlist"}
        </Button>
      </div>
    </aside>
  );
}
