import { useId } from "react";
import * as api from "../api";
import type { Held, Start } from "../api";
import { count, isAll, tight } from "../format";
import { By, holds, Kinds, Reach, robots, Waiting, type Heard } from "./parts";

type Props = {
  facts: Start;
  held: Held;
  kind: string;
  by: string | null;
  heard: Heard | null;
  onHeard: (heard: null) => void;
  onKind: (kind: string) => void;
  onBy: (by: string | null) => void;
  onOpen: (at: { lon: number; lat: number }) => void;
  onLight: (id: number | null) => void;
  backTo: string;
  onBack: () => void;
};

const NAMED = 40;

// Everything one owner has on the map, the easiest to automate first
export function OwnerPage(p: Props) {
  const { facts, held, kind, by, heard, onHeard, onKind, onBy, onOpen, onLight, backTo, onBack } = p;
  const id = useId();
  const left = held.count - held.rows.length;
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
        <Kinds id={id} facts={facts} kind={kind} onKind={onKind} />
      </div>
      <By by={by} onBy={onBy} />
      <Waiting heard={heard} onHeard={onHeard} />
      <ol>
        {held.rows.map((r) => (
          <li key={r.id}>
            <button
              className="pick"
              onClick={() => onOpen(r)}
              onPointerEnter={() => onLight(r.id)}
              onPointerLeave={() => onLight(null)}
              onFocus={() => onLight(r.id)}
              onBlur={() => onLight(null)}
            >
              <span className="name">{r.name}</span>
              <span className="score">{r.service.says}</span>
              <span className="more">
                {count(r.building.sqft)} sq ft in {r.place}
                {isAll(r.service.share) ? <br /> : <Reach service={r.service} />}
                {tight(
                  `${holds(r.service)}. The whole floor takes ${count(Math.round(r.service.need_amps / 10) * 10)} amps.`,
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
        landlords. {robots(kind)}
      </p>
      <a className="text" href={api.holdsCsv(held.id, kind, by)} download>
        {held.count === 1 ? "Download as a spreadsheet" : `Download all ${count(held.count)} as a spreadsheet`}
      </a>
      {held.count > 300 && <p className="fine">With this many it takes a few seconds to start.</p>}
    </section>
  );
}

function told({ count: n, sqft, names, mail, mailed, states, runs }: Held) {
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
  const power =
    n === 1
      ? ""
      : runs
        ? ` ${runs === 1 ? "One" : count(runs)} could likely run the whole floor on the power ${runs === 1 ? "it has" : "they have"}.`
        : " None likely has the power to run its whole floor.";
  return `${start}${under}${post}${power}`;
}
