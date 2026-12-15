"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { ASSETS, type AssetId } from "@/lib/fit";
import { REGIONS, type Region } from "@/lib/constants";
import { DEFAULT_MODEL, pullModel, type LocalAI } from "@/lib/memo";
import { cn } from "@/lib/utils";
import { getAI } from "./site-intel";
import { Heading } from "./parts";

// First run: say what Pop Rocks is, get the local AI ready, then open the map on a real question.

export const SETUP_KEY = "poprocks.setup.v1";

function Card({ title, sub, children }: { title: string; sub: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-4 border-b py-3.5">
      <div className="min-w-0 flex-1">
        <div className="text-[14px] font-semibold">{title}</div>
        <div className="text-[12px] leading-snug text-muted-foreground">{sub}</div>
      </div>
      <div className="shrink-0">{children}</div>
    </div>
  );
}

// A fact on the welcome screen: a short label on the left, the plain-words detail on the right.
function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[104px_1fr] gap-4 border-b py-3 last:border-b-0">
      <div className="text-[12px] font-semibold text-muted-foreground">{label}</div>
      <div className="text-[13px] leading-[1.5] text-foreground/90">{children}</div>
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

  return (
    <div className="fixed inset-0 z-[100] grid place-items-center bg-[#070b10]/90 p-6 animate-in fade-in-0">
      <div className="relative flex max-h-full w-[800px] overflow-hidden rounded-[4px] border border-input bg-card shadow-[0_30px_80px_-30px_rgb(0_0_0/0.9)]">
        {/* The mascot gets the whole left side, on its own black so the art sits as drawn */}
        <div className="relative hidden w-[290px] shrink-0 overflow-hidden bg-[#0c0c0f] sm:block">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="mascot.jpg" alt="" className="absolute top-1/2 left-1/2 w-[340px] max-w-none -translate-x-1/2 -translate-y-1/2" />
        </div>

        <div className="flex min-w-0 flex-1 flex-col">
          <button onClick={onClose} className="absolute top-4 right-5 text-[12px] text-muted-foreground hover:text-foreground">
            Close
          </button>
          <div className="min-h-0 flex-1 overflow-y-auto px-9 pt-10 pb-6">
            {step === 0 && (
              <div>
                <h1 className="text-[40px] leading-none font-extrabold tracking-[-0.03em]">Pop Rocks</h1>
                <p className="mt-4 max-w-[420px] text-[16px] leading-[1.45] text-foreground/90">
                  See how much spare power the grid near any US site can deliver, and screen factory and depot sites in minutes instead of
                  waiting months on a utility study.
                </p>
                <div className="mt-7 border-t">
                  <Fact label="In the app">
                    <span className="num">{roundCount(counts.lines)}</span> transmission lines, <span className="num">{roundCount(counts.substations)}</span>{" "}
                    substations and <span className="num">{roundCount(counts.plants)}</span> power plants, plus utility prices, interconnection queues
                    and zoning for the Atoms markets. No account needed.
                  </Fact>
                  <Fact label="Local AI">
                    It drafts site memos and answers questions about what&apos;s nearby, running on this Mac so your searches stay private.
                  </Fact>
                </div>
              </div>
            )}

            {step === 1 && (
              <div>
                <h2 className="text-[26px] leading-tight font-extrabold tracking-[-0.02em]">Set up the local AI</h2>
                <p className="mt-2 max-w-[440px] text-[13px] leading-[1.5] text-muted-foreground">
                  A few minutes, once. You can skip it, and Pop Rocks will use a simpler built-in writer until you come back.
                </p>
                <div className="mt-6 grid border-t">
                  <Card title="Ollama" sub="A free app that runs AI models on your Mac">
                    {ai === undefined || checking ? (
                      <span className="text-[12px] text-muted-foreground">Looking</span>
                    ) : ai ? (
                      <span className="text-[12.5px] font-semibold text-primary">Running</span>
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
                      <span className="text-[12.5px] font-semibold text-primary">Ready</span>
                    ) : pull ? (
                      <span className="num text-[12px] text-muted-foreground">{pull.share != null ? `${Math.round(pull.share * 100)}%` : "Starting"}</span>
                    ) : (
                      <Button size="sm" disabled={!ai} onClick={download}>
                        Download
                      </Button>
                    )}
                  </Card>
                  {pull && (
                    <div className="pt-2">
                      <div className="h-[3px] bg-muted">
                        <div className="h-full bg-primary transition-[width]" style={{ width: `${(pull.share ?? 0) * 100}%` }} />
                      </div>
                      <div className="mt-1.5 text-[11.5px] text-muted-foreground">{pull.status}</div>
                    </div>
                  )}
                  {err && <p className="pt-2 text-[12px] text-coral">The download stopped: {err}</p>}
                  {ready && ai?.model && !ai.model.startsWith(DEFAULT_MODEL.split(":")[0]) && (
                    <p className="pt-2 text-[12px] text-muted-foreground">Using {ai.model}, which you already have.</p>
                  )}
                  {ai === null && !desktop && (
                    <p className="pt-2 text-[12px] leading-snug text-muted-foreground">The local AI works in the Pop Rocks Mac app. In a browser preview, skip this step.</p>
                  )}
                  {ai === null && desktop && (
                    <p className="pt-2 text-[12px] leading-snug text-muted-foreground">After installing, open Ollama once. Pop Rocks notices it within a few seconds.</p>
                  )}
                </div>
              </div>
            )}

            {step === 2 && (
              <div>
                <h2 className="text-[26px] leading-tight font-extrabold tracking-[-0.02em]">What are you looking for?</h2>
                <p className="mt-2 max-w-[440px] text-[13px] leading-[1.5] text-muted-foreground">
                  Pop Rocks will open on that market and pin the five best spots for it. You can change both any time.
                </p>
                <Heading className="mt-6 mb-1">Building type</Heading>
                <div className="grid">
                  {ASSETS.map((a) => (
                    <button
                      key={a.id}
                      onClick={() => setFocus(a.id)}
                      aria-pressed={focus === a.id}
                      className={cn(
                        "-mx-3 flex items-baseline justify-between border-l-2 py-[6px] pr-3 pl-[10px] text-left",
                        focus === a.id ? "border-primary bg-primary/[0.07] text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
                      )}
                    >
                      <span className={cn("text-[13.5px]", focus === a.id && "font-semibold")}>{a.name}</span>
                      <span className="num text-[11px] text-faint">{a.load}</span>
                    </button>
                  ))}
                </div>
                <p className="mt-2 text-[12px] leading-snug text-muted-foreground">{ASSETS.find((a) => a.id === focus)!.atoms}.</p>
                <Heading className="mt-5 mb-1">Market</Heading>
                <div className="grid grid-cols-3 gap-x-3">
                  {REGIONS.map((r) => (
                    <button
                      key={r.id}
                      onClick={() => setRegion(region?.id === r.id ? null : r)}
                      aria-pressed={region?.id === r.id}
                      className={cn(
                        "truncate py-[5px] text-left text-[13px]",
                        region?.id === r.id ? "font-semibold text-primary" : "text-muted-foreground hover:text-foreground",
                      )}
                    >
                      {r.name}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="flex items-center gap-3 border-t px-9 py-4">
            {step === 1 && !ready && (
              <Button variant="ghost" className="-ml-1 px-1" onClick={() => setStep(2)} disabled={!!pull}>
                Skip for now
              </Button>
            )}
            {step === 2 && (
              <Button variant="ghost" className="-ml-1 px-1" onClick={() => onDone(null)}>
                Just open the map
              </Button>
            )}
            <div className="ml-auto">
              {step === 0 && <Button onClick={() => setStep(1)}>Next</Button>}
              {step === 1 && (
                <Button onClick={() => setStep(2)} disabled={!ready}>
                  Next
                </Button>
              )}
              {step === 2 && <Button onClick={() => onDone({ focus, region })}>{region ? "Find spots" : "Open the map"}</Button>}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
