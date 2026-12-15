"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import type { ModelResult, SiteModel } from "@/lib/model";
import type { SiteReport } from "@/lib/score";
import { builtInMemo, DEFAULT_MODEL, detectLocalAI, memoPrompt, pullModel, streamChat, streamMemo, type ChatMessage, type LocalAI } from "@/lib/memo";
import { chatSystemPrompt } from "@/lib/nearby";

// What each model learned from, in plain words.
const KINDS: Record<string, { title: string; one: string; many: string }> = {
  "data center": { title: "Data center model", one: "a real data center site", many: "real data center sites" },
  warehouse: { title: "Warehouse and depot model", one: "a real warehouse or truck terminal", many: "warehouses and truck terminals from the EPA facility registry" },
  factory: { title: "Factory model", one: "a real factory", many: "factories from the EPA facility registry" },
};
const ALGO_NAMES: Record<string, string> = { xgboost: "An XGBoost", lightgbm: "A LightGBM", "random forest": "A random forest" };

export function ModelCard({ model, result, compact = false }: { model: SiteModel; result: ModelResult; compact?: boolean }) {
  const pct = result.percentile;
  const kind = KINDS[model.kind ?? "data center"] ?? KINDS["data center"];
  const positives = model.training.positives ?? model.training.dataCenters;
  const algo = ALGO_NAMES[model.algo ?? "xgboost"] ?? model.algo;
  // Newer models hold out one Census division at a time, older ones held out states.
  const heldOut = model.training.split ? "regions of the country" : "states";
  const color = pct >= 80 ? "#4fd1c5" : pct >= 60 ? "#a3e635" : pct >= 40 ? "#ffc93d" : "#ff8a3d";
  if (compact)
    return (
      <div>
        <div className="flex items-center gap-1 text-[11px] font-semibold text-muted-foreground">
          {kind.title}
        </div>
        <div className="mt-1 flex items-baseline gap-1">
          <span className="text-[22px] leading-none font-semibold tabular-nums" style={{ color }}>
            {pct}
          </span>
          <span className="text-[11px] text-muted-foreground">/ 100</span>
        </div>
        <div className="mt-1 text-[10.5px] leading-snug text-muted-foreground">Looks more like {kind.one} than {pct}% of nearby land</div>
      </div>
    );
  return (
    <div>
      <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold text-muted-foreground">
        {kind.title}
      </div>
      <p className="mb-3 text-[11px] leading-snug text-muted-foreground">
            {algo} model trained on {positives.toLocaleString()} {kind.many} and{" "}
            {(model.training.nearbyLand + model.training.randomLand).toLocaleString()} sample points of other land. Tested on {heldOut} it never
            saw, it separates real sites from other land with an AUC of {model.metrics.aucModel}, against {model.metrics.aucRules} for the rule
            score.
      </p>
      <div className="flex items-baseline gap-2">
        <span className="text-[26px] leading-none font-semibold tabular-nums" style={{ color }}>
          {pct}
        </span>
        <span className="text-[12px] text-muted-foreground">Beats {pct}% of nearby land</span>
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-muted">
        <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${pct}%`, background: color }} />
      </div>
      <div className="mt-3 grid gap-1">
        {result.factors.slice(0, 4).map((f) => (
          <div key={f.feature} className="flex items-center gap-2 text-[12px]">
            <span className={`w-3 text-center text-[13px] font-semibold ${f.effect >= 0 ? "text-[#4fd1c5]" : "text-[#ff8a3d]"}`}>{f.effect >= 0 ? "+" : "−"}</span>
            <span className="min-w-0 flex-1 truncate text-muted-foreground">{f.label}</span>
            <span className="tabular-nums">{f.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

let aiPromise: Promise<LocalAI | null> | null = null;
export const getAI = (fresh = false) => (fresh || !aiPromise ? (aiPromise = detectLocalAI()) : aiPromise);

function MemoText({ text }: { text: string }) {
  const clean = text.replace(/<think>[\s\S]*?(<\/think>|$)/g, "").replace(/\*\*/g, "").replace(/^#+\s*/gm, "").replace(/—/g, ", ");
  return (
    <div className="grid gap-2 text-[12.5px] leading-relaxed">
      {clean.split(/\n\s*\n/).map((block, i) => {
        const [first, ...rest] = block.trim().split("\n");
        const heading = /^(verdict|power|next steps)\s*:?$/i.test(first.trim());
        return (
          <p key={i}>
            {heading ? <span className="block text-[11px] font-semibold text-foreground/90">{first.replace(/:$/, "")}</span> : first}
            {heading ? rest.join(" ") : rest.length ? " " + rest.join(" ") : ""}
          </p>
        );
      })}
    </div>
  );
}

export function MemoCard({ report, result }: { report: SiteReport; result: ModelResult | null }) {
  const [ai, setAi] = useState<LocalAI | null | undefined>(undefined);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [pull, setPull] = useState<{ status: string; share: number | null } | null>(null);
  const [run, setRun] = useState(0);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    getAI().then(setAi);
    const refresh = () => getAI().then(setAi);
    window.addEventListener("poprocks-ai", refresh);
    return () => window.removeEventListener("poprocks-ai", refresh);
  }, []);

  useEffect(() => {
    if (ai === undefined) return;
    abort.current?.abort();
    setErr(null);
    if (!ai?.model) {
      setText(builtInMemo(report, result));
      return;
    }
    const ctl = new AbortController();
    abort.current = ctl;
    setBusy(true);
    setText("");
    streamMemo(ai, memoPrompt(report, result), setText, ctl.signal)
      .catch((e) => {
        if (ctl.signal.aborted) return;
        setErr(String(e.message ?? e));
        setText(builtInMemo(report, result));
      })
      .finally(() => !ctl.signal.aborted && setBusy(false));
    return () => ctl.abort();
  }, [ai, report, result, run]);

  async function download() {
    if (!ai) return;
    setErr(null);
    setPull({ status: "starting", share: null });
    try {
      await pullModel(ai, (status, share) => setPull({ status, share }));
      setPull(null);
      setAi(await getAI(true));
      window.dispatchEvent(new Event("poprocks-ai"));
    } catch (e) {
      setPull(null);
      setErr(String((e as Error).message ?? e));
    }
  }

  const source = ai?.model ? `${ai.model.replace(/^hf\.co\/[^/]+\//, "")} on this Mac` : "Built-in writer";
  return (
    <div className="px-4 py-3">
      <div className="mb-2 flex items-center gap-1.5">
        <h3 className="flex-1 text-[11px] font-semibold text-muted-foreground">Site memo</h3>
        <span className="max-w-[170px] truncate text-[10px] text-muted-foreground" title={source}>
          {source}
        </span>
        {ai?.model && (
          <Button variant="ghost" size="sm" className="h-6 px-2 text-[11px]" disabled={busy} onClick={() => setRun((n) => n + 1)}>
            Rewrite
          </Button>
        )}
      </div>
      <div>
        {text ? <MemoText text={text} /> : <div className="text-[12px] text-muted-foreground">{ai === undefined ? "Looking for a local model" : "Writing the memo"}</div>}
      </div>
      {err && <p className="mt-2 text-[11px] text-[#ff8a3d]">The local model stopped: {err}. Showing the built-in memo.</p>}
      {ai && !ai.model && !pull && (
        <Button variant="outline" size="sm" className="mt-2 w-full" onClick={download}>
          Download the local AI model (about 2 GB)
        </Button>
      )}
      {pull && (
        <div className="mt-2 text-[11px] text-muted-foreground">
          {pull.status}
          {pull.share != null && ` ${Math.round(pull.share * 100)}%`}
          <div className="mt-1 h-1 overflow-hidden rounded-full bg-muted">
            <div className="h-full bg-primary" style={{ width: `${(pull.share ?? 0) * 100}%` }} />
          </div>
        </div>
      )}
      {ai === null && (
        <p className="mt-2 text-[10.5px] leading-snug text-muted-foreground">
          Install{" "}
          <a className="underline" href="https://ollama.com/download" target="_blank" rel="noreferrer">
            Ollama
          </a>{" "}
          and Pop Rocks will have a local model write this memo. It runs entirely on your Mac. Default model: Llama 3.2 3B ({DEFAULT_MODEL}).
        </p>
      )}
    </div>
  );
}

const SUGGESTIONS = ["What is the closest big power plant?", "Could this site run a robot factory?", "Which substation would serve a fleet depot here?", "What should I ask the utility?"];

const tidy = (t: string) => t.replace(/<think>[\s\S]*?(<\/think>|$)/g, "").replace(/\*\*/g, "").replace(/^#+\s*/gm, "").replace(/—/g, ", ").trim();

export function ChatCard({ context, siteKey }: { context: string; siteKey: string }) {
  const [ai, setAi] = useState<LocalAI | null | undefined>(undefined);
  const [msgs, setMsgs] = useState<{ role: "user" | "assistant"; content: string }[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const ctx = useRef(context);
  ctx.current = context;

  useEffect(() => {
    getAI().then(setAi);
    const refresh = () => getAI().then(setAi);
    window.addEventListener("poprocks-ai", refresh);
    return () => window.removeEventListener("poprocks-ai", refresh);
  }, []);

  // A new site starts a new conversation
  useEffect(() => {
    abort.current?.abort();
    setMsgs([]);
    setErr(null);
    setBusy(false);
  }, [siteKey]);

  async function ask(question: string) {
    const q = question.trim();
    if (!q || busy || !ai?.model) return;
    setInput("");
    setErr(null);
    const history = [...msgs, { role: "user" as const, content: q }];
    setMsgs([...history, { role: "assistant", content: "" }]);
    setBusy(true);
    const ctl = new AbortController();
    abort.current = ctl;
    const messages: ChatMessage[] = [{ role: "system", content: chatSystemPrompt(ctx.current) }, ...history];
    try {
      await streamChat(ai, messages, (t) => setMsgs([...history, { role: "assistant", content: t }]), ctl.signal);
    } catch (e) {
      if (ctl.signal.aborted) return;
      setErr(String((e as Error).message ?? e));
      setMsgs(history);
    } finally {
      if (!ctl.signal.aborted) setBusy(false);
    }
  }

  const ready = !!ai?.model;
  return (
    <div className="px-4 py-3">
      <h3 className="mb-2 text-[11px] font-semibold text-muted-foreground">Ask about this site</h3>
      {msgs.length > 0 && (
        <div className="mb-2 grid gap-2">
          {msgs.map((m, i) => (
            <div
              key={i}
              className={
                m.role === "user"
                  ? "text-[12.5px] font-medium text-primary"
                  : "text-[12.5px] leading-relaxed whitespace-pre-wrap"
              }
            >
              {m.role === "assistant" ? tidy(m.content) || <span className="text-muted-foreground">Thinking</span> : m.content}
            </div>
          ))}
        </div>
      )}
      {ready && msgs.length === 0 && (
        <div className="mb-2 grid">
          {SUGGESTIONS.map((q) => (
            <button key={q} onClick={() => ask(q)} className="py-0.5 text-left text-[11.5px] text-muted-foreground hover:text-primary">
              {q}
            </button>
          ))}
        </div>
      )}
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          ask(input);
        }}
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={!ready || busy}
          placeholder={ready ? "Ask about plants, substations, roads nearby" : "Needs the local model"}
          className="h-8 min-w-0 flex-1 rounded-md border border-input bg-background/60 px-2.5 text-[12.5px] outline-none placeholder:text-muted-foreground focus:border-ring disabled:opacity-60"
        />
        <Button type="submit" size="sm" disabled={!ready || busy || !input.trim()}>
          Ask
        </Button>
      </form>
      {err && <p className="mt-2 text-[11px] text-[#ff8a3d]">The local model stopped: {err}</p>}
      {ai !== undefined && !ready && (
        <p className="mt-2 text-[10.5px] leading-snug text-muted-foreground">
          {ai ? "Download the local model in the memo box above, then ask anything about what's near this site." : "Chat runs on a local model through Ollama in the Pop Rocks Mac app. Nothing leaves your computer."}
        </p>
      )}
    </div>
  );
}
