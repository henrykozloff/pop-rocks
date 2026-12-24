import type { Saved, Start } from "../api";
import { count, mw } from "../format";

const SAYS = { yes: "Likely yes", maybe: "Possibly", no: "Unlikely" };

type Props = {
  facts: Start;
  rows: Saved[];
  onOpen: (s: Saved) => void;
  onForget: (id: number) => void;
  onLight: (id: number | null) => void;
};

export function SavedSites({ facts, rows, onOpen, onForget, onLight }: Props) {
  return (
    <section className="results">
      <h1 className="title">Saved sites</h1>
      {rows.length === 0 && <p className="lead">Nothing saved yet. Open a site and press Save.</p>}
      <ol>
        {rows.map((s) => (
          <li key={s.id}>
            <button
              className="pick"
              onClick={() => onOpen(s)}
              onPointerEnter={() => onLight(s.id)}
              onPointerLeave={() => onLight(null)}
              onFocus={() => onLight(s.id)}
              onBlur={() => onLight(null)}
            >
              <span className="name">{s.name}</span>
              <span className="score">{s.score}</span>
              <span className="more">
                <span className={`level ${s.level}`}>{SAYS[s.level]}</span>,{" "}
                {facts.plants.find((p) => p.id === s.kind)?.name ?? s.kind}, {count(s.sqft)} sq ft, {mw(s.mw)}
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
