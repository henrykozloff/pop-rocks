"use client";

import { fmtCap, sameReading } from "@/lib/capacity";
import { plantGroupOf } from "@/lib/constants";
import { zoningVerdict } from "@/lib/answer";
import { fmtJobs, fmtWage, lqText, vsUs } from "@/lib/labor";
import { blindTestText, type BlindTest, type ModelResult, type SiteModel } from "@/lib/model";
import { fmtAcres } from "@/lib/parcels";
import { fmtTons } from "@/lib/ports";
import { railLineText, railroadName } from "@/lib/rail";
import { fmtKv, fmtMi, fmtMw, type SiteReport } from "@/lib/score";
import { capacitySource, modelSource, SRC, tag, zoningSource, type Source } from "@/lib/sources";
import { siteSummary } from "@/lib/summary";
import { useOf, type Need } from "@/lib/uses";
import { VERDICT_TEXT, type BuildingZoning } from "@/lib/zoning";
import { Fold, LinkOut, Note, Row } from "./parts";

// The rest of the site report, closed until someone wants it. Each fold shows its most useful
// number while closed. Anything Pop Rocks doesn't know for this spot is said plainly.

const FAR = 60;
const far = (mi: number | undefined | null) => (mi != null && mi <= FAR ? fmtMi(mi) : `Over ${FAR} mi`);
const upper = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export type SiteModelResult = { model: SiteModel; result: ModelResult; blind: BlindTest | null };

export function Details({ report, need, scored }: { report: SiteReport; need: Need; scored: SiteModelResult | null }) {
  // Jobs and cargo matter to a warehouse or a factory, not to homes or a charging stop
  const industrial = need.use !== "homes" && need.use !== "charging";
  return (
    <div>
      <Words report={report} need={need} />
      <Power report={report} />
      <Land report={report} need={need} />
      <Routes report={report} cargo={industrial} />
      {industrial && <Jobs report={report} />}
      <Scoring report={report} need={need} scored={scored} />
      <ReportSources report={report} scored={scored} />
    </div>
  );
}

function Words({ report, need }: { report: SiteReport; need: Need }) {
  const { power, land } = siteSummary(report, need);
  return (
    <Fold title="In plain words">
      <div className="grid gap-2.5 text-[13.5px] leading-relaxed">
        <p>{power}</p>
        <p>{land}</p>
      </div>
    </Fold>
  );
}

