import { useEffect, useId, useRef, useState } from "react";
import * as api from "../api";
import type { Fit, Listing, Message, Place, Read, Skyline, Start } from "../api";
import { count, percent, spell, tight } from "../format";
import { Credits } from "./credits";
import { Find } from "./find";
import { Kinds, Waiting, type Heard } from "./parts";

type Told = Pick<Fit, "by" | "wants">;
type Props = {
  facts: Start;
  kind: string;
  sky: Skyline | null;
  busy: string;
  heard: Heard | null;
  onHeard: (h: Heard | null) => void;
  client: Told; // what is left of the last search, for somebody who tries another town
  onForget: () => void;
  onKind: (kind: string) => void;
  onLook: <T>(work: () => Promise<T>, then: (t: T) => void) => void;
  onBuilding: (at: { lon: number; lat: number }, told?: Omit<Fit, "by" | "wants">, read?: Read) => void;
  onPlace: (p: Place) => void;
  onNeed: (said: Message) => void; // what a client wrote they are looking for
  onOwner: (id: number) => void;
  onLand: (said?: Message) => void;
  onList: (text?: string) => void; // a whole list of buildings, or an empty page to put one in
  files: File[]; // the flyer they just opened or dropped on the window
  onTaken: () => void;
  onFiles: (files: File[]) => void; // the ones they picked
};

// A warehouse whose power falls short, for someone who only wants to see what this does
const EXAMPLE = { lon: -117.28062, lat: 33.90403 };
const PLAIN = (kind: string): Omit<Fit, "by" | "wants"> => ({
  kind,
  amps: null,
  volts: null,
  space: null,
  main: null,
  suite: null,
});

// "200k SF near Phoenix, 4,000 amps" says more than a place
const MEASURED =
  /\d\s*k?\s*-?\s*(?:sf|sq\.?\s*f|square f|amps?\b|[mk]w\b|[mk]va\b|acres?\b)|\d\s*k\b|\d00\s?k?a\b(?!\s+(?:[nsew]\b|\w+\s+(?:st|ave|rd|dr|blvd|way|ln|ct|pkwy|hwy)))/i;

// What to ask when a listing could mean more than one building
const WHICH: Record<Exclude<Listing["by"], "list" | "need"> | "street" | "number" | "town", string> = {
  town: "The map has that address in a nearby town. Is it this one?",
  street: "These are on that street. Which one is it?",
  number: "That number isn't on the map, but these are on the same street. Is it one of them?",
  address: "It names several buildings. Which one is it?",
  maybe: "The map has something close to that address, but the town or the size is off. Is it one of them?",
  size: "Its address isn't on the map, but these are about its size and in or near that town. Is it one of them?",
};

