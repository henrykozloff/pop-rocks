import type { AtlasData } from "./data";
import type { AssetId } from "./fit";
import { analyzeSite, fmtKv, fmtMi, fmtMw, milesBetween, placeLabel, type SiteReport } from "./score";
import { fmtCap } from "./capacity";
import { capacitySource, SRC } from "./sources";
import { fmtCents } from "./grid-context";
import { connectQuestion } from "./summary";
import { VERDICT_TEXT } from "./zoning";

// One question: can the grid near this site likely carry this many MW of new load?
// Where the utility publishes spare capacity, its own number decides. Everywhere else the answer
// is a rule of thumb from the voltage and distance of the substations and lines nearby, the same
// thresholds the building types use (lib/fit.ts), and it says so.

export type Level = "yes" | "maybe" | "no";

export type Answer = {
  level: Level;
  why: string;
  // "map": the utility's own capacity map decided it. "rule": nothing published here, so the
  // substation rule decided it. "big": the utility publishes local line capacity here, but the load
  // is too big for local lines, so the substation rule decided it.
  basis: "map" | "rule" | "big";
  // The most spare capacity the utility publishes within half a mile, when it publishes any
  localMw: number | null;
  utility: string | null;
  // Where the deciding numbers came from
  source: { text: string; url: string };
};

export const LEVEL_TEXT: Record<Level, string> = { yes: "Likely yes", maybe: "Possibly", no: "Unlikely" };

// Loads up to this size usually hang off the local lines the utilities publish capacity for.
// Bigger ones get their own feed from a substation, so local line capacity doesn't decide them.
const LOCAL_MW = 10;

export function fmtNeed(mw: number) {
  return `${mw.toLocaleString(undefined, { maximumFractionDigits: 1 })} MW`;
}

function ruleAnswer(r: SiteReport, mw: number): { level: Level; why: string } {
  const near = r.nearestSub?.mi ?? Infinity;
  const kv = r.strongestSub?.props.kv ?? 0;
  const mi = r.strongestSub?.mi ?? Infinity;
  const hv = r.nearestHv, ehv = r.nearestEhv;
  const strong = `A ${fmtKv(kv)} substation is ${fmtMi(mi)} away`;

  if (mw <= 5) {
    if (near <= 4) return { level: "yes", why: `A substation is ${fmtMi(near)} away, close enough for a load this size.` };
    if (near <= 8) return { level: "maybe", why: `The nearest substation is ${fmtMi(near)} away, so it may need a longer line.` };
    return { level: "no", why: "There is no substation within 8 miles." };
  }
  if (mw <= 10) {
    if (kv >= 69 && mi <= 3) return { level: "yes", why: `${strong}, the usual supply for a load this size.` };
    if (kv >= 69 && mi <= 5) return { level: "maybe", why: `${strong}, a little far for a load this size.` };
    return { level: "no", why: "There is no 69 kV or stronger substation within 5 miles." };
  }
  if (mw <= 50) {
    if (kv >= 115 && mi <= 3) return { level: "yes", why: `${strong}, the usual supply for a load this size.` };
    if (hv && hv.mi <= 5) return { level: "maybe", why: `A ${fmtKv(hv.kv)} line is ${fmtMi(hv.mi)} away, but it would need a new substation tap.` };
    if (kv >= 115 && mi <= 5) return { level: "maybe", why: `${strong}, a little far for a load this size.` };
    return { level: "no", why: "There is no 115 kV or stronger substation within 5 miles." };
  }
  const bigGen = r.gen.totalMw >= 1000;
  const close = (kv >= 230 && mi <= 2) || (ehv && ehv.mi <= 2);
  const where = ehv && ehv.mi <= 2 ? `A ${fmtKv(ehv.kv)} line is ${fmtMi(ehv.mi)} away` : strong;
  if (close && bigGen) return { level: "yes", why: `${where}, with over 1 GW of power plants within ${r.radiusMi} miles.` };
  if (close) return { level: "maybe", why: `${where}, but little power is made nearby.` };
  if ((kv >= 230 && mi <= 5) || (ehv && ehv.mi <= 6)) return { level: "maybe", why: `${ehv && ehv.mi <= 6 ? `A ${fmtKv(ehv.kv)} line is ${fmtMi(ehv.mi)} away` : strong}, but a load this big needs it close.` };
  return { level: "no", why: "There is no 230 kV substation or 345 kV line close enough for a load this big." };
}

