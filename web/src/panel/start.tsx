import { useEffect, useId, useRef, useState } from "react";
import * as api from "../api";
import type { Ask, Check, Place, Start } from "../api";
import { count, mw } from "../format";

type Props = {
  facts: Start;
  ask: Ask;
  check: Check | null;
  busy: string;
  onAsk: (a: Ask) => void;
  onGo: (a: Ask) => void;
  onSpot: (p: Place) => void;
};

// The first screen: the problem, then what you want to build. The map answers while the slider moves.
export function StartPanel({ facts, ask, check, busy, onAsk, onGo, onSpot }: Props) {
  const plant = facts.plants.find((p) => p.id === ask.kind)!;
  const planned = (plant.watts * ask.sqft) / 1e6;
  const [own, setOwn] = useState(ask.mw !== null);
  const [text, setText] = useState(ask.where?.label ?? "");
  const [lost, setLost] = useState(false);
  const kind = useId(),
    size = useId(),
    power = useId();
  // The slider moves by feel: small steps for small plants, big steps for big ones
  const lo = Math.log(facts.min_sqft),
    hi = Math.log(facts.max_sqft),
    at = (Math.log(ask.sqft) - lo) / (hi - lo);
  const round = (v: number) =>
    v < 200_000
      ? Math.round(v / 10_000) * 10_000
      : v < 1_000_000
        ? Math.round(v / 50_000) * 50_000
        : Math.round(v / 100_000) * 100_000;

  const go = async () => {
    let where = ask.where;
    // Something typed but never picked from the list still counts
    if (!where && text.trim()) {
      where = (await api.search(text).catch(() => []))[0] ?? null;
      if (!where) return setLost(true);
      setText(where.label);
    }
    if (where?.kind === "spot") {
      onAsk({ ...ask, where }); // so it is still typed in on the way back
      onSpot(where);
    } else onGo({ ...ask, where });
  };

  return (
    <form className="start" onSubmit={(e) => (e.preventDefault(), go())}>
      <h1>Find land that can power an automated factory</h1>
      <p className="lead">
        Robots never clock out, so the factory is only as good as its power. One Midwest grid company expects{" "}
        {facts.wait.study} to study a big new load, then {facts.wait.line} to extend a line to it (
        <a href={facts.wait.url} target="_blank" rel="noreferrer">
          {facts.wait.short}, {facts.wait.as_of}
        </a>
        ). Buy the land first and you find out too late.
      </p>
      <p className="lead">
        Pop Rocks starts with the power. Size your plant and watch which sites on the map can still feed it.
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
        <input
          id={size}
          type="range"
          min={0}
          max={1000}
          value={Math.round(at * 1000)}
          aria-valuetext={`${count(ask.sqft)} square feet`}
          style={{ "--at": `${at * 100}%` } as React.CSSProperties}
          onChange={(e) =>
            onAsk({
              ...ask,
              sqft: Math.min(
                facts.max_sqft,
                Math.max(facts.min_sqft, round(Math.exp(lo + (Number(e.target.value) / 1000) * (hi - lo)))),
              ),
            })
          }
        />
      </div>
      <div className="field">
        {own ? (
          <>
            <label htmlFor={power}>Power it needs, in MW</label>
            <input
              id={power}
              type="number"
              min={0.1}
              max={2000}
              step="any"
              inputMode="decimal"
              autoFocus
              value={ask.mw ?? ""}
              placeholder={planned.toFixed(1)}
              onChange={(e) => onAsk({ ...ask, mw: Number(e.target.value) > 0 ? Number(e.target.value) : null })}
            />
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
              <p>
                {plant.why} A megawatt (MW) is about what 800 homes use
                {plant.id === "cells" ? "." : ". The survey is EIA MECS, 2022."}
              </p>
            </details>
          </>
        )}
        {check && (
          <p className="count" role="status">
            <strong>{count(check.powered)}</strong> of {count(check.checked)} {check.checked === 1 ? "site" : "sites"}{" "}
            {ask.where ? "there " : ""}can likely feed it
          </p>
        )}
      </div>
      <Where
        text={text}
        value={ask.where}
        lost={lost}
        onText={(t) => (setText(t), setLost(false))}
        onPick={(where) => onAsk({ ...ask, where })}
      />
      <div className="go">
        <button className="solid" disabled={!!busy}>
          {busy ? "Checking the grid" : ask.where?.kind === "spot" ? "Check this exact spot" : "Find sites"}
        </button>
        {ask.where?.kind === "spot" && (
          <button type="button" className="text" onClick={() => onGo(ask)}>
            Or find the best sites within 60 miles of it
          </button>
        )}
      </div>
    </form>
  );
}

function Where({
  text,
  value,
  lost,
  onText,
  onPick,
}: {
  text: string;
  value: Place | null;
  lost: boolean;
  onText: (t: string) => void;
  onPick: (p: Place | null) => void;
}) {
  const [hits, setHits] = useState<Place[]>([]);
  const [at, setAt] = useState(0);
  const typing = useRef(false);
  const id = useId(),
    open = hits.length > 0;

  useEffect(() => {
    if (!text.trim() || !typing.current) return;
    let live = true;
    const wait = setTimeout(
      () =>
        api.search(text).then(
          (h) => live && typing.current && (setHits(h), setAt(0)),
          () => {},
        ),
      120,
    );
    return () => {
      live = false;
      clearTimeout(wait);
    };
  }, [text]);

  const pick = (p: Place) => {
    typing.current = false;
    setHits([]);
    onText(p.label);
    onPick(p);
  };
  return (
    <div className="field where">
      <label htmlFor={id}>Where?</label>
      <input
        id={id}
        type="text"
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-activedescendant={open ? `${id}-${at}` : undefined}
        aria-describedby={`${id}-help`}
        aria-invalid={lost}
        autoComplete="off"
        placeholder="Anywhere in the lower 48"
        value={text}
        onChange={(e) => {
          typing.current = true;
          setHits([]); // the old ones belong to what was typed before
          onText(e.target.value);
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
          e.stopPropagation();
        }}
        onBlur={() => ((typing.current = false), setTimeout(() => setHits([]), 150))}
      />
      {open && (
        <ul id={`${id}-list`} role="listbox">
          {hits.map((h, i) => (
            <li
              key={`${h.kind}${h.label}`}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === at}
              onPointerDown={(e) => (e.preventDefault(), pick(h))}
            >
              <span>{h.label}</span>
              <span>{h.sub}</span>
            </li>
          ))}
        </ul>
      )}
      <small id={`${id}-help`} className={lost ? "lost" : ""} role={lost ? "alert" : undefined}>
        {lost
          ? "No place by that name in the lower 48. Try a state, a town, a ZIP code or coordinates."
          : "A state or several, a region, a town, a ZIP code or coordinates"}
      </small>
    </div>
  );
}