// The first screen: the question, a building or a place to look for one, and what you want to run in it. The map answers for the whole country.
export function StartPanel(p: Props) {
  const {
    facts,
    kind,
    sky,
    busy,
    heard,
    onHeard,
    client,
    onForget,
    onKind,
    onLook,
    onBuilding,
    onPlace,
    onNeed,
    onOwner,
    onLand,
    onList,
    files,
    onTaken,
    onFiles,
  } = p;
  const [text, setText] = useState("");
  const [lost, setLost] = useState("");
  const [said, setSaid] = useState("");
  const [could, setCould] = useState<Place[]>([]); // the buildings a listing might mean
  const id = useId(),
    file = useRef<HTMLInputElement>(null);

  const pick = (p: Place) => {
    setText(p.label);
    setLost("");
    if (p.kind === "building") return onBuilding(p);
    if (p.owner) return onOwner(p.owner);
    onPlace(p);
  };
  // A whole listing carries the one number the map can't have: the amps the building really has
  const read = (listing: string) =>
    onLook(
      () => api.read(listing),
      (got) => answer(got, listing, listing),
    );
  useEffect(() => {
    if (!files.length) return;
    onTaken();
    onLook(
      () => api.flyer(files[0]),
      (got) => answer(got, got.lines.join("\n"), got.called),
    );
  }, [files]);
  // `rows` is the same text as a list, and `typed` is what stays in the box to be mended when nothing could be read
  const answer = (got: Listing, rows: string, typed: string) => {
    if (got.by === "list") return onList(rows);
    if (got.by === "need") return got.need!.land ? onLand(got.need!) : onNeed(got.need!);
    const { amps, main, space, suite, loose } = got,
      volts = got.volts === 480 ? null : got.volts,
      told = amps && got.theirs ? { amps, volts, loose } : null;
    setLost("");
    if (got.by === "address" && got.buildings.length === 1)
      return onBuilding(got.buildings[0], { ...PLAIN(kind), amps, volts, main, space, suite, loose }, got);
    onHeard(told);
    setCould(got.buildings);
    setText(told || got.buildings.length ? "" : typed);
    if (got.buildings.length) return setSaid(WHICH[got.by]);
    if (told) return setSaid("That address isn't on the map, so type the town and click the building.");
    setLost("Pop Rocks couldn't read that. Type an address, or a size and a town, like 150,000 sq ft in Reno.");
  };
  const go = () => {
    if (!text.trim()) return setLost("Type an address or a town first.");
    if (MEASURED.test(text)) return read(text);
    onLook(
      () => api.search(text),
      (hits) => {
        if (!hits.length)
          return setLost("Nothing on the map matches that. Try the town and its state, like Ontario, CA.");
        const near = hits.filter((h) => h.maybe);
        if (!near.length) return pick(hits[0]);
        setCould([...near, ...hits.filter((h) => !h.maybe)]);
        const town = near[0].sub.startsWith("In a nearby town");
        setSaid(WHICH[town ? "town" : /^\d/.test(text.trim()) ? "number" : "street"]);
      },
    );
  };

  return (
    <form className="start" onSubmit={(e) => (e.preventDefault(), go())}>
      <h1>How much automation can this building power?</h1>
      <p className="lead">
        Most warehouses were wired for lights and forklifts. Pick one to see how much of its floor could run robots
        instead, and what would power the rest.
      </p>
      {facts.trouble && <p className="problem">{facts.trouble}</p>}
      <Find
        label="Which building?"
        hint="Street address, town, state or owner"
        help={
          said ||
          "No building yet? Type a town to find ones that fit, or a landlord like Prologis to see what they have. You can also paste a listing, or the email where a client says what they need."
        }
        text={text}
        lost={lost}
        onText={(t) => (setText(t), setLost(""), setSaid(""), setCould([]))}
        onPick={pick}
        onPaste={read}
        more={MEASURED}
      />
      <Waiting heard={heard} onHeard={onHeard} />
      {(client.wants || client.by) && (
        <p className="or">
          {client.wants
            ? `Still looking for ${tight(client.wants)}${client.by ? ` by ${spell(client.by)}` : ""}.`
            : `Still looking for one that runs by ${spell(client.by!)}.`}{" "}
          <button type="button" className="link" onClick={onForget}>
            Start fresh
          </button>
        </p>
      )}
      {!could.length && (
        <p className="or">
          Got a flyer?{" "}
          <button type="button" className="link" onClick={() => file.current!.click()}>
            Open its PDF
          </button>{" "}
          or drop it here. Got several?{" "}
          <button type="button" className="link" onClick={() => onList()}>
            Rank a whole list
          </button>
          .
        </p>
      )}
      <input
        ref={file}
        type="file"
        hidden
        multiple
        accept=".pdf"
        onChange={(e) => (onFiles([...e.target.files!]), (e.target.value = ""))}
      />
      {could.length > 0 && (
        <ul className="nearby">
          {could.map((b) => (
            <li key={`${b.lon},${b.lat}`}>
              <button type="button" onClick={() => pick(b)}>
                <span>{b.kind === "building" ? b.label : `Somewhere else in ${b.label}`}</span>
                <span>{b.kind === "building" && b.sub.replace(/^[A-Z].*, (?=[\d,]+ sq ft$)/, "")}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="field">
        <label htmlFor={id}>What should it run?</label>
        <Kinds id={id} facts={facts} kind={kind} onKind={onKind} />
        <small>{facts.plants.find((p) => p.id === kind)?.about}</small>
        {sky && (
          <p className="count" role="status">
            <strong>{percent(sky.share)}</strong> of the floor in {count(facts.buildings)} big US buildings could run it
            on the power they likely have. The map doesn't say what more than half of them are used for.
          </p>
        )}
      </div>
      <div className="go">
        <button className="solid" disabled={!!busy}>
          {busy || "Find it"}
        </button>
        <p>
          <button type="button" className="text" onClick={() => (onHeard(null), onBuilding(EXAMPLE, PLAIN(kind)))}>
            Show me an example
          </button>
          <button type="button" className="text" onClick={() => onLand()}>
            Search open land
          </button>
        </p>
      </div>
      <Credits />
    </form>
  );
}