function Power({ report: r }: { report: SiteReport }) {
  const cap = r.capacity, q = r.queue, u = r.utility, strong = r.strongestSub;
  const groups = new Map<string, { name: string; color: string; mw: number }>();
  for (const f of r.gen.byFuel) {
    const g = plantGroupOf(f.fuel);
    const sum = groups.get(g.id) ?? { name: g.name, color: g.color, mw: 0 };
    sum.mw += f.mw;
    groups.set(g.id, sum);
  }
  const mix = [...groups.values()].sort((a, b) => b.mw - a.mw);
  return (
    <Fold title="Power around it" aside={cap ? `${fmtCap(cap.best.mw)} spare` : fmtMw(r.gen.totalMw)}>
      {cap ? (
        <>
          <Row label="Spare on the nearest line" sub={`${cap.nearest.utility.id} ${cap.nearest.circuit}, ${cap.nearest.kv} kV, ${fmtMi(cap.nearest.mi)} away`} value={fmtCap(cap.nearest.mw)} src={tag(capacitySource(cap.nearest.utility))} />
          {!sameReading(cap) && <Row label="Most within half a mile" sub={`${cap.best.circuit}, ${fmtMi(cap.best.mi)} away`} value={fmtCap(cap.best.mw)} src={tag(capacitySource(cap.best.utility))} />}
          {cap.nearest.sub && <Row label="Fed by" sub={cap.nearest.subKv || undefined} value={cap.nearest.sub} />}
        </>
      ) : (
        <Row label="Spare capacity" sub="Only SCE, Con Edison, National Grid and Rhode Island Energy publish it so far" value="Not published" />
      )}
      <Row label="Strongest substation within 5 miles" sub={strong ? `${strong.props.name || "Unnamed"}, ${fmtMi(strong.mi)} away` : undefined} value={strong ? fmtKv(strong.props.kv) : "None"} src={tag(SRC.substations)} />
      <Row label="Nearest 345 kV or stronger line" sub={r.nearestEhv ? fmtKv(r.nearestEhv.kv) : undefined} value={far(r.nearestEhv?.mi)} src={tag(SRC.lines)} />
      <Row
        label="New plants waiting to connect"
        sub={q ? (q.projects ? `${q.projects} projects in the county, ${fmtMw(q.signedMw)} with signed agreements. A long line often means slow studies` : "None in the county") : "No count for this county"}
        value={q ? fmtMw(q.mw) : "Unknown"}
        src={q ? `Berkeley Lab, ${q.asOf}` : undefined}
      />
      {u && u.others.length > 0 && <Row label="Other utilities drawn here" sub={u.others.join(", ")} value="" />}
      {r.gas !== undefined && <Row label="Nearest gas pipeline" sub={r.gas ? `${r.gas.operator}, ${r.gas.kind}. Local mains aren't in public data` : undefined} value={far(r.gas?.mi)} src={tag(SRC.gas)} />}

      {r.gen.totalMw > 0 && (
        <div className="mt-3">
          <div className="flex justify-between text-[13px]">
            <span>What makes the power within {r.radiusMi} miles</span>
            <span className="num font-semibold">{fmtMw(r.gen.totalMw)}</span>
          </div>
          <div className="mt-2 flex h-2.5 gap-0.5 overflow-hidden rounded-full">
            {mix.map((g) => (
              <div key={g.name} className="rounded-full" style={{ width: `${(g.mw / r.gen.totalMw) * 100}%`, background: g.color }} />
            ))}
          </div>
          <div className="mt-2 grid gap-1">
            {mix.map((g) => (
              <div key={g.name} className="flex items-center gap-2 text-[12px]">
                <span className="size-2 rounded-full" style={{ background: g.color }} />
                <span className="flex-1 text-muted-foreground">{g.name}</span>
                <span className="num">{fmtMw(g.mw)}</span>
              </div>
            ))}
          </div>
          <Note className="mt-3 mb-1">The biggest ones</Note>
          {r.gen.top.map((p) => (
            <div key={`${p.id}${p.fuel}`} className="flex gap-3 py-0.5 text-[12.5px]">
              <span className="min-w-0 flex-1 truncate">{p.name}</span>
              <span className="num text-muted-foreground">{fmtMi(p.mi)}</span>
              <span className="num w-16 text-right">{fmtMw(p.mw)}</span>
            </div>
          ))}
          <Note className="mt-1.5">From {tag(SRC.plants)}. Rooftop solar isn&apos;t included.</Note>
        </div>
      )}
    </Fold>
  );
}

const ZONED: [BuildingZoning, string][] = [
  ["warehouse", "Warehouse"],
  ["fleet", "Truck depot"],
  ["factory", "Factory"],
  ["heavy", "Heavy industry"],
];

