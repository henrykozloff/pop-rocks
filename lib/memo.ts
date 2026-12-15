import type { ModelResult } from "./model";
import { fmtKv, fmtMi, fmtMw, placeLabel, type SiteReport } from "./score";
import { ASSETS, assetFits, bestFit } from "./fit";
import { fmtCap } from "./capacity";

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
    body: JSON.stringify({ model: ai.model, stream: true, options: { temperature: 0.3, num_ctx: 8192 }, messages }),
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

export function facts(r: SiteReport, m: ModelResult | null) {
  const lines = [
    `Site: ${siteName(r)}${r.county ? ` (${r.county})` : ""}, ${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}`,
    `Power readiness score (rules): ${r.score}/100, ${r.grade}`,
    `What the grid can likely support: ${assetFits(r).map((f) => `${ASSETS.find((a) => a.id === f.id)!.name} ${f.level === "good" ? "good fit" : f.level === "maybe" ? "possible" : "unlikely"} (${f.reason})`).join("; ")}`,
    m ? `${m.kind === "warehouse" ? "Warehouse" : "Data center"} model match: beats ${m.percentile}% of land 3 to 25 miles from real ${m.kind === "warehouse" ? "Amazon fulfillment centers" : "data center sites"}` : "",
    `Nearest substation (estimated): ${fmtMi(r.nearestSub?.mi)}, ${r.nearestSub ? fmtKv(r.nearestSub.props.kv) : "unknown voltage"}`,
    `Strongest substation within 5 miles: ${r.strongestSub ? `${fmtKv(r.strongestSub.props.kv)} at ${fmtMi(r.strongestSub.mi)}` : "none"}`,
    `Nearest 220 kV+ line: ${fmtMi(r.nearestHv?.mi)}; nearest 345 kV+ line: ${fmtMi(r.nearestEhv?.mi)}`,
    `Generation within ${r.radiusMi} miles: ${fmtMw(r.gen.totalMw)} across ${r.gen.count} plants (${r.gen.byFuel.slice(0, 3).map((f) => `${f.fuel} ${fmtMw(f.mw)}`).join(", ") || "none"})`,
    r.gen.planned.mw > 0 ? `Planned generation within ${r.radiusMi} miles, not yet running: ${fmtMw(r.gen.planned.mw)}, of which ${fmtMw(r.gen.planned.buildingMw)} is under construction` : "",
    `Nearest major highway: ${fmtMi(r.highway?.mi)}${r.highway?.name ? ` (${r.highway.name})` : ""}`,
    capLine(r),
    m ? `Biggest model factors: ${m.factors.slice(0, 4).map((f) => `${f.label} ${f.value} (${f.effect >= 0 ? "helps" : "hurts"})`).join("; ")}` : "",
  ];
  return lines.filter(Boolean).join("\n");
}

// Spare capacity from SCE's own map, when the site is in SCE's area.
export function capLine(r: SiteReport) {
  const c = r.capacity;
  if (!c) return "";
  return `Spare capacity (SCE's integration capacity map): the nearest SCE line, ${c.nearest.circuit} (${c.nearest.kv} kV, fed by ${c.nearest.sub} substation), ${fmtMi(c.nearest.mi)} away, can take ${fmtCap(c.nearest.mw)} of new load; the most on any line within half a mile is ${fmtCap(c.best.mw)}`;
}

export function memoPrompt(r: SiteReport, m: ModelResult | null) {
  return {
    system:
      "You are a real estate analyst at a robotics and automation company that needs power-heavy industrial sites " +
      "(factories, robot fleet depots, warehouses). Write a short site screening memo from the facts given. Use only those facts and " +
      "never invent numbers, owners, zoning or prices. Plain English, no em dashes, no bullet symbols. " +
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
    `The closest estimated substation is ${fmtMi(r.nearestSub?.mi)} away` +
    (r.strongestSub ? `, and the strongest within 5 miles runs at ${fmtKv(r.strongestSub.props.kv)}.` : ", with no substation found within 5 miles.") +
    ` The nearest 220 kV or higher line is ${fmtMi(hv)} away, and ${fmtMw(r.gen.totalMw)} of generation sits within ${r.radiusMi} miles.` +
    (r.capacity ? ` SCE's own capacity map says the lines within half a mile can take up to ${fmtCap(r.capacity.best.mw)} of new load without upgrades.` : "");
  const next =
    (hv < 3 ? "Ask the utility for a load study on the nearby high voltage line" : "Ask the utility what a new service extension would cost and how long it would take") +
    ". Then check zoning, parcel size and title, which this screen does not cover" +
    (r.highway && r.highway.mi > 5 ? `, and budget for road access since the nearest major highway is ${fmtMi(r.highway.mi)} away.` : ".");
  return `Verdict\n${verdict}\n\nPower\n${power}\n\nNext steps\n${next}`;
}
