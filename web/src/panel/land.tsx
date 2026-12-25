import { useId, useState } from "react";
import * as api from "../api";
import type { Ask, Check, Place, Start } from "../api";
import { count, mw, planMw } from "../format";
import { Find } from "./find";

type Props = {
  facts: Start;
  ask: Ask;
  check: Check | null;
  busy: string;
  onAsk: (a: Ask) => void;
  onLook: <T>(work: () => Promise<T>, then: (t: T) => void) => void;
  onGo: (a: Ask) => void;
  onSpot: (p: Place) => void;
  onBack: () => void;
};

// For someone without a building yet: size a plant, and see which open land could feed it. The map answers while the
// slider moves.
export function LandPanel({ facts, ask, check, busy, onAsk, onLook, onGo, onSpot, onBack }: Props) {
  const plant = facts.plants.find((p) => p.id === ask.kind)!;
  const planned = planMw(plant, ask.sqft);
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

  const goTo = (where: Place | null) => {
    if (where?.kind !== "spot") return onGo({ ...ask, where });
    onAsk({ ...ask, where }); // so it is still typed in on the way back
    onSpot(where);
  };
  const go = () => {
    if (ask.where || !text.trim()) return goTo(ask.where);
    // Something typed but never picked from the list still counts
    onLook(
      () => api.search(text),
      (hits) => {
        const where = hits.find((p) => p.kind !== "building" && !p.owner);
        if (!where) return setLost(true);
        setText(where.label);
        goTo(where);
      },
    );
  };

  return (
    <form className="start" onSubmit={(e) => (e.preventDefault(), go())}>
      <button type="button" className="text back" onClick={onBack}>
        Start with a building instead
      </button>
      <h1 className="title">Find open land that can power a new plant</h1>
      <p className="lead">
        Size the plant and watch which sites can still feed it. One Midwest grid company expects {facts.wait.study} to
        study a big new load, then {facts.wait.line} to extend a line to it (
        <a href={facts.wait.url} target="_blank" rel="noreferrer">
          {facts.wait.short}, {facts.wait.as_of}
        </a>
        ).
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
              <p>{plant.why} A megawatt (MW) is about what 800 homes use.</p>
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
      <Find
        label="Where?"
        hint="Anywhere in the lower 48"
        help="A state or several, a region, a town, a ZIP code or coordinates"
        text={text}
        lost={lost ? "No place by that name in the lower 48. Try a state, a town, a ZIP code or coordinates." : ""}
        placesOnly
        onText={(t) => {
          setText(t);
          setLost(false);
          if (ask.where) onAsk({ ...ask, where: null });
        }}
        onPick={(where) => (setText(where.label), onAsk({ ...ask, where }))}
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
