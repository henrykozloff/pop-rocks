"use client";

import { beats, NEARBY_MI, type Spot } from "@/lib/spots";
import { LEVEL_TEXT, type Answer } from "@/lib/answer";
import { fmtMi } from "@/lib/score";
import { fmtNeed, type Need } from "@/lib/uses";
import { cn } from "@/lib/utils";
import { Heading, Note, TextButton } from "./parts";
import { LEVEL_CLS } from "./uses";

// One line in a ranked list, with the same number the spot wears on the map
export function ListRow({ n, title, text, tag, tagCls, open, onOpen, onRemove }: { n: number; title: string; text?: string; tag: string; tagCls: string; open?: boolean; onOpen: () => void; onRemove?: () => void }) {
  return (
    <div className={cn("group/row relative -mx-2.5 rounded-lg", open ? "bg-primary/[0.2]" : "hover:bg-secondary/80")}>
      <button onClick={onOpen} className="flex w-full items-start gap-3 px-2.5 py-2 text-left">
        <span className="num w-5 shrink-0 pt-px text-[12px] text-faint">{n}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13.5px]">{title}</span>
          {text && <span className="block text-[11.5px] leading-snug text-muted-foreground">{text}</span>}
        </span>
        <span className={cn("shrink-0 text-[12.5px] font-semibold", tagCls, onRemove && "group-hover/row:invisible group-focus-within/row:invisible")}>{tag}</span>
      </button>
      {onRemove && (
        <button onClick={onRemove} aria-label={`Remove ${title}`} className="absolute top-2 right-2.5 text-[12.5px] text-muted-foreground opacity-0 group-hover/row:opacity-100 hover:text-foreground focus-visible:opacity-100">
          Remove
        </button>
      )}
    </div>
  );
}

export type ViewSearch = { spots: Spot[] | null; share: number | null; note: string | null };

// The best spots near the picked site, or the top twenty across the part of the map in view
export function Spots(p: {
  need: Need;
  here: Answer | null;
  nearby: Spot[] | null;
  view: ViewSearch;
  site: { lon: number; lat: number } | null;
  ready: boolean;
  onOpen: (s: Spot) => void;
  onSearch: () => void;
  onExport: () => void;
  onClear: () => void;
}) {
  const { spots, share, note } = p.view;
  const isOpen = (s: Spot) => !!p.site && Math.abs(s.lon - p.site.lon) < 1e-5 && Math.abs(s.lat - p.site.lat) < 1e-5;
  const row = (s: Spot, title: string) => (
    <ListRow key={s.n} n={s.n} title={title} text={[s.facts, s.answer.why].filter(Boolean)[0]} tag={LEVEL_TEXT[s.answer.level]} tagCls={LEVEL_CLS[s.answer.level]} open={isOpen(s)} onOpen={() => p.onOpen(s)} />
  );
  const busy = share !== null;

  return (
    <section className="print:hidden">
      {spots ? (
        <>
          <Heading right={`Top ${spots.length} in view`}>Best spots for {fmtNeed(p.need.mw)}</Heading>
          {spots.map((s) => row(s, s.name))}
          <div className="mt-2.5 flex gap-5">
            <TextButton strong onClick={p.onExport}>
              Save as CSV
            </TextButton>
            <TextButton onClick={p.onSearch}>Search this view again</TextButton>
            <TextButton onClick={p.onClear}>Clear</TextButton>
          </div>
        </>
      ) : (
        <>
          {p.site && (
            <>
              <Heading right={`Within ${NEARBY_MI} miles`}>Best spots nearby</Heading>
              {!p.nearby ? (
                <Note>Checking the land around it</Note>
              ) : p.nearby.length === 0 ? (
                <Note>Nothing this close is likely to carry {fmtNeed(p.need.mw)}.</Note>
              ) : (
                <>
                  {p.here && p.here.level !== "yes" && beats(p.nearby[0], p.here) && <Note className="mb-1">A short move gets a better answer.</Note>}
                  {p.nearby.map((s) => row(s, `${fmtMi(s.mi)} ${s.dir}`))}
                </>
              )}
            </>
          )}
          <button
            onClick={p.onSearch}
            disabled={!p.ready || busy}
            className={cn("relative h-11 w-full overflow-hidden rounded-xl border border-input text-[13.5px] font-semibold hover:border-primary disabled:opacity-60", p.site && "mt-3")}
          >
            <span className="absolute inset-y-0 left-0 bg-primary/[0.25] transition-[width]" style={{ width: `${(share ?? 0) * 100}%` }} />
            <span className="relative">{busy ? "Checking the land in view" : "Find the 20 best spots in view"}</span>
          </button>
        </>
      )}
      {note && <p className="mt-2 text-[12.5px] leading-snug text-amber">{note}</p>}
    </section>
  );
}
