import { useId } from "react";
import * as api from "../api";
import type { Asked, Held, Start } from "../api";
import { count, isAll, tight } from "../format";
import { By, EARTH, holds, Kinds, Reach, robots, signed, Sqft, Waiting, Wants, type Heard } from "./parts";

type Props = {
  facts: Start;
  held: Held;
  asked: Asked; // the newest question, which may still be loading
  heard: Heard | null;
  onHeard: (heard: null) => void;
  onAsk: (change: Partial<Asked>) => void;
  onOpen: (id: number) => void;
  onLight: (id: number | null) => void;
  came: { id: number; name: string } | null; // the building whose page they came from
  backTo: string;
  onBack: () => void;
};

const NAMED = 40;
const IN_ONE = 10; // buildings in one letter, the same number as in poprocks/engine.py

// Everything one owner has on the map, the easiest to automate first
export function OwnerPage(p: Props) {
  const { facts, held, asked, heard, onHeard, onAsk, onOpen, onLight, came, backTo, onBack } = p;
  const id = useId();
  const left = held.fit - held.rows.length;
  // The letter is about the easiest ones, and about the one they came from
  const listed = held.rows.slice(0, IN_ONE),
    others = Math.min(held.fit, IN_ONE) - 1,
    also = came && !listed.some((r) => r.id === came.id) ? came : null;
  return (
    <section className="results saved">
      <button className="text back" onClick={onBack}>
        {backTo}
      </button>
      <h1 className="title">{held.name}</h1>
      <p className="lead">{told(held)}</p>
      {held.names.length > 1 && (
        <details className="sources">
          <summary>The {count(held.names.length)} names they are under</summary>
          <ul>
            {held.names.slice(0, NAMED).map((n) => (
              <li key={n.name}>
                {n.name}, {n.count}
              </li>
            ))}
            {held.names.length > NAMED && <li>And {count(held.names.length - NAMED)} more</li>}
          </ul>
        </details>
      )}
      <div className="ask">
        <label htmlFor={id}>Automation to run</label>
        <Kinds id={id} facts={facts} kind={asked.kind} onKind={(kind) => onAsk({ kind })} />
      </div>
      <Sqft
        label="Square feet they need"
        sqft={held.need}
        least={5000}
        most={facts.max_sqft}
        onSet={(need) => onAsk({ need })}
        onClear={() => onAsk({ need: null })}
      />
      <Wants wants={asked.wants} onWants={(wants) => onAsk({ wants })} />
      <By by={asked.by} onBy={(by) => onAsk({ by })} />
      <Waiting heard={heard} onHeard={onHeard} />
      <ol>
        {held.rows.map((r) => (
          <li key={r.id}>
            <button
              className="pick"
              onClick={() => onOpen(r.id)}
              onPointerEnter={() => onLight(r.id)}
              onPointerLeave={() => onLight(null)}
              onFocus={() => onLight(r.id)}
              onBlur={() => onLight(null)}
            >
              <span className="name">{r.name}</span>
              <span className="score">{r.service.says}</span>
              <span className="more">
                {r.space ? `${count(r.space)} of ${count(r.building.sqft)}` : count(r.building.sqft)} sq ft in {r.place}
                {isAll(r.service.share) ? <br /> : <Reach service={r.service} />}
                {tight(
                  held.wants
                    ? `${holds(r.service, held.wants)}.`
                    : `${holds(r.service)}. ${r.space ? "That" : "The whole floor"} takes ${count(r.service.need_amps)} amps.`,
                )}
                {r.day && !isAll(r.day.own) && ` ${tight(r.day.says)}`}
                {r.owner && r.owner.name !== held.name && <span className="note">Under the name {r.owner.name}</span>}
              </span>
            </button>
          </li>
        ))}
      </ol>
      <p className="fine">
        {left > 0 &&
          `These are the ${held.rows.length} easiest to power. ${left === 1 ? "One more is" : `The other ${count(left)} are`} on the map. `}
        The owner comes from public parcel maps, which can lag a sale by some months. Most landlords keep each building
        in a company of its own, so Pop Rocks goes by where the tax bill is mailed. A tax agent's address can mix a few
        landlords. {!asked.wants && robots(asked.kind)}
      </p>
      {held.rows.length > 0 && (
        <>
          <a className="text" href={api.holdsFile(held.id, "list.csv", asked)} download>
            {held.fit === 1 ? "Download as a spreadsheet" : `Download all ${count(held.fit)} as a spreadsheet`}
          </a>
          <a className="text" href={api.holdsFile(held.id, "list.kml", asked)} download>
            {EARTH}
          </a>
          <a className="text" href={api.holdsLetter(held.id, asked, also?.id ?? null)} download>
            {also
              ? `Download a letter about ${also.name}${others > 0 ? ` and the ${others === 1 ? "easiest" : `${others} easiest`}` : ""}`
              : held.fit > IN_ONE
                ? `Download a letter about the ${IN_ONE} easiest`
                : "Download a letter to them"}
          </a>
          <p className="fine">{signed(listed.map((r) => r.owner))}</p>
          {held.fit > 300 && <p className="fine">With this many the spreadsheet takes a few seconds to start.</p>}
        </>
      )}
    </section>
  );
}

function told({ count: n, sqft, names, mail, mailed, states, runs, need, wants, fit }: Held) {
  const many = names.length > 1,
    where = states.length > 1 ? `in ${states.length} states` : `in ${states[0]}`;
  const size = sqft >= 1e6 ? `${(sqft / 1e6).toFixed(1)} million` : count(sqft);
  const start =
    n === 1
      ? `One building on the map, with ${size} square feet of ground floor.`
      : `${count(n)} buildings on the map ${where}, with ${size} square feet of ground floor between them.`;
  const post = mail
    ? ` ${n === 1 ? "Its" : `${mailed > 0.98 ? "Their" : mailed > 0.5 ? "Most of their" : "Many of their"}`} tax bills go to ${mail}.`
    : "";
  const under = many ? ` They are under ${count(names.length)} names.` : "";
  const them = wants && `the ${wants} they ask for`;
  const could = !runs
    ? `none likely has ${them || "the power to run its whole floor"}`
    : them
      ? `${runs === 1 ? "one" : count(runs)} likely ${runs === 1 ? "has" : "have"} ${them}`
      : `${runs === 1 ? "one" : count(runs)} could likely run the whole floor on the power ${runs === 1 ? "it has" : "they have"}`;
  if (!need) return `${start}${under}${post}${n === 1 ? "" : ` ${could[0].toUpperCase()}${could.slice(1)}.`}`;
  const room = `room for ${count(need)} square feet`;
  if (!fit) return `${start}${under}${post} ${n === 1 ? "It doesn't have" : "None of them has"} ${room}.`;
  const has =
      n === 1 ? "It has" : fit === n ? "All of them have" : `${count(fit)} of them ${fit === 1 ? "has" : "have"}`,
    all = them
      ? `give them ${them.replace(" they ask for", "")}`
      : `run all of that on ${runs > 1 ? "their" : "its"} part of the building's power`;
  const does =
    fit === 1
      ? runs
        ? "could likely"
        : "likely can't"
      : !runs
        ? "none likely could"
        : `${runs === fit ? "all" : count(runs)} could likely`;
  return `${start}${under}${post} ${has} ${room}, and ${does} ${all}.`;
}
