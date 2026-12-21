import type { ModelResult } from "./model";
import { countyText } from "./places";
import { fmtKv, fmtMi, fmtMw, placeLabel, type SiteReport, type SubHit } from "./score";
import { answerFor, LEVEL_TEXT, supplySub, zoningVerdict, type Level } from "./answer";
import { fmtNeed, needText, useOf, USES, type Need } from "./uses";
import type { Spot } from "./spots";
import { fmtCap, sameReading } from "./capacity";
import { fmtCents } from "./grid-context";
import { VERDICT_TEXT, zoningLine } from "./zoning";
import { railLineText } from "./rail";
import { portText } from "./ports";
import { laborLine } from "./labor";
import { parcelLine } from "./parcels";

// The site summary and the plain facts behind it, written straight from the data.
// Every number comes from the site report, with its source and date, so nothing is guessed.

// The same name inside a sentence: "in Dallas, TX", "6 mi SE of Dallas, TX", "at 40.000, -100.000"
export function whereText(r: SiteReport) {
  return r.place || r.county ? placeLabel(r).replace(/^(In|Near) /, (w) => w.toLowerCase()) : `at ${placeLabel(r)}`;
}

// What each model compares a site against, in plain words.
const MODEL_PEERS: Record<string, [string, string]> = {
  "data center": ["Data center", "real data center sites"],
  warehouse: ["Warehouse and depot", "real warehouses and truck terminals"],
  factory: ["Factory", "real factories"],
};

function subFact(r: SiteReport) {
  const s = r.nearestSub;
  if (!s) return "Nearest substation: none found";
  const what = s.props.est ? "estimated from where lines end" : s.props.name ? `${s.props.name}, from OpenStreetMap` : "unnamed, from OpenStreetMap";
  return `Nearest substation: ${fmtMi(s.mi)} away, ${fmtKv(s.props.kv)}, ${what} (December 2026)`;
}

export function utilityLine(r: SiteReport) {
  const u = r.utility;
  if (!u) return "Utility: no service territory found here";
  const price = u.cents
    ? `industrial power price ${fmtCents(u.cents)} (${u.basis === "s" ? `state average for ${u.priceYear}, no price of its own published` : `this utility's ${u.priceYear} average`}, EIA-861)`
    : "no industrial price published";
  return `Utility: ${u.sure ? "" : "most likely "}${u.name} (${u.legal ? `legally ${u.legal}, ` : ""}${u.type.toLowerCase()})${u.others.length ? `, also with territory here: ${u.others.join(", ")}` : ""}; ${price}`;
}

export function queueLine(r: SiteReport) {
  const q = r.queue;
  if (!q) return "";
  const county = r.county ? countyText(r.county) : "the county";
  if (!q.projects) return `Interconnection queue in ${county}: no active generator or battery projects as of ${q.asOf}`;
  const mix = (["solar", "storage", "wind", "gas", "other"] as const)
    .filter((k) => q[k] > 0)
    .sort((a, b) => q[b] - q[a])
    .map((k) => `${k === "storage" ? "batteries" : k} ${fmtMw(q[k])}`)
    .join(", ");
  return `Interconnection queue in ${county}: ${q.projects} active projects, ${fmtMw(q.mw)} of generators and batteries waiting (${mix}), ${fmtMw(q.signedMw)} with signed agreements, as of ${q.asOf} (Berkeley Lab)`;
}

// Freight rail and the nearest rail to truck terminal (BTS/FRA).
export function railLine(r: SiteReport) {
  const l = r.rail?.line, t = r.rail?.terminal;
  if (!r.rail) return "";
  const line = l && l.mi <= 60 ? `nearest freight rail ${fmtMi(l.mi)} away (${railLineText(l)})` : "no freight rail within 60 miles";
  const term = t ? `; nearest rail to truck terminal ${t.name} in ${t.city} ${t.state}, ${fmtMi(t.mi)} away` : "";
  return `Rail (BTS/FRA, October 2026): ${line}${term}`;
}