function Land({ report: r, need }: { report: SiteReport; need: Need }) {
  const { zoning: z, flood: f, water: w, parcels: pc, brownfields: bf } = r;
  const verdict = zoningVerdict(z, need);
  const looking = "Looking it up";
  return (
    <Fold title="The land" aside={f?.status === "in" ? `Flood zone ${f.zone}` : verdict ? VERDICT_TEXT[verdict] : undefined}>
      {!z ? (
        <Row label="Zoning" value={looking} />
      ) : z.status !== "district" ? (
        <Row label="Zoning" sub={z.note} value={z.status === "unzoned" ? "None" : "No map"} />
      ) : (
        <>
          <Row label="Zoning" sub={`${z.meaning !== z.code ? `${z.meaning}, ` : ""}${z.cls} district`} value={z.code} src={tag(zoningSource(z))} />
          <div className="my-1 grid grid-cols-2 gap-x-5 gap-y-1 text-[12px]">
            {ZONED.map(([id, name]) => (
              <div key={id} className="flex justify-between gap-2">
                <span className="text-muted-foreground">{name}</span>
                <span>{VERDICT_TEXT[z.verdicts[id] ?? "check"]}</span>
              </div>
            ))}
          </div>
          <Note className="mb-2">
            From the <LinkOut href={z.url}>city&apos;s own map</LinkOut>.{z.verified ? "" : " What each district allows is Pop Rocks' reading, not checked by the city."}
          </Note>
        </>
      )}
      <Row
        label="100 year flood zone"
        sub={!f ? undefined : f.status === "in" ? f.text : f.status === "none" ? "Pop Rocks has FEMA maps for ten metro areas. Check FEMA's map for this spot" : `Outside the zones on FEMA's ${f.market} map`}
        value={!f ? looking : f.status === "in" ? `Zone ${f.zone}` : f.status === "none" ? "No map" : "No"}
        src={f && f.status !== "none" ? tag(SRC.flood) : undefined}
      />
      <Row
        label="Water system"
        sub={!w ? undefined : w.status === "system" ? `${w.name}${w.modeled ? ". EPA estimated the boundary" : ""}` : w.note}
        value={!w ? looking : w.status === "system" ? (w.pop ? `${w.pop >= 1e6 ? `${(w.pop / 1e6).toFixed(1)}M` : w.pop.toLocaleString("en-US")} people` : "Mapped") : "None mapped"}
        src={w?.status === "system" ? tag(SRC.water) : undefined}
      />
      {pc?.covered && (
        <Row
          label="Industrial parcels within a mile"
          sub={pc.nearest ? `Nearest: ${[`${pc.nearest.use.toLowerCase()} of ${fmtAcres(pc.nearest.acres)}`, pc.nearest.address, pc.nearest.town].filter(Boolean).join(", ")}, ${fmtMi(pc.nearest.mi)} away` : undefined}
          value={String(pc.within1)}
          src={tag(SRC.parcels)}
        />
      )}
      {bf && (
        <Row
          label="Brownfields within a mile"
          sub={bf.nearest ? `Old industrial land studied with EPA money. Nearest: ${bf.nearest.name}, ${fmtMi(bf.nearest.mi)} away` : "None within 3 miles"}
          value={String(bf.within1)}
          src={tag(SRC.brownfields)}
        />
      )}
    </Fold>
  );
}

function Routes({ report: r, cargo }: { report: SiteReport; cargo: boolean }) {
  const line = r.rail?.line, term = r.rail?.terminal, port = r.port;
  return (
    <Fold title={cargo ? "Roads, rail and ports" : "Roads"} aside={far(r.highway?.mi)}>
      <Row label="Nearest freeway" sub={r.highway?.name || undefined} value={far(r.highway?.mi)} src={tag(SRC.highways)} />
      {r.place && <Row label="Nearest town" sub={`${r.place.name}, ${r.place.state}`} value={fmtMi(r.place.mi)} src={tag(SRC.towns)} />}
      {cargo && r.rail && <Row label="Nearest freight rail" sub={line && line.mi <= FAR ? upper(railLineText(line)) : undefined} value={far(line?.mi)} src={tag(SRC.rail)} />}
      {cargo && term && (
        <Row
          label="Nearest rail to truck terminal"
          sub={`${term.name.includes(term.city) ? term.name : `${term.name}, ${term.city} ${term.state}`}${term.railroad ? ` (${term.railroad.split(/,\s*/).map(railroadName).join(", ")})` : ""}`}
          value={fmtMi(term.mi)}
          src={tag(SRC.rail)}
        />
      )}
      {cargo && port && <Row label="Nearest big port" sub={`${port.name}, number ${port.rank} in the US with ${fmtTons(port.tons)} of cargo`} value={port.inside ? "In the port area" : fmtMi(port.mi)} src={`Army Corps, ${port.asOf}`} />}
    </Fold>
  );
}

