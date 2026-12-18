import { fmtKv, fmtMi, type SiteReport } from "./score";
import { fmtCap } from "./capacity";
import { capacitySource, SRC } from "./sources";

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
