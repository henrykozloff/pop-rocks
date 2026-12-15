"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { ASSETS, type AssetId } from "@/lib/fit";
import { REGIONS, type Region } from "@/lib/constants";
import { DEFAULT_MODEL, pullModel, type LocalAI } from "@/lib/memo";
import { cn } from "@/lib/utils";
import { getAI } from "./site-intel";

// First run: say what Pop Rocks is, get the local AI ready, then open the map on a real question.

export const SETUP_KEY = "poprocks.setup.v1";

function Card({ title, sub, children }: { title: string; sub: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-4 border-b py-3.5">
      <div className="min-w-0 flex-1">
        <div className="text-[14px] font-medium">{title}</div>
        <div className="text-[12px] leading-snug text-muted-foreground">{sub}</div>
      </div>
      <div className="shrink-0">{children}</div>
    </div>
  );
}

// "92,000" style, so the welcome screen stays readable.
function roundCount(n: number | undefined) {
  if (!n) return "Thousands of";
  return (n >= 10000 ? Math.round(n / 1000) * 1000 : Math.round(n / 100) * 100).toLocaleString();
}

export function Setup({
  startStep = 0,
  counts,
  onDone,
  onClose,
}: {
  startStep?: number;
  counts: Record<string, number>;
  onDone: (pick: { focus: AssetId; region: Region | null } | null) => void;
  onClose: () => void;
}) {
  const [step, setStep] = useState(startStep);
  const [ai, setAi] = useState<LocalAI | null | undefined>(undefined);
  const [checking, setChecking] = useState(false);
  const [pull, setPull] = useState<{ status: string; share: number | null } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [focus, setFocus] = useState<AssetId>("factory");
  const [region, setRegion] = useState<Region | null>(REGIONS.find((r) => r.id === "dfw") ?? null);
  const desktop = typeof document !== "undefined" && document.documentElement.dataset.desktop === "mac";

  const check = async () => {
    setChecking(true);
    setAi(await getAI(true));
    setChecking(false);
  };

  useEffect(() => {
    getAI().then(setAi);
  }, []);

  // While on the AI step without Ollama, look again every few seconds so opening Ollama is enough.
  useEffect(() => {
    if (step !== 1 || ai !== null) return;
    const t = setInterval(() => getAI(true).then((a) => a && setAi(a)), 4000);
    return () => clearInterval(t);
  }, [step, ai]);

  async function download() {
    if (!ai) return;
    setErr(null);
    setPull({ status: "Starting", share: null });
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

  const ready = !!ai?.model;
  const dots = (
    <div className="flex justify-center gap-1.5">
      {[0, 1, 2].map((i) => (
        <span key={i} className={cn("h-1.5 rounded-full transition-all", i === step ? "w-6 bg-primary" : "w-1.5 bg-muted")} />
      ))}
    </div>
  );

  return (
    <div className="fixed inset-0 z-[100] grid place-items-center bg-[#0b0e14]/90 p-6 backdrop-blur-sm animate-in fade-in-0">
      <div className="relative flex max-h-full w-[560px] flex-col overflow-hidden rounded-2xl border bg-card shadow-2xl">
        <button onClick={onClose} className="absolute top-3 right-4 text-[12px] text-muted-foreground hover:text-foreground">
          Close
        </button>
        <div className="min-h-0 flex-1 overflow-y-auto px-9 pt-9 pb-6">
          {step === 0 && (
            <div className="text-center">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="logo.png" alt="" className="mx-auto size-24 rounded-3xl" />
              <h1 className="mt-5 text-[30px] font-semibold tracking-tight">Pop Rocks</h1>
              <p className="mx-auto mt-2 max-w-[400px] text-[15px] leading-snug text-muted-foreground">
                See how much spare power the grid near any US site can deliver, and screen factory and depot sites in minutes instead of
                waiting months on a utility study.
              </p>
              <div className="mt-7 grid gap-3 border-t pt-5 text-left text-[13px] leading-snug">
                <p>
                  <span className="font-medium">The US grid comes inside the app.</span>{" "}
                  <span className="text-muted-foreground">
                    {roundCount(counts.lines)} transmission lines, {roundCount(counts.substations)} substations and {roundCount(counts.plants)} power
                    plants, plus utility prices, interconnection queues and zoning for the Atoms markets. No account needed.
                  </span>
                </p>
                <p>
                  <span className="font-medium">A local AI does the writing.</span>{" "}
                  <span className="text-muted-foreground">It drafts site memos and answers questions about what's nearby, running on this Mac so your searches stay private.</span>
                </p>
              </div>
            </div>
          )}

          {step === 1 && (
            <div>
              <h2 className="text-center text-[24px] font-semibold tracking-tight">Set up the local AI</h2>
              <p className="mx-auto mt-1.5 max-w-[420px] text-center text-[13px] leading-snug text-muted-foreground">
                A few minutes, once. You can skip it, and Pop Rocks will use a simpler built-in writer until you come back.
              </p>
              <div className="mt-6 grid border-t">
                <Card title="Ollama" sub="A free app that runs AI models on your Mac">
                  {ai === undefined || checking ? (
                    <span className="text-[12px] text-muted-foreground">Looking</span>
                  ) : ai ? (
                    <span className="text-[12px] font-medium text-emerald-300">Running</span>
                  ) : (
                    <div className="flex gap-1.5">
                      <Button size="sm" variant="ghost" onClick={check}>
                        Check again
                      </Button>
                      <Button size="sm" asChild>
                        <a href="https://ollama.com/download" target="_blank" rel="noreferrer">
                          Get Ollama
                        </a>
                      </Button>
                    </div>
                  )}
                </Card>
                <Card title="Llama 3.2 3B" sub="The model, about 2 GB. It downloads once and stays on your Mac.">
                  {ready ? (
                    <span className="text-[12px] font-medium text-emerald-300">Ready</span>
                  ) : pull ? (
                    <span className="text-[12px] tabular-nums text-muted-foreground">{pull.share != null ? `${Math.round(pull.share * 100)}%` : "Starting"}</span>
                  ) : (
                    <Button size="sm" disabled={!ai} onClick={download}>
                      Download
                    </Button>
                  )}
                </Card>
                {pull && (
                  <div className="pt-1">
                    <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                      <div className="h-full bg-primary transition-[width]" style={{ width: `${(pull.share ?? 0) * 100}%` }} />
                    </div>
                    <div className="mt-1.5 text-[11px] text-muted-foreground">{pull.status}</div>
                  </div>
                )}
                {err && <p className="text-[12px] text-[#ff8a3d]">The download stopped: {err}</p>}
                {ready && ai?.model && !ai.model.startsWith(DEFAULT_MODEL.split(":")[0]) && (
                  <p className="text-[11.5px] text-muted-foreground">Using {ai.model}, which you already have.</p>
                )}
                {ai === null && !desktop && (
                  <p className="text-[11.5px] leading-snug text-muted-foreground">The local AI works in the Pop Rocks Mac app. In a browser preview, skip this step.</p>
                )}
                {ai === null && desktop && (
                  <p className="text-[11.5px] leading-snug text-muted-foreground">
                    After installing, open Ollama once. Pop Rocks notices it within a few seconds.
                  </p>
                )}
              </div>
            </div>
          )}

          {step === 2 && (
            <div>
              <h2 className="text-center text-[24px] font-semibold tracking-tight">What are you looking for?</h2>
              <p className="mx-auto mt-1.5 max-w-[420px] text-center text-[13px] leading-snug text-muted-foreground">
                Pop Rocks will open on that market and pin the five best spots for it. You can change both any time.
              </p>
              <div className="mt-6 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">Building type</div>
              <div className="mt-1 grid">
                {ASSETS.map((a) => (
                  <button
                    key={a.id}
                    onClick={() => setFocus(a.id)}
                    className={cn(
                      "-ml-3 flex items-baseline justify-between border-l-2 py-1.5 pl-3 text-left",
                      focus === a.id ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
                    )}
                  >
                    <span className={cn("text-[13px]", focus === a.id && "font-medium")}>{a.name}</span>
                    <span className="text-[11px] text-muted-foreground">{a.load}</span>
                  </button>
                ))}
              </div>
              <p className="mt-2 text-[12px] leading-snug text-muted-foreground">{ASSETS.find((a) => a.id === focus)!.atoms}.</p>
              <div className="mt-5 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">Market</div>
              <div className="mt-1 grid grid-cols-3 gap-x-3">
                {REGIONS.map((r) => (
                  <button
                    key={r.id}
                    onClick={() => setRegion(region?.id === r.id ? null : r)}
                    className={cn(
                      "truncate py-1 text-left text-[12.5px]",
                      region?.id === r.id ? "font-medium text-primary" : "text-muted-foreground hover:text-foreground",
                    )}
                  >
                    {r.name}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="flex items-center gap-3 border-t px-6 py-4">
          <div className="w-[150px]">
            {step === 1 && !ready && (
              <Button variant="ghost" onClick={() => setStep(2)} disabled={!!pull}>
                Skip for now
              </Button>
            )}
            {step === 2 && (
              <Button variant="ghost" onClick={() => onDone(null)}>
                Just open the map
              </Button>
            )}
          </div>
          <div className="flex-1">{dots}</div>
          <div className="flex w-[150px] justify-end">
            {step === 0 && <Button onClick={() => setStep(1)}>Get started</Button>}
            {step === 1 && (
              <Button onClick={() => setStep(2)} disabled={!ready}>
                Continue
              </Button>
            )}
            {step === 2 && <Button onClick={() => onDone({ focus, region })}>{region ? "Find spots" : "Open the map"}</Button>}
          </div>
        </div>
      </div>
    </div>
  );
}
