import { useId, useState } from "react";
import * as api from "../api";
import type { Fit, Place, Skyline, Start } from "../api";
import { count, percent } from "../format";
import { Find } from "./find";

type Props = {
  facts: Start;
  fit: Fit;
  sky: Skyline | null;
  busy: string;
  onFit: (f: Fit) => void;
  onBuilding: (at: { lon: number; lat: number }) => void;
  onPlace: (p: Place) => void;
  onLand: () => void;
};

// An ordinary warehouse to look at first, for someone who only wants to see what this does
const EXAMPLE = { lon: -117.61808, lat: 33.88447 };

// The first screen: the question, a building, and what you want to run in it. The map answers for the whole country.
export function StartPanel({ facts, fit, sky, busy, onFit, onBuilding, onPlace, onLand }: Props) {
  const [text, setText] = useState("");
  const [lost, setLost] = useState("");
  const [there, setThere] = useState("");
  const kind = useId();

  const pick = (p: Place) => {
    setText(p.label);
    setLost("");
    if (p.kind === "building") return onBuilding(p);
    setThere(p.label);
    onPlace(p);
  };
  const go = async () => {
    if (!text.trim()) return setLost("Type an address or a town first.");
    const hit = (await api.search(text).catch(() => []))[0];
    if (hit) pick(hit);
    else
      setLost(
        "No building of 50,000 square feet or more is mapped at that address. Type the town, then click the building.",
      );
  };

  return (
    <form className="start" onSubmit={(e) => (e.preventDefault(), go())}>
      <h1>How much automation can this building power?</h1>
      <p className="lead">
        Most warehouses were wired for lights and forklifts, and robots need far more. Pick a building to see how much
        of its floor could run, and what would power the rest.
      </p>
      <Find
        label="Which building?"
        hint="Street address or town"
        help={there ? `Here is ${there}. Click a building on the map.` : "Or click your way down to it on the map"}
        text={text}
        lost={lost}
        onText={(t) => (setText(t), setLost(""), setThere(""))}
        onPick={pick}
      />
      <div className="field">
        <label htmlFor={kind}>What should it run?</label>
        <select id={kind} value={fit.kind} onChange={(e) => onFit({ ...fit, kind: e.target.value })}>
          {facts.plants.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        {sky && (
          <p className="count" role="status">
            <strong>{percent(sky.share)}</strong> of the floor in {count(facts.buildings)} big US buildings could run it
            on the power they likely have
          </p>
        )}
      </div>
      <div className="go">
        <button className="solid" disabled={!!busy}>
          {busy ? "Reading the building" : "Open the building"}
        </button>
        <p>
          <button type="button" className="text" onClick={() => onBuilding(EXAMPLE)}>
            Show me an example
          </button>
          <button type="button" className="text" onClick={onLand}>
            No building yet? Search open land
          </button>
        </p>
      </div>
    </form>
  );
}