// FEMA flood zone, from the market flood maps (only the ten preset markets).
export function floodLine(r: SiteReport) {
  const f = r.flood;
  if (!f || f.status === "none") return "Flood zone: no FEMA flood map loaded for this spot, needs checking";
  if (f.status === "out") return `Flood zone: outside FEMA's mapped 100 year flood zones (${f.market} maps, December 2026)`;
  return `Flood zone (FEMA, December 2026): inside 100 year flood zone ${f.zone}${f.floodway ? ", in the floodway" : ""}. ${f.text}`;
}

// Interstates and freeways (FHWA National Highway System).
export function highwayLine(r: SiteReport) {
  const h = r.highway;
  if (!h || h.mi > 60) return "Nearest interstate or freeway (FHWA, 2025): over 60 miles away";
  return `Nearest interstate or freeway (FHWA, 2025): ${fmtMi(h.mi)}${h.name ? `, ${h.name}` : ""}`;
}

// The nearest of the 150 principal ports (Army Corps of Engineers), to the edge of its port area.
export function portLine(r: SiteReport) {
  const p = r.port;
  if (!p) return "";
  return `Nearest principal port (Army Corps of Engineers): ${portText(p)}, ${p.inside ? "the site is inside its port area" : `${fmtMi(p.mi)} to the edge of its port area`}`;
}

// The nearest interstate or intrastate gas pipeline (EIA). Not the local gas company's mains.
export function gasLine(r: SiteReport) {
  const g = r.gas;
  if (g === undefined) return "";
  if (!g) return "Natural gas transmission pipeline: none within 60 miles (local gas mains are not in this data)";
  return `Nearest natural gas transmission pipeline: ${fmtMi(g.mi)} away, ${g.operator} (${g.kind}, EIA ${g.asOf} map; local gas mains are not in this data)`;
}

export function waterLine(r: SiteReport) {
  const w = r.water;
  if (!w) return "";
  if (w.status === "none") return `Water: ${w.note}`;
  return `Water: served by ${w.name}${w.pop ? `, which serves ${w.pop.toLocaleString()} people` : ""} (EPA service area${w.modeled ? ", boundary estimated by EPA" : ""})`;
}

export function brownfieldLine(r: SiteReport) {
  const b = r.brownfields;
  if (!b) return "";
  if (!b.nearest) return "EPA brownfields (December 2026): none within 3 miles";
  return `EPA brownfields (December 2026): ${b.within1} within 1 mile and ${b.within3} within 3 miles; nearest is ${b.nearest.name}, ${fmtMi(b.nearest.mi)} away`;
}

export function facts(r: SiteReport, m: ModelResult | null) {
  const peers = m ? (MODEL_PEERS[m.kind ?? "data center"] ?? MODEL_PEERS["data center"]) : null;
  const lines = [
    `Site: ${placeLabel(r)}${r.county ? ` (${countyText(r.county)})` : ""}, ${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}`,
    `Power readiness score (rules): ${r.score}/100, ${r.grade}`,
    `What the grid can likely support: ${USES.map((u) => `${u.name} at ${fmtNeed(u.startMw)}, ${LEVEL_TEXT[answerFor(r, u.startMw).level].toLowerCase()}`).join("; ")}`,
    m && peers ? `${peers[0]} model match: beats ${m.percentile}% of land 3 to 25 miles from ${peers[1]}` : "",
    subFact(r),
    `Strongest substation within 5 miles (OpenStreetMap): ${r.strongestSub ? `${fmtKv(r.strongestSub.props.kv)} at ${fmtMi(r.strongestSub.mi)}` : "none"}`,
    `Nearest 220 kV+ line (HIFLD): ${fmtMi(r.nearestHv?.mi)}; nearest 345 kV+ line: ${fmtMi(r.nearestEhv?.mi)}`,
    `Generation within ${r.radiusMi} miles (EIA-860M, October 2026): ${fmtMw(r.gen.totalMw)} across ${r.gen.count} plants (${r.gen.byFuel.slice(0, 3).map((f) => `${f.fuel} ${fmtMw(f.mw)}`).join(", ") || "none"})`,
    r.gen.planned.mw > 0 ? `Planned generation within ${r.radiusMi} miles, not yet running: ${fmtMw(r.gen.planned.mw)}, of which ${fmtMw(r.gen.planned.buildingMw)} is under construction` : "",
    highwayLine(r),
    capLine(r),
    utilityLine(r),
    queueLine(r),
    zoningLine(r.zoning),
    floodLine(r),
    railLine(r),
    portLine(r),
    gasLine(r),
    waterLine(r),
    brownfieldLine(r),
    parcelLine(r.parcels),
    laborLine(r.labor),
    m ? `Biggest model factors: ${m.factors.slice(0, 4).map((f) => `${f.label} ${f.value} (${f.effect >= 0 ? "helps" : "hurts"})`).join("; ")}` : "",
  ];
  return lines.filter(Boolean).join("\n");
}

