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
  onBuilding: (at: { lon: number; lat: number }, fit?: Fit) => void;
  onPlace: (p: Place) => void;
  onLand: () => void;
  onList: (text?: string) => void; // a whole list of buildings, or an empty page to put one in
};

// A warehouse whose power falls short, for someone who only wants to see what this does
const EXAMPLE = { lon: -117.28062, lat: 33.90403 };

// The first screen: the question, a building or a place to look for one, and what you want to run in it. The map answers for the whole country.
export function StartPanel({ facts, fit, sky, busy, onFit, onBuilding, onPlace, onLand, onList }: Props) {
  const [text, setText] = useState("");
  const [lost, setLost] = useState("");
  const [said, setSaid] = useState("");
  const [could, setCould] = useState<Place[]>([]); // the buildings a listing might mean
  const kind = useId();

  const pick = (p: Place) => {
    setText(p.label);
    setLost("");
    if (p.kind === "building") return onBuilding(p);
    onPlace(p);
  };
  // A whole listing carries the one number the map can't have: the amps the building really has
  const read = async (listing: string) => {
    const got = await api.read(listing).catch(() => null);
    if (!got) return setLost("That listing couldn't be read. Type the address instead.");
    if (got.by === "list") return onList(listing);
    const with_ = { ...fit, amps: got.amps, volts: got.volts === 480 ? null : got.volts };
    const says = got.amps ? `The listing says ${count(got.amps)} amps at ${count(got.volts!)} volts` : "";
    onFit(with_);
    setText("");
    setLost("");
    if (got.by === "address" && got.buildings.length === 1) return onBuilding(got.buildings[0], with_);
    setCould(got.buildings);
    if (got.buildings.length)
      return setSaid(
        (says && `${says}. `) +
          (got.by === "address"
            ? "It names several buildings. Which one is it?"
            : "Its address isn't on the map, but these are about its size and in or near that town. Is it one of them?"),
      );
    if (says) return setSaid(`${says}. Its address isn't on the map, so type the town and click the building.`);
    setLost("No address or amps found in that. Paste the part with the address, or type it.");
  };
  const go = async () => {
    if (!text.trim()) return setLost("Type an address or a town first.");
    const hit = (await api.search(text).catch(() => []))[0];
    if (hit) pick(hit);
    else setLost("Nothing on the map matches that. Try the town and its state, like Ontario, CA.");
  };

  return (
    <form className="start" onSubmit={(e) => (e.preventDefault(), go())}>
      <h1>How much automation can this building power?</h1>
      <p className="lead">
        Most warehouses were wired for lights and forklifts. Pick one to see how much of its floor could run robots
        instead, and what would power the rest.
      </p>
      <Find
        label="Which building?"
        hint="Street address, town or state"
        help={
          said ||
          "No building yet? Type a town or a state to find ones that fit. You can also paste a listing, or click the map"
        }
        text={text}
        lost={lost}
        onText={(t) => (setText(t), setLost(""), setSaid(""), setCould([]))}
        onPick={pick}
        onPaste={read}
      />
      {!could.length && (
        <p className="or">
          Got several?{" "}
          <button type="button" className="link" onClick={() => onList()}>
            Rank a whole list of buildings
          </button>
        </p>
      )}
      {could.length > 0 && (
        <ul className="nearby">
          {could.map((b) => (
            <li key={`${b.lon},${b.lat}`}>
              <button type="button" onClick={() => onBuilding(b, fit)}>
                <span>{b.label}</span>
                <span>{b.sub}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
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
            on the power they likely have. The map doesn't say what more than half of them are used for.
          </p>
        )}
      </div>
      <div className="go">
        <button className="solid" disabled={!!busy}>
          {busy ? "Reading the building" : "Find it"}
        </button>
        <p>
          <button type="button" className="text" onClick={() => onBuilding(EXAMPLE)}>
            Show me an example
          </button>
          <button type="button" className="text" onClick={onLand}>
            Search open land
          </button>
        </p>
      </div>
    </form>
  );
}
