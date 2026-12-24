import * as api from "../api";
import type { Ask, Found, Start } from "../api";
import { count, mw } from "../format";

// The ranked list. Hovering a row lights its ring on the map.
export function Results({ facts, found, ask, onOpen, onLight, onChange }: { facts: Start; found: Found; ask: Ask; onOpen: (id: number) => void; onLight: (id: number | null) => void; onChange: () => void }) {
  const plant = facts.plants.find((p) => p.id === found.kind)!;
  const place = !ask.where ? "the lower 48" : ask.where.kind === "state" ? ask.where.label : `60 miles of ${ask.where.label}`;
  return (
    <section className="results">
      <button className="text back" onClick={onChange}>
        Change the plan
      </button>
      <h2>{found.picks.length ? `The best land for ${plant.one}` : "Nothing here fits this plant"}</h2>
      <p className="lead">
        {count(found.sqft)} square feet, asking for {mw(found.mw)}. {found.checked === 0 ? `Pop Rocks has no sites within ${place} yet.` : funnel(found, place)}
      </p>
      {found.picks.length === 0 && <p className="lead">Try a smaller plant, a wider area, or click a spot on the map to check it by itself.</p>}
      <ol>
        {found.picks.map((s) => (
          <li key={s.id}>
            <button className="pick" onClick={() => onOpen(s.id)} onPointerEnter={() => onLight(s.id)} onPointerLeave={() => onLight(null)} onFocus={() => onLight(s.id)} onBlur={() => onLight(null)}>
              <span className="name">{s.name}</span>
              <span className="score">{s.score}</span>
              <span className="bar" aria-hidden="true">
                <i style={{ width: `${s.score}%` }} />
              </span>
              <span className={`level ${s.level}`}>{s.label}</span>
              <span className="more">{s.reach_mw > found.mw ? `room to grow to ${s.reach_mw} MW` : `${s.cents.toFixed(1)}¢ a kWh`}</span>
            </button>
          </li>
        ))}
      </ol>
      {found.picks.length > 0 && (
        <a className="text" href={`api/scout.csv?${api.scoutQuery(ask)}`} download="pop-rocks-sites.csv">
          Download as a spreadsheet
        </a>
      )}
    </section>
  );
}

function funnel(f: Found, place: string) {
  const start = `Of ${count(f.checked)} open sites ${place.startsWith("60") ? "within" : "in"} ${place}, ${f.room === f.checked ? "all" : count(f.room)} have the acres`;
  if (f.powered === f.room) return `${start}, and each one sits close enough to the right wires. The order comes down to land, price and freight.`;
  return `${start} and ${count(f.powered)} of those likely have the power.`;
}
