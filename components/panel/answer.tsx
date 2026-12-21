"use client";

import { keyFacts, LEVEL_TEXT, type Answer } from "@/lib/answer";
import { fmtCap } from "@/lib/capacity";
import type { SiteReport } from "@/lib/score";
import { questionsFor, utilityText } from "@/lib/summary";
import { fmtNeed, needText, type Need } from "@/lib/uses";
import { cn } from "@/lib/utils";
import { Heading, LinkOut, Note, Row } from "./parts";

// The answer fills its band with color, so it reads from across the room. Text on it is dark ink.
const BAND = { yes: "bg-primary", maybe: "bg-amber", no: "bg-coral" } as const;

// The power score as a round gauge with a rounded end
function ScoreRing({ score }: { score: number }) {
  const r = 34, c = 2 * Math.PI * r; // drawn in an 80 unit box
  return (
    <div className="relative size-20 shrink-0" title="How strong the grid is around this spot, from distance, voltage and nearby plants">
      <svg viewBox="0 0 80 80" className="size-full -rotate-90">
        <circle cx="40" cy="40" r={r} fill="none" stroke="currentColor" strokeOpacity="0.2" strokeWidth="7" />
        {score > 0 && <circle cx="40" cy="40" r={r} fill="none" stroke="currentColor" strokeWidth="7" strokeLinecap="round" strokeDasharray={`${(score / 100) * c} ${c}`} className="transition-[stroke-dasharray] duration-500" />}
      </svg>
      <div className="absolute inset-0 grid place-content-center text-center">
        <span className="num text-[24px] leading-none font-extrabold">{score}</span>
        <span className="mt-0.5 text-[10.5px] leading-none font-medium">score</span>
      </div>
    </div>
  );
}

// Where the answer came from. A rule of thumb is marked plainly, never dressed up as a measurement.
function Basis({ answer, mw }: { answer: Answer; mw: number }) {
  const link = <LinkOut href={answer.source.url}>{answer.source.text}</LinkOut>;
  if (answer.basis === "map") return <>From the utility&apos;s own numbers: {link}. Confirm with them before signing anything.</>;
  return (
    <>
      Rule of thumb, not the utility&apos;s numbers.{" "}
      {answer.basis === "big"
        ? `${answer.utility} publishes up to ${fmtCap(answer.localMw ?? 0)} of spare capacity on local lines here, but ${fmtNeed(mw)} usually gets its own feed from a substation.`
        : "Spare capacity isn't published here, so only a load study from the utility can confirm it."}{" "}
      {link}.
    </>
  );
}

export function AnswerBand({ place, report, need, answer }: { place: string; report: SiteReport; need: Need; answer: Answer }) {
  return (
    <section aria-live="polite" className={cn("band -mx-6 px-6 pt-4 pb-5 text-ink", BAND[answer.level])}>
      <div className="flex items-center gap-4">
        <div className="min-w-0 flex-1">
          <div className="truncate text-[14px] font-semibold">{place}</div>
          <div className="num text-[13px]">Power for {needText(need)}</div>
          <div className="mt-1.5 text-[42px] leading-none font-extrabold tracking-[-0.035em]">{LEVEL_TEXT[answer.level]}</div>
        </div>
        <ScoreRing score={report.score} />
      </div>
      <p className="mt-3.5 text-[14px] leading-snug font-medium">{answer.why}</p>
      <p className="mt-2 text-[12px] leading-snug text-ink/80">
        <Basis answer={answer} mw={need.mw} />
      </p>
    </section>
  );
}

export function KeyFacts({ report, need }: { report: SiteReport; need: Need }) {
  return (
    <section>
      {keyFacts(report, need).map((f) => (
        <Row key={f.label} {...f} />
      ))}
    </section>
  );
}

export function WhoToCall({ report, need }: { report: SiteReport; need: Need }) {
  return (
    <section>
      <Heading>Who to call</Heading>
      <p className="text-[13.5px] leading-snug">{utilityText(report)}</p>
      <Note className="mt-2.5">What to ask them</Note>
      <div className="mt-1.5 grid gap-2">
        {questionsFor(report, need).map((q) => (
          <p key={q} className="border-l-2 border-candy pl-3 text-[13px] leading-snug">
            {q}
          </p>
        ))}
      </div>
    </section>
  );
}
