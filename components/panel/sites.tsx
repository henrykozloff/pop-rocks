"use client";

import { useRef } from "react";
import { LEVEL_TEXT } from "@/lib/answer";
import { MAX_SITES, type RankedSite, type Unplaced } from "@/lib/sitelist";
import { needText, type Need } from "@/lib/uses";
import { Fold, Note, TextButton } from "./parts";
import { ListRow } from "./spots";
import { LEVEL_CLS } from "./uses";

// Sites you saved from the map and sites from a spreadsheet, in one list, ranked for the project
// you have picked. Kept on this computer only.
export function Sites(p: {
  need: Need;
  ranked: RankedSite[];
  count: number;
  unplaced: Unplaced[];
  busy: string | null;
  note: string | null;
  open: { lon: number; lat: number } | null;
  onOpen: (s: RankedSite) => void;
  onRemove: (s: RankedSite) => void;
  onFile: (f: File) => void;
  onSample: () => void;
  onExport: () => void;
  onClear: () => void;
}) {
  const file = useRef<HTMLInputElement>(null);
  return (
    <Fold title="Your sites" aside={p.count ? String(p.count) : undefined}>
      {p.count === 0 ? (
        <Note className="mb-3">
          Save a site to compare it with others, or bring a spreadsheet of up to {MAX_SITES} addresses. Pop Rocks ranks them for what you want to power. The list stays on this computer.
        </Note>
      ) : (
        <>
          <Note className="mb-1">Ranked for {needText(p.need)}</Note>
          {p.ranked.map((s) => (
            <ListRow
              key={`${s.lon},${s.lat},${s.name}`}
              n={s.n}
              title={s.name}
              text={s.facts || undefined}
              tag={s.blocked ? "Zoned against it" : LEVEL_TEXT[s.answer.level]}
              tagCls={s.blocked ? "text-coral" : LEVEL_CLS[s.answer.level]}
              open={!!p.open && Math.abs(p.open.lon - s.lon) < 1e-5 && Math.abs(p.open.lat - s.lat) < 1e-5}
              onOpen={() => p.onOpen(s)}
              onRemove={() => p.onRemove(s)}
            />
          ))}
        </>
      )}
      {p.unplaced.length > 0 && (
        <div className="mt-2 text-[11.5px] leading-snug text-amber">
          {p.unplaced.map((u) => (
            <div key={u.input.row}>
              Row {u.input.row}, {u.input.name}: {u.why.toLowerCase()}
            </div>
          ))}
        </div>
      )}
      {p.busy && <Note className="mt-2">{p.busy}</Note>}
      {p.note && <p className="mt-2 text-[12.5px] leading-snug text-amber">{p.note}</p>}
      <input
        ref={file}
        type="file"
        accept=".csv,.tsv,.txt,text/csv"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) p.onFile(f);
          e.target.value = "";
        }}
      />
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5">
        <TextButton strong onClick={() => file.current?.click()}>
          Add a spreadsheet
        </TextButton>
        {p.count > 0 ? (
          <>
            <TextButton onClick={p.onExport}>Save as CSV</TextButton>
            <TextButton onClick={p.onClear}>Remove all</TextButton>
          </>
        ) : (
          <TextButton onClick={p.onSample}>Try a sample</TextButton>
        )}
      </div>
    </Fold>
  );
}
