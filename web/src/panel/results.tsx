import * as api from "../api";
import type { Ask, Found, Pick, Start } from "../api";
import { count, miles, mw } from "../format";

type Props = {
  facts: Start;
  found: Found;
  ask: Ask;
  onOpen: (id: number) => void;
  onLight: (id: number | null) => void;
  onChange: () => void;
};

// The ranked list. Hovering a row lights its ring on the map.
export function Results({ facts, found, ask, onOpen, onLight, onChange }: Props) {
  const plant = facts.plants.find((p) => p.id === found.kind)!,
    w = ask.where;
  const place = !w
    ? "in the lower 48"
    : w.states
      ? `in ${w.kind === "region" ? "the " : ""}${w.label}`
      : `within 60 miles of ${w.label}`;
  const none = found.picks.length === 0;
  return (
    <section className="results">
      <button className="text back" onClick={onChange}>
        Change the plan
      </button>
      <h1 className="title">
        {none
          ? "Nothing here fits this plant"
          : found.powered
            ? `The best land for ${plant.one}`
            : "Nothing here is a likely yes"}
      </h1>
      <p className="lead">
        {count(found.sqft)} square feet, asking for {mw(found.mw)}. {funnel(found, place)}
      </p>
      {none ? (
        <p className="lead">Try a smaller plant, a wider area, or click a spot on the map to check it by itself.</p>
      ) : (
        <p className="heads">
          <span>Can the grid feed it? Estimated from public maps</span>
          <span>Score of 100</span>
        </p>
      )}
      <ol>
        {found.picks.map((s) => (
          <li key={s.id}>
            <button
              className="pick"
              onClick={() => onOpen(s.id)}
              onPointerEnter={() => onLight(s.id)}
              onPointerLeave={() => onLight(null)}
              onFocus={() => onLight(s.id)}
              onBlur={() => onLight(null)}
            >
              <span className="name">{s.name}</span>
              <span className="score">{s.score}</span>
              <span className="more">
                <span className={`level ${s.level}`}>{s.label}</span>
                {detail(s)}. {weighs(s)}.
              </span>
              {(s.flood || s.zoning) && <span className="warn">{[s.flood, s.zoning].filter(Boolean).join(". ")}</span>}
            </button>
          </li>
        ))}
      </ol>
      {!none && (
        <a className="text" href={`api/scout.csv?${api.scoutQuery(ask)}`} download>
          Download as a spreadsheet
        </a>
      )}
    </section>
  );
}

// What sets one site apart from the next
function detail(s: Pick) {
  const wire =
    s.supply_mi === null
      ? "no strong substation close by"
      : `${s.supply_kv ? `${s.supply_kv.toFixed(0)}\u00a0kV ` : ""}${s.supply_tap ? "line" : "substation"} ${miles(s.supply_mi)} away`;
  return `, ${wire}, ${s.cents.toFixed(1)}¢ a kWh`;
}

const WORDS: Record<string, string> = {
  power: "the grid",
  land: "land",
  people: "factory workers",
  price: "power price",
  freight: "freight",
  record: "other factories around",
};
// The score in words: what lifts this site the most and what holds it back
function weighs({ parts }: Pick) {
  const [best, ...rest] = [...parts].sort((a, b) => b.value - a.value);
  return `Best on ${WORDS[best.id]}, weakest on ${WORDS[rest[rest.length - 1].id]}`;
}

function funnel(f: Found, place: string) {
  const one = f.checked === 1;
  if (!f.checked) return `Pop Rocks has no open sites ${place} yet.`;
  if (!f.room)
    return `Pop Rocks knows ${count(f.checked)} open ${one ? "site" : "sites"} ${place}, and ${one ? "it is" : "all are"} too small for it.`;
  const start = `Of ${count(f.checked)} open ${one ? "site" : "sites"} ${place}, ${f.room === f.checked ? (one ? "it has" : "all have") : `${count(f.room)} ${f.room === 1 ? "has" : "have"}`} the acres`;
  if (!f.powered) return `${start}, but none is close enough to strong enough wires.`;
  if (f.powered > 0.97 * f.room)
    return `${start}, and nearly every one sits close to strong enough wires. The order comes down to land, workers and price.`;
  return `${start} and ${count(f.powered)} of those ${f.powered === 1 ? "sits" : "sit"} close to strong enough wires.`;
}