// Spare capacity from the utility's own map, where it publishes one (SCE, Con Edison, National Grid NY
// and MA, Rhode Island Energy).
export function capLine(r: SiteReport) {
  const c = r.capacity;
  if (!c) return "Spare capacity on local lines: not published for this spot, only a utility load study can say";
  const u = c.nearest.utility;
  const fed = c.nearest.sub ? `, fed by ${c.nearest.sub} substation` : "";
  return `Spare capacity (${u.source}): the nearest ${u.id} line, ${c.nearest.circuit} (${c.nearest.kv} kV${fed}), ${fmtMi(c.nearest.mi)} away, can take ${fmtCap(c.nearest.mw)} of new load; the most on any line within half a mile is ${fmtCap(c.best.mw)}`;
}

// ---------- the written report ----------

const CAN: Record<Level, string> = { yes: "likely can", maybe: "might be able to", no: "probably can't" };

// "Maspeth substation (138 kV, 1.2 mi away)" or "the unnamed 138 kV substation 1.2 mi away"
function subRef(s: SubHit) {
  const kv = s.props.kv > 0 ? `${fmtKv(s.props.kv)} ` : "";
  const name = s.props.name && !s.props.est ? (/substation/i.test(s.props.name) ? s.props.name : `${s.props.name} substation`) : null;
  if (name) return `${name} (${kv ? `${kv.trim()}, ` : ""}${fmtMi(s.mi)} away)`;
  return `the ${s.props.est ? "estimated" : "unnamed"} ${kv}substation ${fmtMi(s.mi)} away`;
}

// Where a load this size would likely connect, as a question for the utility
export function connectQuestion(r: SiteReport, mw: number) {
  const need = fmtNeed(mw);
  const sub = supplySub(r, mw);
  if (sub && sub.mi <= 8) return mw <= 5 ? `Would ${subRef(sub)} serve ${need} here?` : `Does ${subRef(sub)} have room for ${need}?`;
  const line = mw > 50 && r.nearestEhv && r.nearestEhv.mi <= 6 ? r.nearestEhv : r.nearestHv;
  if (mw > 10 && line && line.mi <= 6) return `What would a new substation off the ${fmtKv(line.kv)} line ${fmtMi(line.mi)} away cost, and who pays for it?`;
  return `Which substation would serve ${need} here, and does it need upgrades first? Pop Rocks found no strong one close by.`;
}

// Who to call and what to ask, written for this spot and this project
export function questionsFor(r: SiteReport, need: Need) {
  const mw = fmtNeed(need.mw);
  const c = r.capacity;
  const ask = [
    c
      ? `Can the ${c.nearest.circuit} line${c.nearest.sub ? `, fed by ${c.nearest.sub} substation,` : ""} take ${mw} here? Your map shows ${fmtCap(c.nearest.mw)} spare on it${sameReading(c) ? "" : ` and ${fmtCap(c.best.mw)} at the best spot within half a mile`}.`
      : connectQuestion(r, need.mw),
    `How long until ${mw} could be switched on here, and what would the upgrades cost?`,
  ];
  if (c && need.mw > c.best.mw) ask.splice(1, 0, connectQuestion(r, need.mw));
  if (need.mw >= 50) ask.push("How many MW of other big projects are already in line ahead of this one?");
  return ask;
}

