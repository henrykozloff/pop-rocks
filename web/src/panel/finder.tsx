import { useEffect, useId, useState } from "react";
import * as api from "../api";
import type { Match, Matches, Need, Start } from "../api";
import { count, miles, mw, tight } from "../format";
import { typed } from "./parts";

type Props = {
  facts: Start;
  need: Need;
  found: Matches;
  onNeed: (change: Partial<Need>) => void;
  onOpen: (at: { lon: number; lat: number }) => void;
  onLight: (id: number | null) => void;
  backTo: string;
  onBack: () => void;
  onLand: () => void;
};

// For a client with a need and no building yet: the buildings in one place whose power likely covers it
export function Finder({ facts, need, found, onNeed, onOpen, onLight, backTo, onBack, onLand }: Props) {
  const kind = useId(),
    size = useId(),
    now = count(need.sqft);
  const [text, setText] = useState(now);
  useEffect(() => setText(now), [now]);
  const set = () => {
    const sqft = Math.round(typed(text));
    if (!(sqft >= 20_000 && sqft <= facts.max_sqft)) return setText(now);
    if (sqft !== need.sqft) onNeed({ sqft });
  };
  const where = need.where,
    inside = !!where?.states;
  return (
    <section className="results">
      <button className="text back" onClick={onBack}>
        {backTo}
      </button>
      <h1 className="title">
        Buildings {!where ? "in the lower 48" : inside ? `in ${place(need)}` : `near ${where.label}`}
      </h1>
      {where?.sub === "Address not mapped" && (
        <p className="lead">
          That address isn't on the map, but its {inside ? "state" : "town"} is. If you see the building on the map,
          click it.
        </p>
      )}
      <form className="card need" onSubmit={(e) => (e.preventDefault(), set())}>
        <div className="ask">
          <label htmlFor={kind}>Automation</label>
          <select id={kind} value={need.kind} onChange={(e) => onNeed({ kind: e.target.value })}>
            {facts.plants.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
        <div className="ask">
          <label htmlFor={size}>Square feet to automate</label>
          <input
            id={size}
            type="text"
            inputMode="numeric"
            value={text}
            onChange={(e) => setText(e.target.value)}
            onBlur={set}
            onFocus={(e) => e.target.select()}
          />
        </div>
        <p role="status">{told(found, need)}</p>
        {found.split && (
          <p>
            {found.split.count} buildings of about {count(found.split.sqft)} would likely work, because each brings its
            own service.{" "}
            <button type="button" className="link" onClick={() => onNeed({ sqft: found.split!.sqft })}>
              Find those
            </button>
          </p>
        )}
      </form>
      <ol>
        {found.picks.map((b) => (
          <li key={b.id}>
            <button
              className="pick"
              onClick={() => onOpen(b)}
              onPointerEnter={() => onLight(b.id)}
              onPointerLeave={() => onLight(null)}
              onFocus={() => onLight(b.id)}
              onBlur={() => onLight(null)}
            >
              <span className="name">{b.name}</span>
              <span>{count(b.sqft)} sq ft</span>
              <span className="more">
                {b.place && `${b.place}. `}
                {b.factory && "Built as a factory. "}
                <span className={`level ${b.all ? "yes" : "no"}`}>
                  {b.all ? "Likely runs all of it" : `Likely runs ${about(b.runs)}`}
                </span>
                . {more(b)}
              </span>
            </button>
          </li>
        ))}
      </ol>
      {found.picks.length > 0 ? (
        <>
          <p className="fine">
            What each one runs is a guess from its size, or from being a factory, so ask for the amps on the main
            switchgear before a tour. Pop Rocks can't tell which ones are for lease or sale.
          </p>
          <a className="text" href={`api/find.csv?${api.needQuery(need)}`} download>
            Download as a spreadsheet
          </a>
        </>
      ) : (
        <button className="text" onClick={onLand}>
          Search open land for a new plant instead
        </button>
      )}
    </section>
  );
}

const place = ({ where }: Need) => (where!.kind === "region" ? `the ${where!.label}` : where!.label);
const about = (sqft: number) => (sqft < 500 ? "none of it" : `about ${count(Math.round(sqft / 1000) * 1000)}`);

// The whole answer in a few sentences: how many there are, how many likely do it, and what to do when none would
function told(f: Matches, need: Need) {
  const around = need.where && !need.where.states ? `within 15 miles` : "there";
  if (!f.checked) return `Pop Rocks has no building of 50,000 square feet or more ${around}. Try a bigger town.`;
  const one = f.fit === 1;
  const start = f.fit
    ? `${count(f.fit)} of the ${count(f.checked)} buildings ${around} ${one ? "is" : "are"} the right size`
    : `None of the ${count(f.checked)} buildings ${around} is the right size`;
  const end = !f.fit
    ? "."
    : f.does === 0
      ? `, but none likely has the ${mw(f.mw)} it takes.`
      : f.does === f.fit
        ? `, and ${one ? "it" : "every one"} likely has the ${mw(f.mw)} it takes.`
        : `, and ${count(f.does)} likely ${f.does === 1 ? "has" : "have"} the ${mw(f.mw)} it takes.`;
  return tight(start + end);
}

// What the grid outside could add
function more(b: Match) {
  if (b.spare === 0) return "The utility shows no spare room close by.";
  if (b.spare !== null)
    return b.level === "yes"
      ? `The utility shows ${mw(b.spare)} spare close by.`
      : `The utility shows only ${mw(b.spare)} spare close by.`;
  if (b.supply_mi === null) return "No strong substation is close by.";
  const kv = b.supply_kv ? `${b.supply_kv.toFixed(0)}\u00a0kV ` : "";
  return `${kv ? "A" : "The closest"} ${kv}${b.supply_tap ? "line" : "substation"} is ${miles(b.supply_mi)} away.`;
}