const RULE_SOURCE = { text: `Substations from ${SRC.substations.short} (${SRC.substations.asOf}), lines from ${SRC.lines.short}`, url: SRC.substations.url };

export function answerFor(r: SiteReport, mw: number): Answer {
  const rule = ruleAnswer(r, mw);
  const cap = r.capacity;
  if (!cap) return { ...rule, basis: "rule", localMw: null, utility: null, source: RULE_SOURCE };

  const u = cap.best.utility;
  const src = capacitySource(u);
  const source = { text: `${src.name}, ${src.asOf}`, url: src.url };
  const known = { localMw: cap.best.mw, utility: u.id };
  if (cap.best.mw >= mw)
    return { level: "yes", basis: "map", ...known, source, why: `${u.id}'s own map shows ${fmtCap(cap.best.mw)} of spare capacity on a line within half a mile, enough for ${fmtNeed(mw)}.` };
  if (mw <= LOCAL_MW)
    return {
      level: rule.level === "yes" ? "maybe" : rule.level,
      basis: "map",
      ...known,
      source,
      why: `${u.id}'s own map shows only ${fmtCap(cap.best.mw)} spare on lines within half a mile, short of ${fmtNeed(mw)}, so it would take upgrades.`,
    };
  // Too big for the local lines anyway: the substation decides
  return { ...rule, basis: "big", ...known, source: RULE_SOURCE };
}

// The building types as presets for the MW box, with the load each one usually draws.
export const PRESETS: { id: AssetId; name: string; mw: number; range: [number, number]; label: string }[] = [
  { id: "warehouse", name: "Warehouse", mw: 3, range: [0, 5], label: "Up to 5 MW" },
  { id: "fleet", name: "Fleet depot", mw: 6, range: [5, 10], label: "5 to 10 MW" },
  { id: "factory", name: "Factory", mw: 25, range: [10, 50], label: "10 to 50 MW" },
  { id: "heavy", name: "Heavy plant", mw: 100, range: [50, Infinity], label: "50 MW and up" },
];
export const presetFor = (mw: number) => PRESETS.find((p) => mw > p.range[0] && mw <= p.range[1]) ?? PRESETS[0];

const RANK: Record<Level, number> = { yes: 2, maybe: 1, no: 0 };

// How much room a spot likely has: its answer first, then the utility's published spare MW,
// then the power score (substations, lines and plants nearby).
export function headroom(r: SiteReport, a: Answer) {
  return RANK[a.level] * 1000 + (a.basis === "map" ? Math.min(a.localMw ?? 0, 50) * 4 : 0) + r.score;
}

const COMPASS = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"];
function bearing(lon1: number, lat1: number, lon2: number, lat2: number) {
  const k = Math.cos((lat1 * Math.PI) / 180);
  const deg = ((Math.atan2((lon2 - lon1) * k, lat2 - lat1) * 180) / Math.PI + 360) % 360;
  return COMPASS[Math.round(deg / 45) % 8];
}

export type Option = { lon: number; lat: number; name: string; mi: number; dir: string; answer: Answer; report: SiteReport };

// The spots within a few miles with the most room for this load, best first and spread apart.
// Only spots that likely or possibly work. Around a weak site these are the stronger options;
// around a strong one, the alternatives.
export async function bestNearby(data: AtlasData, lon: number, lat: number, mw: number, radiusMi = 8, keep = 3): Promise<Option[]> {
  const dLat = radiusMi / 69;
  const dLon = radiusMi / (69 * Math.cos((lat * Math.PI) / 180));
  const steps = 16;
  const found: { o: Option; room: number }[] = [];
  for (let i = 0; i < steps; i++) {
    for (let j = 0; j < steps; j++) {
      const x = lon - dLon + ((j + 0.5) / steps) * 2 * dLon;
      const y = lat - dLat + ((i + 0.5) / steps) * 2 * dLat;
      const mi = milesBetween(lon, lat, x, y);
      if (mi > radiusMi || mi < 0.75) continue;
      const r = analyzeSite(data, x, y, 25);
      const a = answerFor(r, mw);
      if (a.level === "no") continue;
      const room = headroom(r, a);
      found.push({ o: { lon: x, lat: y, name: placeLabel(r), mi, dir: bearing(lon, lat, x, y), answer: a, report: r }, room });
    }
    // Let the screen redraw between rows
    await new Promise((done) => setTimeout(done, 0));
  }
  const picks: Option[] = [];
  for (const { o } of found.sort((a, b) => b.room - a.room || a.o.mi - b.o.mi)) {
    if (picks.some((p) => milesBetween(p.lon, p.lat, o.lon, o.lat) < 1.5)) continue;
    picks.push(o);
    if (picks.length === keep) break;
  }
  return picks;
}

