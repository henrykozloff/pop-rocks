import { useEffect, useId, useState } from "react";
import * as api from "../api";
import type { Ask, Place, Start } from "../api";
import { count, mw } from "../format";

// The first screen: the problem in two sentences, then what you want to build.
export function StartPanel({ facts, ask, busy, onAsk, onGo }: { facts: Start; ask: Ask; busy: string; onAsk: (a: Ask) => void; onGo: (a: Ask) => void }) {
  const plant = facts.plants.find((p) => p.id === ask.kind)!;
  const planned = (plant.watts * ask.sqft) / 1e6;
  const [own, setOwn] = useState(ask.mw !== null);
  const kind = useId(), size = useId(), power = useId();
  // The slider moves by feel: small steps for small plants, big steps for big ones
  const lo = Math.log(facts.min_sqft), hi = Math.log(facts.max_sqft);
  const round = (v: number) => (v < 200_000 ? Math.round(v / 10_000) * 10_000 : v < 1_000_000 ? Math.round(v / 50_000) * 50_000 : Math.round(v / 100_000) * 100_000);

  return (
    <form
      className="start"
      onSubmit={(e) => {
        e.preventDefault();
        onGo(ask);
      }}
    >
      <h1>Find land that can power an automated factory</h1>
      <p className="lead">
        Robots work day and night, so an automated factory is only as good as its power supply. But land usually gets picked first. Then a utility needs {facts.wait.study} to study a big new load, and {facts.wait.line} if it has to extend a line (
        <a href={facts.wait.url} target="_blank" rel="noreferrer">
          {facts.wait.short}, {facts.wait.as_of}
        </a>
        ).
      </p>
      <p className="lead">
        Pop Rocks starts with the power. It checks {count(facts.sites)} open, flat sites against the real wires around them, then shows your factory running on that grid.
      </p>

      <div className="field">
        <label htmlFor={kind}>What will it make?</label>
        <select id={kind} value={ask.kind} onChange={(e) => onAsk({ ...ask, kind: e.target.value })}>
          {facts.plants.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor={size}>How big is it?</label>
        <output>{count(ask.sqft)} square feet</output>
        <input id={size} type="range" min={0} max={1000} value={Math.round(((Math.log(ask.sqft) - lo) / (hi - lo)) * 1000)} aria-valuetext={`${count(ask.sqft)} square feet`}
          style={{ "--at": `${((Math.log(ask.sqft) - lo) / (hi - lo)) * 100}%` } as React.CSSProperties}
          onChange={(e) => onAsk({ ...ask, sqft: Math.min(facts.max_sqft, Math.max(facts.min_sqft, round(Math.exp(lo + (Number(e.target.value) / 1000) * (hi - lo))))) })} />
      </div>
      <div className="field">
        {own ? (
          <>
            <label htmlFor={power}>Power it needs, in MW</label>
            <input id={power} type="number" min={0.1} max={2000} step="any" inputMode="decimal" autoFocus value={ask.mw ?? ""} placeholder={planned.toFixed(1)} onChange={(e) => onAsk({ ...ask, mw: e.target.value ? Number(e.target.value) : null })} />
            <button type="button" className="text" onClick={() => (setOwn(false), onAsk({ ...ask, mw: null }))}>
              Use the estimate, {mw(planned)}
            </button>
          </>
        ) : (
          <>
            <span className="label">Power it needs</span>
            <output>About {mw(planned)}</output>
            <button type="button" className="text" onClick={() => setOwn(true)}>
              Type my own number
            </button>
            <details>
              <summary>How that is worked out</summary>
              <p>{plant.why} The survey is EIA MECS, 2022.</p>
            </details>
          </>
        )}
      </div>
      <Where value={ask.where} onPick={(where) => onAsk({ ...ask, where })} />
      <div className="go">
        <button className="solid" disabled={!!busy}>
          {busy ? "Checking the grid" : "Find sites"}
        </button>
      </div>
    </form>
  );
}

function Where({ value, onPick }: { value: Place | null; onPick: (p: Place | null) => void }) {
  const [text, setText] = useState(value?.label ?? "");
  const [hits, setHits] = useState<Place[]>([]);
  const [at, setAt] = useState(0);
  const id = useId(), open = hits.length > 0;

  useEffect(() => {
    if (!text.trim() || text === value?.label) return setHits([]);
    let live = true;
    const wait = setTimeout(() => api.search(text).then((h) => live && (setHits(h), setAt(0)), () => {}), 120);
    return () => {
      live = false;
      clearTimeout(wait);
    };
  }, [text, value]);

  const pick = (p: Place) => {
    setText(p.label);
    setHits([]);
    onPick(p);
  };
  return (
    <div className="field where">
      <label htmlFor={id}>Where?</label>
      <input id={id} type="text" role="combobox" aria-expanded={open} aria-controls={`${id}-list`} aria-activedescendant={open ? `${id}-${at}` : undefined} autoComplete="off" placeholder="Anywhere in the lower 48" value={text}
        onChange={(e) => {
          setText(e.target.value);
          if (value) onPick(null);
        }}
        onKeyDown={(e) => {
          if (!open) return;
          if (e.key === "ArrowDown") setAt((at + 1) % hits.length);
          else if (e.key === "ArrowUp") setAt((at + hits.length - 1) % hits.length);
          else if (e.key === "Enter") pick(hits[at]);
          else if (e.key === "Escape") setHits([]);
          else return;
          e.preventDefault();
        }}
        onBlur={() => setTimeout(() => setHits([]), 150)} />
      {open && (
        <ul id={`${id}-list`} role="listbox">
          {hits.map((h, i) => (
            <li key={`${h.kind}${h.label}`} id={`${id}-${i}`} role="option" aria-selected={i === at} onPointerDown={(e) => (e.preventDefault(), pick(h))}>
              <span>{h.label}</span>
              <span>{h.sub}</span>
            </li>
          ))}
        </ul>
      )}
      <small>A state, town, ZIP code or coordinates</small>
    </div>
  );
}
