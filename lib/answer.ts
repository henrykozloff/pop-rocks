import type { AtlasData } from "./data";
import { fmtKv, fmtMi, fmtMw, type SiteReport, type SubHit } from "./score";
import { fmtCap } from "./capacity";
import { fmtCents } from "./grid-context";
import { modelFor, runModel, siteFeatures } from "./model";
import { capacitySource, SRC } from "./sources";
import { fmtNeed, useOf, zoningUse, type Need } from "./uses";
import { VERDICT_TEXT, type SiteZoning } from "./zoning";

// One question: can the grid near this site likely carry this many MW of new load?
// Everything in the app that says "Likely yes", "Possibly" or "Unlikely" comes from answerFor here:
// the answer itself, the list of uses, best spots and your own ranked sites.
//
// Where the utility publishes spare capacity, its own number decides. Everywhere else the answer is
// a rule of thumb from the voltage and distance of the substations and lines nearby, and it says so.

export type Level = "yes" | "maybe" | "no";

export type Answer = {
  level: Level;
  why: string;
  // "map": the utility's own capacity map decided it. "rule": nothing published here, so the
  // substation rule decided it. "big": the utility publishes local line capacity here, but the load
  // is too big for local lines, so the substation rule decided it.
  basis: "map" | "rule" | "big";
  localMw: number | null; // the most spare capacity published within half a mile, when there is any
  utility: string | null;
  source: { text: string; url: string }; // where the deciding numbers came from
};

export const LEVEL_TEXT: Record<Level, string> = { yes: "Likely yes", maybe: "Possibly", no: "Unlikely" };
export const LEVEL_RANK: Record<Level, number> = { yes: 2, maybe: 1, no: 0 };

// Loads up to this size usually hang off the local lines the utilities publish capacity for.
// Bigger ones get their own feed from a substation, so local line capacity doesn't decide them.
const LOCAL_MW = 10;

// The substation a load this size would most likely plug into: the closest one that is strong
// enough, not the strongest one around. A 500 kV station 4 miles off doesn't make the 230 kV one
// next door any weaker.
export function supplySub(r: SiteReport, mw: number): SubHit | null {
  const s = r.subAtLeast;
  if (mw <= 5) return r.nearestSub;
  if (mw <= 10) return s[60] ?? null;
  if (mw <= 50) return s[100] ?? null;
  if (mw <= 300) return s[220] ?? null;
  return s[345] ?? null;
}

type Verdict = { level: Level; why: string };