// The few facts under the answer, as label, detail and value. Zoning and flood show up only
// where Pop Rocks has those maps, and once they have loaded.
export type Fact = { label: string; sub?: string; value: string };

function subText(s: NonNullable<SiteReport["nearestSub"]>) {
  return `${s.props.est ? "Estimated from where lines end" : s.props.name || "Unnamed"}, ${fmtKv(s.props.kv)}`;
}

export function keyFacts(r: SiteReport, mw: number): Fact[] {
  const near = r.nearestSub, strong = r.strongestSub, hv = r.nearestHv;
  const facts: Fact[] = [near ? { label: "Nearest substation", sub: subText(near), value: fmtMi(near.mi) } : { label: "Nearest substation", value: "None found" }];
  if (near && strong && strong.props.kv > near.props.kv) facts.push({ label: "Strongest within 5 miles", sub: subText(strong), value: fmtMi(strong.mi) });
  facts.push({ label: "Nearest high voltage line", sub: hv ? `${fmtKv(hv.kv)} transmission` : "220 kV and up", value: hv && hv.mi <= 60 ? fmtMi(hv.mi) : "Over 60 mi" });
  facts.push({ label: `Power plants within ${r.radiusMi} miles`, sub: `${r.gen.count} plants, ${SRC.plants.short} ${SRC.plants.asOf}`, value: fmtMw(r.gen.totalMw) });
  const z = r.zoning;
  if (z?.status === "district") {
    const p = presetFor(mw);
    facts.push({
      label: `Zoning for a ${p.name.toLowerCase()}`,
      sub: `${z.code}, ${z.cls}${z.verified ? "" : ", Pop Rocks' reading"}`,
      value: VERDICT_TEXT[z.verdicts[p.id] ?? "check"],
    });
  }
  const f = r.flood;
  if (f?.status === "in")
    facts.push({ label: "Flood zone", sub: f.floodway ? "Floodway, building is very restricted" : "Build raised or flood proofed", value: `Zone ${f.zone}` });
  return facts;
}

// Who serves the site and what to ask them about this load.
export function nextSteps(r: SiteReport, mw: number) {
  const need = fmtNeed(mw);
  const u = r.utility;
  return {
    utility: u?.name ?? null,
    price: u?.cents ? `Industrial power ran about ${fmtCents(u.cents)} in ${u.priceYear}${u.basis === "s" ? ", the state average" : ""}.` : null,
    ask: [connectQuestion(r, presetFor(mw).id, need), `How long until ${need} could be switched on here, and what would the upgrades cost?`],
  };
}

// The whole answer as plain text, to paste into an email or a deal memo.
export function answerText(place: string, r: SiteReport, mw: number, a: Answer, options: Option[] | null) {
  const steps = nextSteps(r, mw);
  const at = (lat: number, lon: number) => `${lat.toFixed(4)}, ${lon.toFixed(4)}`;
  return [
    `${place} (${at(r.lat, r.lon)}), ${fmtNeed(mw)}`,
    `${LEVEL_TEXT[a.level]}. ${a.why}`,
    a.basis === "map"
      ? `From ${a.utility}'s own capacity map: ${a.source.text}, ${a.source.url}`
      : `Rule of thumb from the substations and lines nearby, not the utility's numbers.${a.basis === "big" ? ` ${a.utility} publishes up to ${fmtCap(a.localMw ?? 0)} on local lines here, but a load this size usually gets its own feed.` : ""} Sources: ${a.source.text}.`,
    "",
    ...keyFacts(r, mw).map((f) => `${f.label}: ${f.value}${f.sub ? ` (${f.sub})` : ""}`),
    "",
    `Who to call: ${steps.utility ?? "the local utility, Pop Rocks found no service territory here"}`,
    ...steps.ask.map((q) => `- ${q}`),
    ...(options?.length
      ? ["", "Best spots nearby:", ...options.map((o, i) => `${i + 1}. ${fmtMi(o.mi)} ${o.dir} (${at(o.lat, o.lon)}): ${LEVEL_TEXT[o.answer.level]}. ${o.answer.why}`)]
      : []),
    "",
    "Screening estimate from public data, made with Pop Rocks. Confirm with the utility before signing anything.",
  ].join("\n");
}
