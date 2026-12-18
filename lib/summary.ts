import type { ModelResult } from "./model";
import { fmtKv, fmtMi, fmtMw, placeLabel, type SiteReport } from "./score";
import { ASSETS, assetFits, bestFit, type AssetId, type FitLevel } from "./fit";
import { fmtCap } from "./capacity";
import { fmtCents } from "./grid-context";
import { VERDICT_TEXT, zoningLine } from "./zoning";
import { railLineText } from "./rail";
import { portText } from "./ports";
import { laborLine } from "./labor";
import { parcelLine } from "./parcels";

// The site summary and the plain facts behind it, written straight from the data.
// Every number comes from the site report, with its source and date, so nothing is guessed.

function siteName(r: SiteReport) {
  return placeLabel(r);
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
    ? `industrial power price ${fmtCents(u.cents)} (${u.basis === "s" ? `state average for ${u.priceYear}, this utility only delivers power` : `this utility's ${u.priceYear} average`}, EIA-861)`
    : "no industrial price published";
  return `Utility: ${u.name} (${u.type})${u.others.length ? `, other utilities nearby: ${u.others.join(", ")}` : ""}; ${price}`;
}

export function queueLine(r: SiteReport) {
  const q = r.queue;
  if (!q) return "";
  if (!q.projects) return `Interconnection queue in ${r.county}: no active generator or battery projects as of ${q.asOf}`;
  const mix = (["solar", "storage", "wind", "gas", "other"] as const)
    .filter((k) => q[k] > 0)
    .sort((a, b) => q[b] - q[a])
    .map((k) => `${k === "storage" ? "batteries" : k} ${fmtMw(q[k])}`)
    .join(", ");
  return `Interconnection queue in ${r.county}: ${q.projects} active projects, ${fmtMw(q.mw)} of generators and batteries waiting (${mix}), ${fmtMw(q.signedMw)} with signed agreements, as of ${q.asOf} (Berkeley Lab)`;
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
    `Site: ${siteName(r)}${r.county ? ` (${r.county})` : ""}, ${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}`,
    `Power readiness score (rules): ${r.score}/100, ${r.grade}`,
    `What the grid can likely support: ${assetFits(r).filter((f) => f.id !== "kitchen").map((f) => `${ASSETS.find((a) => a.id === f.id)!.name} ${f.level === "good" ? "good fit" : f.level === "maybe" ? "possible" : "unlikely"} (${f.reason})`).join("; ")}`,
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


// The written summary at the top of the site report, for the building the user picked.
export type SiteSummary = { verdict: string; power: string; site: string; ask: string[] };

const CAN: Record<FitLevel, string> = { good: "likely can", maybe: "might be able to", poor: "probably can't" };

// "Maspeth substation (138 kV, 1.2 mi away)" or "the unnamed 138 kV substation 1.2 mi away"
function subRef(s: NonNullable<SiteReport["nearestSub"]>) {
  const name = s.props.name && !s.props.est ? (/substation/i.test(s.props.name) ? s.props.name : `${s.props.name} substation`) : null;
  if (name) return `${name} (${fmtKv(s.props.kv)}, ${fmtMi(s.mi)} away)`;
  return `the ${s.props.est ? "estimated" : "unnamed"} ${fmtKv(s.props.kv)} substation ${fmtMi(s.mi)} away`;
}

// Where a building of this size would likely connect, as a question for the utility.
export function connectQuestion(r: SiteReport, focus: AssetId, load: string) {
  const near = r.nearestSub, strong = r.strongestSub;
  const hv = r.nearestHv, ehv = r.nearestEhv;
  // The nearest substation when it is strong enough for the building, else the strongest within 5 miles
  const fit = (kv: number) => (near && near.props.kv >= kv ? near : strong && strong.props.kv >= kv && strong.mi <= 5 ? strong : null);
  if (focus === "warehouse" && near) return `Would ${subRef(near)} serve ${load} here?`;
  if (focus === "fleet" && fit(69)) return `Does ${subRef(fit(69)!)} have room for ${load} of charging?`;
  if (focus === "factory" && fit(115)) return `Does ${subRef(fit(115)!)} have room for a new ${load} service?`;
  if (focus === "heavy" && ehv && ehv.mi <= 6) return `What would a new substation off the ${fmtKv(ehv.kv)} line ${fmtMi(ehv.mi)} away cost, and who pays for it?`;
  if (focus === "heavy" && strong && strong.props.kv >= 230 && strong.mi <= 5) return `Does ${subRef(strong)} have room for ${load}?`;
  if ((focus === "factory" || focus === "heavy") && hv && hv.mi <= 5) return `What would a tap off the ${fmtKv(hv.kv)} line ${fmtMi(hv.mi)} away cost?`;
  return `Which substation would serve ${load} here, and does it need upgrades first? Pop Rocks found no strong one close by.`;
}

export function siteSummary(r: SiteReport, m: ModelResult | null, focus: AssetId): SiteSummary {
  const asset = ASSETS.find((a) => a.id === focus)!;
  const fits = assetFits(r);
  const fit = fits.find((f) => f.id === focus)!;
  const what = asset.name.toLowerCase();
  const where = r.place ? placeLabel(r).replace(/^In /, "in ") : `at ${placeLabel(r)}`;
  const best = bestFit(fits.filter((f) => f.id !== "kitchen"));
  const load = asset.load.charAt(0).toLowerCase() + asset.load.slice(1);

  const verdict =
    `The grid ${where} ${CAN[fit.level]} power a ${what} (${load}). ${fit.reason}.` +
    ` The site scores ${r.score} of 100 on the power rules` +
    (m ? ` and beats ${m.percentile}% of nearby land on the site model.` : ".") +
    (best && best.asset.id !== focus ? ` The biggest use it likely carries is a ${best.asset.name.toLowerCase()}.` : "");

  const hv = r.nearestHv?.mi ?? Infinity;
  const power =
    `The closest substation is ${fmtMi(r.nearestSub?.mi)} away` +
    (r.strongestSub ? `, and the strongest within 5 miles runs at ${fmtKv(r.strongestSub.props.kv)}.` : ", with none found within 5 miles.") +
    ` The nearest 220 kV or higher line is ${fmtMi(hv)} away, and ${fmtMw(r.gen.totalMw)} of generation sits within ${r.radiusMi} miles.` +
    (r.capacity
      ? ` ${r.capacity.nearest.utility.id}'s own map says the lines within half a mile can take up to ${fmtCap(r.capacity.best.mw)} of new load without upgrades.`
      : " The utility does not publish spare line capacity here, so only a load study can confirm it.") +
    (r.utility ? ` ${r.utility.name} serves the area${r.utility.cents ? `, with industrial power around ${fmtCents(r.utility.cents)}` : ""}.` : "");

  const z = r.zoning;
  const f = r.flood;
  const zoning =
    z?.status === "district"
      ? `Zoning is ${z.code} (${z.cls}), which Pop Rocks reads as ${VERDICT_TEXT[z.verdicts[focus] ?? "check"].toLowerCase()} for a ${what}${z.verified ? "" : ", not yet checked against the city's code"}.`
      : z?.status === "unzoned"
        ? "There is no city zoning here, so deed restrictions and development rules decide what can be built."
        : "Pop Rocks has no zoning map here, so check the city or county.";
  const site =
    zoning +
    (f?.status === "in" ? ` The site sits in FEMA flood zone ${f.zone}${f.floodway ? ", inside the floodway," : ""} so the building must be raised or flood proofed.` : "") +
    (r.rail?.line && r.rail.line.mi <= 1 ? ` Freight rail runs ${fmtMi(r.rail.line.mi)} away (${railLineText(r.rail.line)}).` : "") +
    (r.highway && r.highway.mi > 5 ? ` The nearest freeway is ${fmtMi(r.highway.mi)} away, so budget for road access.` : "") +
    (r.water?.status === "system" ? ` ${r.water.name} supplies water.` : "");

  const ask: string[] = [];
  const c = r.capacity;
  if (c)
    ask.push(
      `Can ${c.nearest.circuit}${c.nearest.sub ? `, fed by ${c.nearest.sub} substation,` : ""} take ${load} here? Its map shows ${fmtCap(c.nearest.mw)} spare on that line and ${fmtCap(c.best.mw)} on the best line within half a mile.`,
    );
  else ask.push(`How much new load can the lines here take? Capacity isn't published for this spot, so ask for a preliminary load check for ${load}.`);
  ask.push(connectQuestion(r, focus, load));
  ask.push(`How long until ${load} could be switched on here, and what would the upgrades cost?`);
  const u = r.utility;
  if (u?.cents)
    ask.push(`Which large power rate would apply? ${u.basis === "s" ? `The state's ${u.priceYear} average` : `${u.name}'s ${u.priceYear} average`} industrial price was ${fmtCents(u.cents)}.`);

  return { verdict, power, site, ask };
}

// The whole report as plain text, to paste into an email or a deal memo.
export function reportText(title: string, r: SiteReport, m: ModelResult | null, focus: AssetId) {
  const s = siteSummary(r, m, focus);
  return [
    `${title} (${r.lat.toFixed(4)}, ${r.lon.toFixed(4)})`,
    "",
    s.verdict,
    "",
    s.power,
    "",
    s.site,
    "",
    "What to ask the utility:",
    ...s.ask.map((q) => `- ${q}`),
    "",
    "Facts and sources:",
    facts(r, m),
    "",
    "Screening estimate from public data, made with Pop Rocks. Confirm load capacity with the utility before signing anything.",
  ].join("\n");
}