function ruleAnswer(r: SiteReport, mw: number): Verdict {
  const sub = supplySub(r, mw);
  const mi = sub?.mi ?? Infinity;
  const subText = sub ? `A ${fmtKv(sub.props.kv)} substation is ${fmtMi(mi)} away` : "";
  const hv = r.nearestHv, ehv = r.nearestEhv;
  const lineText = (l: NonNullable<typeof hv>) => `A ${fmtKv(l.kv)} line is ${fmtMi(l.mi)} away`;

  if (mw <= 5) {
    if (mi <= 4) return { level: "yes", why: `A substation is ${fmtMi(mi)} away, close enough for a load this size.` };
    if (mi <= 8) return { level: "maybe", why: `The nearest substation is ${fmtMi(mi)} away, so it may need a longer line.` };
    return { level: "no", why: "There is no substation within 8 miles." };
  }
  if (mw <= 10) {
    if (mi <= 3) return { level: "yes", why: `${subText}, the usual supply for a load this size.` };
    if (mi <= 5) return { level: "maybe", why: `${subText}, a little far for a load this size.` };
    const near = r.nearestSub;
    if (near && near.mi <= 2 && near.props.kv === 0)
      return { level: "maybe", why: `A substation is ${fmtMi(near.mi)} away, but its voltage isn't on the public map.` };
    return { level: "no", why: "There is no 60 kV or stronger substation within 5 miles." };
  }
  if (mw <= 50) {
    if (mi <= 3) return { level: "yes", why: `${subText}, the usual supply for a load this size.` };
    if (mi <= 5) return { level: "maybe", why: `${subText}, a little far for a load this size.` };
    if (hv && hv.mi <= 5) return { level: "maybe", why: `${lineText(hv)}, but it would need a new substation to tap it.` };
    return { level: "no", why: "There is no 100 kV or stronger substation within 5 miles." };
  }
  if (mw <= 300) {
    const line = ehv && ehv.mi <= 2 && ehv.mi < mi ? ehv : null;
    if (mi <= 2 || line) {
      const what = line ? lineText(line) : subText;
      return r.gen.totalMw >= 1000
        ? { level: "yes", why: `${what}, with ${fmtMw(r.gen.totalMw)} of power plants within ${r.radiusMi} miles.` }
        : { level: "maybe", why: `${what}, but little power is made nearby.` };
    }
    if (mi <= 5) return { level: "maybe", why: `${subText}, but a load this big wants it closer.` };
    if (ehv && ehv.mi <= 6) return { level: "maybe", why: `${lineText(ehv)}, but a load this big wants it closer.` };
    const mid = r.subAtLeast[100];
    if (mw <= 100 && mid && mid.mi <= 2)
      return { level: "maybe", why: `The strongest substation close by is ${fmtKv(mid.props.kv)}, ${fmtMi(mid.mi)} away. Some utilities serve up to about 100 MW at that voltage.` };
    return { level: "no", why: "There is no 220 kV substation or 345 kV line close enough for a load this big." };
  }
  // Past 300 MW nothing is a likely yes: even next to the biggest lines it takes new transmission
  if (mi <= 5 || (ehv && ehv.mi <= 5)) {
    const what = ehv && ehv.mi < mi ? lineText(ehv) : subText;
    return { level: "maybe", why: `${what}, but a load this big almost always needs new transmission built for it.` };
  }
  return { level: "no", why: "There is no 345 kV substation or line within 5 miles, and a load this big needs one." };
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

// How a site stacks up against others for the same project: the answer first, then the spare MW the
// utility publishes, then the site model and the power score. Land zoned against it goes last.
export type Rating = { answer: Answer; pct: number | null; blocked: boolean; points: number };

export function rate(data: AtlasData, r: SiteReport, need: Need, zoning?: SiteZoning): Rating {
  const answer = answerFor(r, need.mw);
  const model = modelFor(data, need.use);
  const pct = model ? runModel(model, siteFeatures(data, r)).percentile : null;
  const verdict = zoningVerdict(zoning, need);
  const blocked = verdict === "not allowed" || verdict === "unlikely";
  const room = answer.basis === "map" ? Math.min(answer.localMw ?? 0, 50) * 4 : 0;
  return { answer, pct, blocked, points: LEVEL_RANK[answer.level] * 1000 - (blocked ? 3000 : 0) + room + (pct ?? 50) * 2 + r.score };
}

export function zoningVerdict(z: SiteZoning | null | undefined, need: Need) {
  const use = zoningUse(need);
  return z?.status === "district" && use ? (z.verdicts[use] ?? "check") : null;
}

// The few facts under the answer, as label, detail and value. Zoning and flood show up only
// where Pop Rocks has those maps, and once they have loaded.
export type Fact = { label: string; sub?: string; value: string; src?: string };

const sourceTag = (s: { short: string; asOf: string }) => `${s.short}, ${s.asOf}`;

export function subName(s: SubHit) {
  return `${s.props.est ? "Estimated from where lines end" : s.props.name || "Unnamed"}, ${s.props.kv > 0 ? fmtKv(s.props.kv) : "voltage unknown"}`;
}

export function keyFacts(r: SiteReport, need: Need): Fact[] {
  const near = r.nearestSub, supply = supplySub(r, need.mw), hv = r.nearestHv;
  const subs = sourceTag(SRC.substations);
  const facts: Fact[] = [
    near ? { label: "Nearest substation", sub: subName(near), value: fmtMi(near.mi), src: subs } : { label: "Nearest substation", value: "Over 40 mi", src: subs },
  ];
  if (near && supply && supply.props.id !== near.props.id) facts.push({ label: "Nearest one strong enough", sub: subName(supply), value: fmtMi(supply.mi), src: subs });
  facts.push({ label: "Nearest big power line", sub: hv ? `${fmtKv(hv.kv)} transmission` : "220 kV and up", value: hv && hv.mi <= 60 ? fmtMi(hv.mi) : "Over 60 mi", src: sourceTag(SRC.lines) });
  facts.push({ label: `Power made within ${r.radiusMi} miles`, sub: r.gen.count ? `${r.gen.count} ${r.gen.count === 1 ? "plant" : "plants"} running` : "No plants running", value: fmtMw(r.gen.totalMw), src: sourceTag(SRC.plants) });
  if (r.gen.planned.mw > 0)
    facts.push({
      label: "More on the way",
      sub: `${r.gen.planned.count} planned ${r.gen.planned.count === 1 ? "plant" : "plants"}, ${fmtMw(r.gen.planned.buildingMw)} under construction`,
      value: fmtMw(r.gen.planned.mw),
      src: sourceTag(SRC.plants),
    });
  const u = r.utility;
  // Homes pay a different rate, which this data doesn't have
  if (u?.cents && need.use !== "homes") facts.push({ label: "Industrial power price", sub: u.basis === "u" ? `${u.name}'s average` : "State average", value: fmtCents(u.cents), src: `EIA-861, ${u.priceYear}` });
  const z = r.zoning;
  if (z?.status === "district") {
    const verdict = zoningVerdict(z, need);
    facts.push({
      label: `Zoning for ${useOf(need.use).one}`,
      sub: `${z.code}, ${z.cls}${verdict && !z.verified ? ", Pop Rocks' reading" : ""}`,
      value: VERDICT_TEXT[verdict ?? "check"],
    });
  }
  const f = r.flood;
  if (f?.status === "in")
    facts.push({ label: "Flood zone", sub: f.floodway ? "Floodway, building is very restricted" : "Build raised or flood proofed", value: `Zone ${f.zone}`, src: sourceTag(SRC.flood) });
  return facts;
}
