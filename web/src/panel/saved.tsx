import type { Saved, Start } from "../api";
import { count, mw } from "../format";

const SAYS = { yes: "Likely yes", maybe: "Possibly", no: "Unlikely" };

export function SavedSites({ facts, rows, onOpen, onForget }: { facts: Start; rows: Saved[]; onOpen: (s: Saved) => void; onForget: (id: number) => void }) {
  return (
    <section className="results">
      <h2>Saved sites</h2>
      {rows.length === 0 && <p className="lead">Nothing saved yet. Open a site and press Save.</p>}
      <ol>
        {rows.map((s) => (
          <li key={s.id}>
            <button className="pick" onClick={() => onOpen(s)}>
              <span className="name">{s.name}</span>
              <span className="score">{s.score}</span>
              <span className="bar" aria-hidden="true">
                <i style={{ width: `${s.score}%` }} />
              </span>
              <span className={`level ${s.level}`}>{SAYS[s.level]}</span>
              <span className="more">
                {facts.plants.find((p) => p.id === s.kind)?.name}, {count(s.sqft)} sq ft, {mw(s.mw)}
              </span>
            </button>
            <button className="text" onClick={() => onForget(s.id)} aria-label={`Remove ${s.name}`}>
              Remove
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}
