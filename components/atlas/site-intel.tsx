"use client";

import { useEffect, useState } from "react";
import { blindTestText, type BlindTest, type ModelResult, type SiteModel } from "@/lib/model";
import { modelSource } from "@/lib/sources";
import type { SiteReport } from "@/lib/score";
import type { AssetId } from "@/lib/fit";
import { reportText, siteSummary } from "@/lib/summary";

// What each model learned from, in plain words.
const KINDS: Record<string, { title: string; one: string; many: string }> = {
  "data center": { title: "Data center model", one: "a real data center site", many: "real data center sites" },
  warehouse: { title: "Warehouse and depot model", one: "a real warehouse or truck terminal", many: "warehouses and truck terminals from the EPA facility registry" },
  factory: { title: "Factory model", one: "a real factory", many: "factories from the EPA facility registry" },
};
const ALGO_NAMES: Record<string, string> = { xgboost: "An XGBoost", lightgbm: "A LightGBM", "random forest": "A random forest" };

export function ModelCard({ model, result, blind, compact = false }: { model: SiteModel; result: ModelResult; blind?: BlindTest | null; compact?: boolean }) {
  const pct = result.percentile;
  const kind = KINDS[model.kind ?? "data center"] ?? KINDS["data center"];
  const positives = model.training.positives ?? model.training.dataCenters;
  const algo = ALGO_NAMES[model.algo ?? "xgboost"] ?? model.algo;
  // Newer models hold out one Census division at a time, older ones held out states.
  const heldOut = model.training.split ? "regions of the country" : "states";
  // Carolina blue when the model likes the site, amber in the middle, coral below that
  const color = pct >= 60 ? "#4b9cd3" : pct >= 40 ? "#f2b544" : "#ee6c4d";
  if (compact)
    return (
      <div className="mt-3">
        <div className="flex items-baseline gap-2 text-[11px]">
          <span className="min-w-0 flex-1 truncate text-muted-foreground">{kind.title}</span>
          <span className="num font-semibold text-foreground">
            {pct} <span className="font-normal text-faint">/ 100</span>
          </span>
        </div>
        <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-border">
          <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${pct}%`, background: color }} />
        </div>
        <div className="mt-1.5 text-[10.5px] leading-snug text-faint">Looks more like {kind.one} than {pct}% of nearby land</div>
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
            score. Trained {modelSource(model).asOf.replace(/^trained /, "")}.
      </p>
      {blind && (
        <p className="mb-3 text-[11px] leading-snug text-muted-foreground">
          <span className="font-semibold text-foreground">Blind test.</span> {blindTestText(blind).replace(/^i/, "I")}. Shown one real site and
          one spot of land near it, it picks the real one {blind.pairs} times in 100.
        </p>
      )}
      <div className="flex items-baseline gap-2">
        <span className="text-[26px] leading-none font-semibold tabular-nums" style={{ color }}>
          {pct}
        </span>
        <span className="text-[12px] text-muted-foreground">Beats {pct}% of nearby land</span>
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-border">
        <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${pct}%`, background: color }} />
      </div>
      <div className="mt-3 grid gap-1">
        {result.factors.slice(0, 4).map((f) => (
          <div key={f.feature} className="flex items-center gap-2 text-[12px]">
            <span className={`w-3 text-center text-[13px] font-semibold ${f.effect >= 0 ? "text-primary" : "text-coral"}`}>{f.effect >= 0 ? "+" : "−"}</span>
            <span className="min-w-0 flex-1 truncate text-muted-foreground">{f.label}</span>
            <span className="tabular-nums">{f.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

// The written summary, built from the report's own numbers, then what to ask the utility next.
export function SummaryCard({ title, report, result, focus }: { title: string; report: SiteReport; result: ModelResult | null; focus: AssetId }) {
  const s = siteSummary(report, result, focus);
  const [copied, setCopied] = useState(false);
  useEffect(() => setCopied(false), [report, focus]);
  const copy = () =>
    navigator.clipboard
      .writeText(reportText(title, report, result, focus))
      .then(() => setCopied(true))
      .catch(() => setCopied(false));
  return (
    <div className="px-5 py-4">
      <div className="mb-2 flex items-baseline gap-2">
        <h3 className="flex-1 text-[11.5px] font-semibold text-muted-foreground">Summary</h3>
        <button onClick={copy} className="text-[11.5px] text-primary underline-offset-2 hover:underline">
          {copied ? "Copied" : "Copy report as text"}
        </button>
      </div>
      <div className="grid gap-2 text-[12.5px] leading-relaxed">
        <p>{s.verdict}</p>
        <p>{s.power}</p>
        <p>{s.site}</p>
      </div>
      <h3 className="mt-4 mb-1.5 text-[11.5px] font-semibold text-muted-foreground">What to ask the utility</h3>
      <div className="grid gap-1.5">
        {s.ask.map((q) => (
          <p key={q} className="border-l-2 border-primary/40 pl-2.5 text-[12px] leading-snug text-foreground/90">
            {q}
          </p>
        ))}
      </div>
      <p className="mt-2 text-[10.5px] leading-snug text-faint">Written straight from the numbers in this report, so each figure has a source and date below.</p>
    </div>
  );
}
