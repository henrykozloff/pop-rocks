import type { ModelResult } from "./model";
import { fmtKv, fmtMi, fmtMw, placeLabel, type SiteReport } from "./score";
import { ASSETS, assetFits, bestFit } from "./fit";
import { fmtCap } from "./capacity";
import { fmtCents } from "./grid-context";
import { VERDICT_TEXT, zoningLine } from "./zoning";
import { railLineText } from "./rail";
import { portText } from "./ports";
import { laborLine } from "./labor";
import { parcelLine } from "./parcels";

// Local AI memo. Pop Rocks talks to Ollama on this Mac; nothing leaves the machine.
// The desktop app proxies Ollama at ./ollama, and dev mode can reach it directly.
// Meta Llama 3.2 3B Instruct (open weights, about 2 GB). Any other Ollama model works too.
export const DEFAULT_MODEL = "llama3.2:3b";
const PREFERRED = [DEFAULT_MODEL, "llama3.2", "qwen2.5:3b", "hf.co/bartowski/Qwen2.5-3B-Instruct-GGUF:Q4_K_M", "qwen2.5:7b", "llama3.1:8b"];
const BASES = ["ollama", "http://127.0.0.1:11434"];

export type LocalAI = { base: string; models: string[]; model: string | null };

export async function detectLocalAI(): Promise<LocalAI | null> {
  for (const base of BASES) {
    try {
      const res = await fetch(`${base}/api/tags`, { signal: AbortSignal.timeout(1500) });
      if (!res.ok || !(res.headers.get("content-type") ?? "").includes("json")) continue;
      const json = (await res.json()) as { models?: { name: string }[] };
      const models = (json.models ?? []).map((m) => m.name);
      const model = PREFERRED.find((p) => models.some((m) => m.toLowerCase() === p.toLowerCase() || m.toLowerCase() === `${p}:latest`)) ?? models[0] ?? null;
      return { base, models, model: model ? (models.find((m) => m.toLowerCase().startsWith(model.toLowerCase())) ?? model) : null };
    } catch {
      // not running here, try the next address
    }
  }
  return null;
}

async function* ndjson(res: Response) {
  const reader = res.body!.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (line) yield JSON.parse(line);
    }
  }
  if (buf.trim()) yield JSON.parse(buf);
}

export async function pullModel(ai: LocalAI, onProgress: (status: string, share: number | null) => void) {
  const res = await fetch(`${ai.base}/api/pull`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ model: DEFAULT_MODEL, stream: true }) });
  if (!res.ok) throw new Error(`Ollama could not download the model (${res.status})`);
  for await (const m of ndjson(res)) {
    if (m.error) throw new Error(m.error);
    onProgress(m.status ?? "", m.total ? (m.completed ?? 0) / m.total : null);
  }
}

export type ChatMessage = { role: "system" | "user" | "assistant"; content: string };