function Jobs({ report: r }: { report: SiteReport }) {
  const l = r.labor;
  return (
    <Fold title="Jobs and pay in the county">
      {l ? (
        l.rows.map((j) => (
          <Row
            key={j.id}
            label={j.name}
            sub={j.jobs == null || j.wage == null ? "Hidden by BLS because there are too few employers" : `${fmtWage(j.wage)} on average, ${vsUs(j.wage, j.usWage)}${j.lq != null ? `. ${upper(lqText(j.lq))}` : ""}`}
            value={j.jobs == null ? "Hidden" : `${fmtJobs(j.jobs)} jobs`}
            src={`BLS QCEW, ${l.asOf}`}
          />
        ))
      ) : (
        <Note>No county jobs data for this spot. BLS now reports Connecticut by planning region, which doesn&apos;t match county lines.</Note>
      )}
    </Fold>
  );
}

function Bar({ share }: { share: number }) {
  return (
    <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-muted">
      <div className="h-full rounded-full bg-primary" style={{ width: `${share * 100}%` }} />
    </div>
  );
}

// What each site model learned from
const LEARNED: Record<string, string> = { "data center": "real data center sites", warehouse: "real warehouses and truck terminals", factory: "real factories" };

function Scoring({ report: r, need, scored }: { report: SiteReport; need: Need; scored: SiteModelResult | null }) {
  return (
    <Fold title="How this was scored" aside={`${r.score} of 100`}>
      <Note className="mb-3">The grid score adds up four things you can check yourself. It shows how strong the grid is here, not how much of it is free.</Note>
      <div className="grid gap-3">
        {r.parts.map((p) => (
          <div key={p.key}>
            <div className="flex justify-between text-[13px]">
              <span>{p.label}</span>
              <span className="num">
                {Math.round(p.points)} <span className="text-faint">of {p.max}</span>
              </span>
            </div>
            <Bar share={p.points / p.max} />
            <Note className="mt-1">{p.detail}.</Note>
          </div>
        ))}
      </div>
      {scored ? (
        <div className="mt-5">
          <div className="flex justify-between text-[13px]">
            <span>Looks like land people have built on</span>
            <span className="num">
              {scored.result.percentile} <span className="text-faint">of 100</span>
            </span>
          </div>
          <Bar share={scored.result.percentile / 100} />
          <Note className="mt-1.5">
            A model trained on {LEARNED[scored.model.kind ?? "data center"]} rates this spot above {scored.result.percentile}% of the land around them.
            {scored.blind && ` In a blind test, ${blindTestText(scored.blind)}.`}
          </Note>
          <div className="mt-2.5 grid gap-1">
            {scored.result.factors.slice(0, 4).map((f) => (
              <div key={f.feature} className="flex gap-3 text-[12.5px]">
                <span className="min-w-0 flex-1 truncate">{f.label}</span>
                <span className="num">{f.value}</span>
                <span className={f.effect >= 0 ? "w-10 text-right text-primary" : "w-10 text-right text-coral"}>{f.effect >= 0 ? "Helps" : "Hurts"}</span>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <Note className="mt-4">There is no site model for {useOf(need.use).name.toLowerCase()}, so only the grid decides the answer.</Note>
      )}
    </Fold>
  );
}

function ReportSources({ report: r, scored }: { report: SiteReport; scored: SiteModelResult | null }) {
  const all: (Source | null | false | undefined)[] = [
    SRC.substations,
    SRC.lines,
    SRC.plants,
    r.capacity && capacitySource(r.capacity.nearest.utility),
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
    SRC.towns,
    SRC.places,
    scored && modelSource(scored.model),
  ];
  const list = all.filter((s): s is Source => !!s);
  return (
    <Fold title="Sources for this report" aside={String(list.length)}>
      <div className="grid gap-1.5">
        {list.map((s) => (
          <a key={s.name} href={s.url} target="_blank" rel="noreferrer" className="group/s flex items-baseline gap-4 text-[12.5px] leading-snug">
            <span className="min-w-0 flex-1 text-muted-foreground group-hover/s:text-foreground">{s.name}</span>
            <span className="num shrink-0 text-faint">{s.asOf}</span>
          </a>
        ))}
      </div>
    </Fold>
  );
}