export function utilityText(r: SiteReport) {
  const u = r.utility;
  if (!u) return "Pop Rocks found no utility territory here, so start with the local power company.";
  if (u.sure) return `${u.name} serves this spot.`;
  return `Most likely ${u.name}${u.others.length ? `, though ${u.others[0]} has territory here too. Ask either one who serves the address` : ""}.`;
}

// Two short paragraphs: the power, then the land
export function siteSummary(r: SiteReport, need: Need) {
  const z = r.zoning, f = r.flood;
  const verdict = zoningVerdict(z, need);
  const power =
    `The grid ${whereText(r)} ${CAN[answerFor(r, need.mw).level]} power ${needText(need)}.` +
    ` ${fmtMw(r.gen.totalMw)} of power plants run within ${r.radiusMi} miles` +
    (r.queue?.projects ? `, and ${fmtMw(r.queue.mw)} of new plants and batteries are waiting to connect in ${r.county ? countyText(r.county).replace(/, [A-Z]{2}$/, "") : "the county"}.` : ".") +
    (r.capacity ? "" : " The utility doesn't publish spare capacity here, so only its load study can confirm the answer.");
  const zoning =
    z?.status === "district"
      ? `The land is zoned ${z.code} (${z.cls})${verdict ? `, which Pop Rocks reads as ${VERDICT_TEXT[verdict].toLowerCase()} for ${useOf(need.use).one}` : ""}.`
      : z?.status === "unzoned"
        ? "There is no city zoning here, so deed restrictions and development rules decide what can be built."
        : "Pop Rocks has no zoning map here, so check with the city or county.";
  const land =
    zoning +
    (f?.status === "in" ? ` It sits in FEMA flood zone ${f.zone}${f.floodway ? ", inside the floodway" : ""}, so a building must be raised or flood proofed.` : "") +
    (r.rail?.line && r.rail.line.mi <= 1 ? ` Freight rail runs ${fmtMi(r.rail.line.mi)} away (${railLineText(r.rail.line)}).` : "") +
    (r.highway && r.highway.mi <= 60 ? ` The nearest freeway${r.highway.name ? ` (${r.highway.name})` : ""} is ${fmtMi(r.highway.mi)} away.` : "") +
    (r.water?.status === "system" ? ` ${r.water.name} supplies the water.` : "");
  return { power, land };
}

// The whole report as plain text, to paste into an email or a deal memo
export function reportText(title: string, r: SiteReport, m: ModelResult | null, need: Need, spots: Spot[] | null = null) {
  const a = answerFor(r, need.mw);
  const s = siteSummary(r, need);
  const at = (lat: number, lon: number) => `${lat.toFixed(4)}, ${lon.toFixed(4)}`;
  return [
    `${title} (${at(r.lat, r.lon)})`,
    `Can the grid here power ${needText(need)}? ${LEVEL_TEXT[a.level]}. ${a.why}`,
    a.basis === "map"
      ? `From ${a.utility}'s own capacity map: ${a.source.text}, ${a.source.url}`
      : `Rule of thumb from the substations and lines nearby, not the utility's numbers.${a.basis === "big" ? ` ${a.utility} publishes up to ${fmtCap(a.localMw ?? 0)} on local lines here, but a load this size usually gets its own feed.` : ""}`,
    "",
    s.power,
    "",
    s.land,
    "",
    `Who to call: ${utilityText(r)}`,
    ...questionsFor(r, need).map((q) => `- ${q}`),
    ...(spots?.length ? ["", "Best spots nearby:", ...spots.map((o) => `${o.n}. ${fmtMi(o.mi)} ${o.dir} (${at(o.lat, o.lon)}): ${LEVEL_TEXT[o.answer.level]}. ${o.answer.why}`)] : []),
    "",
    "Facts and sources:",
    facts(r, m),
    "",
    "Screening estimate from public data, made with Pop Rocks. Confirm with the utility before signing anything.",
  ].join("\n");
}