export async function streamChat(ai: LocalAI, messages: ChatMessage[], onText: (t: string) => void, signal?: AbortSignal) {
  const res = await fetch(`${ai.base}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    signal,
    body: JSON.stringify({ model: ai.model, stream: true, options: { temperature: 0.2, num_ctx: 8192 }, messages }),
  });
  if (!res.ok) throw new Error(`Ollama returned ${res.status}`);
  let text = "";
  for await (const m of ndjson(res)) {
    if (m.error) throw new Error(m.error);
    text += m.message?.content ?? "";
    onText(text);
  }
  return text;
}

export function streamMemo(ai: LocalAI, prompt: { system: string; user: string }, onText: (t: string) => void, signal?: AbortSignal) {
  return streamChat(ai, [{ role: "system", content: prompt.system }, { role: "user", content: prompt.user }], onText, signal);
}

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

// FEMA flood zone, from the market flood maps (only the ten Atoms markets).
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
    `What the grid can likely support: ${assetFits(r).map((f) => `${ASSETS.find((a) => a.id === f.id)!.name} ${f.level === "good" ? "good fit" : f.level === "maybe" ? "possible" : "unlikely"} (${f.reason})`).join("; ")}`,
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

export function memoPrompt(r: SiteReport, m: ModelResult | null) {
  return {
    system:
      "You are a real estate analyst at a robotics and automation company that needs power-heavy industrial sites " +
      "(factories, robot fleet depots, warehouses). Write a short site screening memo from the facts given. Use only those facts. " +
      "Every number you write must appear in the facts. Never invent numbers, owners, zoning or prices. If zoning is not in the facts, say it needs checking. " +
      "Plain English, no em dashes, no bullet symbols. " +
      "Write three short paragraphs titled Verdict, Power, and Next steps, each 2 or 3 sentences.",
    user: `Facts from public data:\n${facts(r, m)}\n\nWrite the memo.`,
  };
}

// Used when no local model is installed, so the memo never comes up empty.
export function builtInMemo(r: SiteReport, m: ModelResult | null) {
  const hv = r.nearestHv?.mi ?? Infinity;
  const best = bestFit(assetFits(r));
  const fitLine = best ? ` The grid here looks able to carry ${best.level === "good" ? "up to" : "possibly"} a ${best.asset.name.toLowerCase()} (${best.asset.load}).` : " The grid here suits only small, light uses.";
  const verdict = `${r.grade} power site ${siteName(r).replace(/^In /, "in ")}, scoring ${r.score} out of 100 on the readiness rules` +
    (m ? ` and beating ${m.percentile}% of nearby land on the site model.` : ".") +
    fitLine;
  const power =
    `The closest substation is ${fmtMi(r.nearestSub?.mi)} away` +
    (r.strongestSub ? `, and the strongest within 5 miles runs at ${fmtKv(r.strongestSub.props.kv)}.` : ", with no substation found within 5 miles.") +
    ` The nearest 220 kV or higher line is ${fmtMi(hv)} away, and ${fmtMw(r.gen.totalMw)} of generation sits within ${r.radiusMi} miles.` +
    (r.capacity
      ? ` ${r.capacity.nearest.utility.id}'s own capacity map says the lines within half a mile can take up to ${fmtCap(r.capacity.best.mw)} of new load without upgrades.`
      : " The utility does not publish spare line capacity here, so only a load study can confirm it.") +
    (r.utility ? ` ${r.utility.name} serves the area${r.utility.cents ? `, with industrial power around ${fmtCents(r.utility.cents)}` : ""}.` : "") +
    (r.queue?.projects ? ` ${fmtMw(r.queue.mw)} of new generators and batteries are waiting in the county's interconnection queue.` : "");
  const z = r.zoning;
  const f = r.flood;
  const site =
    (f?.status === "in" ? ` The site sits in FEMA flood zone ${f.zone}${f.floodway ? ", inside the floodway," : ""} so the building must be raised or flood proofed.` : "") +
    (r.rail?.line && r.rail.line.mi <= 1 ? ` Freight rail runs ${fmtMi(r.rail.line.mi)} away (${railLineText(r.rail.line)}).` : "") +
    (r.water?.status === "system" ? ` ${r.water.name} supplies water here.` : "");
  const zoningNext =
    z?.status === "district"
      ? `. Zoning is ${z.code} (${z.cls}), which Pop Rocks reads as ${VERDICT_TEXT[z.verdicts.factory ?? "check"].toLowerCase()} for a factory; confirm with the city, then check parcel size and title`
      : ". Then check zoning, parcel size and title, which this screen does not cover";
  const next =
    (hv < 3 ? "Ask the utility for a load study on the nearby high voltage line" : "Ask the utility what a new service extension would cost and how long it would take") +
    zoningNext +
    (r.highway && r.highway.mi > 5 ? `, and budget for road access since the nearest freeway is ${fmtMi(r.highway.mi)} away.` : ".");
  return `Verdict\n${verdict}${site}\n\nPower\n${power}\n\nNext steps\n${next}`;
}
