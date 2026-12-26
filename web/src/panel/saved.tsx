import { useEffect, useId, useRef, useState } from "react";
import * as api from "../api";
import type { Client, Compared, Fit, Gone, Plated, Saved, Start } from "../api";
import {
  askedOf,
  count,
  isAll,
  leastAmps,
  miles,
  MOST_AMPS,
  mw,
  percent,
  plated,
  spell,
  tight,
  VOLTS,
} from "../format";
import { BookMaker, type OnBook } from "./book";
import { TourMaker, type OnTour } from "./tour";
import { By, Copy, EARTH, holds, IT, Kinds, landlord, Letters, Note, part, Reach, Wants } from "./parts";

const SAYS = { yes: "Likely yes", maybe: "Possibly", no: "Unlikely" };

type Props = {
  facts: Start;
  rows: Saved[];
  client: Client;
  onClient: (change: Partial<Client>) => void;
  onOpen: (s: Saved) => void;
  onBuilding: (at: { lon: number; lat: number }, fit: Fit) => void;
  news: number; // goes up when somebody notes a building's amps
  onForget: (ids: number[]) => void;
  dropped: Saved[]; // the ones they just removed
  onPutBack: () => void;
  onNote: (ids: number[], words: string) => Promise<boolean>;
  onPower: (ids: number[], said: Plated) => Promise<boolean>;
  onLight: (id: number | null) => void;
  found: (Compared | Gone)[]; // the last answer about them, so coming back finds the page the way it was
  onFound: (found: (Compared | Gone)[]) => void;
  onBook: OnBook;
  onTour: OnTour;
};

export function SavedSites(props: Props) {
  const {
    facts,
    rows,
    client,
    onClient,
    onOpen,
    onBuilding,
    news,
    onForget,
    onNote,
    onPower,
    onLight,
    onFound,
    onBook,
    onTour,
  } = props;
  const { dropped, onPutBack } = props;
  const { kind, by, wants } = client;
  const land = rows.filter((s) => !s.building);
  const all = props.found.filter((b) => rows.some((s) => b.ids.includes(s.id)));
  const found = all.filter((b): b is Compared => !("gone" in b)),
    gone = all.filter((b) => "gone" in b);
  const [noted, setNoted] = useState(0); // how many buildings they know the amps of
  const [problem, setProblem] = useState("");
  const [answered, setAnswered] = useState(""); // what the comparison on the screen goes by
  const buildings = rows.length - land.length;
  const said = `${news} ${rows.map((s) => [s.id, s.amps, s.volts, s.main].join(" "))}`;
  const now = `${kind} ${by} ${wants} ${said}`;
  useEffect(() => {
    let live = true;
    if (buildings)
      api.compare(client).then(
        (f) => live && (setProblem(""), setAnswered(now), onFound(f)),
        (e) => live && (setProblem(e.message), onFound([])),
      );
    return () => void (live = false);
  }, [now, buildings]);

  useEffect(
    () =>
      void api.noted().then(
        (n) => setNoted(n.length),
        () => {},
      ),
    [said],
  );

  const top = useRef<HTMLHeadingElement>(null); // the button goes away with its row, so the focus moves up here
  const point = (id: number) => ({
    onPointerEnter: () => onLight(id),
    onPointerLeave: () => onLight(null),
    onFocus: () => onLight(id),
    onBlur: () => onLight(null),
  });
  // What they wrote down about it, and the way out of the list
  const under = (ids: number[], name: string, b?: Compared) => (
    <div className="under">
      <Note
        words={rows.find((s) => s.note && ids.includes(s.id))?.note ?? ""}
        about={name}
        onKeep={(words) => onNote(ids, words)}
      />
      {b && <Plate b={b} about={name} onKeep={(said) => onPower(ids, said)} />}
      <button className="text" onClick={() => (top.current?.focus(), onForget(ids))} aria-label={`Remove ${name}`}>
        Remove
      </button>
    </div>
  );
  return (
    <section className="results saved">
      <h1 className="title" ref={top} tabIndex={-1}>
        {buildings > 1 ? "Saved, side by side" : "Saved"}
      </h1>
      {facts.trouble && <p className="problem">{facts.trouble}</p>}
      {dropped.length > 0 && (
        <p role="status">
          Removed {dropped[0].name}.{" "}
          <button className="link" onClick={() => (top.current?.focus(), onPutBack())}>
            Put it back
          </button>
        </p>
      )}
      {rows.length === 0 && <p className="lead">Nothing saved yet. Open a building and press Save.</p>}
      {buildings > 0 && (
        <Versus facts={facts} client={client} onClient={onClient}>
          {problem && <p className="problem">{problem}</p>}
          {!all.length && !problem && (
            <p className="lead" role="status">
              Reading your buildings
            </p>
          )}
          <ol>
            {found.map((b) => (
              <li key={b.ids[0]}>
                <button
                  className="pick"
                  onClick={() => {
                    const { amps, volts, space, main, suite, whose } = b;
                    onBuilding(b, { ...client, amps, volts, space, main, suite, whose });
                  }}
                  {...point(b.ids[0])}
                >
                  <span className="name">{called(b)}</span>
                  <span className="score">{b.service.says}</span>
                  <span className="more">
                    {size(b)} in {b.place}
                    <Reach service={b.service} />
                    <span className="pairs">
                      {pairs(b).map(([what, value]) => (
                        <span key={what}>
                          <span>{what}</span> <span>{value}</span>
                        </span>
                      ))}
                    </span>
                  </span>
                </button>
                {under(b.ids, called(b), b)}
              </li>
            ))}
            {gone.map((b) => (
              <li key={b.ids[0]}>
                <div className="pick still">
                  <span className="name">{b.name}</span>
                  <span className="more">
                    Pop Rocks has no answer for this one any more. The newest map may have lost it.
                  </span>
                </div>
                {under(b.ids, b.name)}
              </li>
            ))}
          </ol>
          {found.length > 0 && (
            <>
              <a className="text" href={api.savedFile("compare.csv", client)} download>
                Download as a spreadsheet
              </a>
              <a className="text" href={api.savedFile("compare.kml", client)} download>
                {EARTH}
              </a>
              <Letters owners={found.map((b) => b.owner)} href={api.savedFile("compare/letters.docx", client)} />
              <p className="fine">Your notes go in the spreadsheet and the tour sheet, and nowhere else.</p>
              <Copy text={() => sheet(facts, kind, found)} />
              <BookMaker
                count={found.length}
                paged={found.length}
                busy={answered !== now}
                onMake={(line, onPage) =>
                  onBook(
                    found.map((b) => {
                      const { lon, lat, amps, volts, space, main, suite } = b;
                      return {
                        name: b.shown,
                        at: { lon, lat },
                        fit: { ...client, amps, volts, space, main, suite },
                        row: b,
                      };
                    }),
                    { ...client, need: null },
                    line,
                    onPage,
                  )
                }
              />
              <TourMaker count={found.length} busy={answered !== now} onMake={(onPage) => onTour(client, onPage)} />
            </>
          )}
        </Versus>
      )}
      {land.length > 0 && (
        <>
          {buildings > 0 && <h2>Open land</h2>}
          <ol>
            {land.map((s) => (
              <li key={s.id}>
                <button className="pick" onClick={() => onOpen(s)} {...point(s.id)}>
                  <span className="name">{s.name}</span>
                  <span className="score">{s.score}</span>
                  <span className="more">
                    <span className={`level ${s.level}`}>{SAYS[s.level]}</span>,{" "}
                    {facts.plants.find((p) => p.id === s.kind)?.name ?? s.kind}, {count(s.sqft)} sq ft, {mw(s.mw)}
                  </span>
                </button>
                {under([s.id], s.name)}
              </li>
            ))}
          </ol>
        </>
      )}
      {noted > 0 && (
        <p className="fine">
          Pop Rocks remembers the amps you noted for {noted === 1 ? "one building" : `${count(noted)} buildings`}, and
          every search starts from them. <a href="api/noted.csv">Download them as a list</a>, which a colleague can open
          here too.
        </p>
      )}
    </section>
  );
}

// Every saved building gets the same job, so the bars can be read against each other
type VersusProps = Pick<Props, "facts" | "client" | "onClient"> & {
  children: React.ReactNode;
};
function Versus({ facts, client: { kind, by, wants }, onClient, children }: VersusProps) {
  const id = useId();
  return (
    <>
      <p className="lead">How much of each floor its power could run, the easiest first.</p>
      <div className="ask">
        <label htmlFor={id}>Automation to run</label>
        <Kinds id={id} facts={facts} kind={kind} onKind={(kind) => onClient({ kind })} />
      </div>
      <Wants wants={wants} onWants={(wants) => onClient({ wants })} />
      <By by={by} onBy={(by) => onClient({ by })} />
      {children}
    </>
  );
}

// Somebody back from a tour types what the plate said right here, and the list goes by it. A tenant's plate is about the
// whole building
type PlateProps = { b: Compared; about: string; onKeep: (said: Plated) => Promise<boolean> };
function Plate({ b: { service, amps, main, space, whose }, about, onKeep }: PlateProps) {
  const own = space ? main : amps,
    has = service.by === "noted" ? (service.main ?? service).amps : own;
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [volts, setVolts] = useState(service.volts);
  const [wrong, setWrong] = useState(false);
  const id = useId();
  if (!open)
    return (
      <button
        className="text"
        onClick={() => (setText(has ? count(has) : ""), setVolts(service.volts), setWrong(false), setOpen(true))}
        aria-label={`${has ? "Change the" : "Type the"} amps of ${about}`}
      >
        {has ? "Change its amps" : "Type its amps"}
      </button>
    );
  const keep = async (said: Plated) => void ((await onKeep(said)) && setOpen(false));
  const set = () => {
    const n = plated(text, volts);
    if (!(n >= leastAmps(volts) && n <= MOST_AMPS)) return setWrong(true);
    keep({ volts: volts === 480 ? null : volts, ...(space ? { amps: null, main: n } : { amps: n, main: null }) });
  };
  return (
    <form
      className="amps plate"
      onSubmit={(e) => (e.preventDefault(), set())}
      onKeyDown={(e) => e.key === "Escape" && (e.stopPropagation(), setOpen(false))}
    >
      <label htmlFor={id}>{space ? "The whole building's main breaker" : "Its main breaker"}</label>
      <span>
        <input id={id} type="text" value={text} autoFocus onChange={(e) => setText(e.target.value)} />
        amps at
        <select aria-label="Volts" value={volts} onChange={(e) => setVolts(Number(e.target.value))}>
          {[...new Set([...VOLTS, volts])].map((v) => (
            <option key={v} value={v}>
              {count(v)}
            </option>
          ))}
        </select>
        volts
      </span>
      <small className={wrong ? "lost" : ""} role={wrong ? "alert" : undefined}>
        {wrong
          ? `Type a number of amps from ${leastAmps(volts)} to ${count(MOST_AMPS)}, or a transformer's kVA.`
          : "If you only saw the transformer, type its kVA, like 1,000 kVA."}
      </small>
      <div className="under">
        <button className="text">Keep it</button>
        {(own || (has && (space || whose !== "suite"))) && (
          <button type="button" className="text" onClick={() => keep({ amps: null, volts: null, main: null })}>
            Go back to {own && service.noted ? "the amps you noted" : "our number"}
          </button>
        )}
        <button type="button" className="text" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
    </form>
  );
}

const called = (b: Compared) => [b.name, b.suite].filter(Boolean).join(", ");
const size = ({ building: b }: Compared) =>
  b.space ? `${count(b.space)} of ${count(b.sqft)} sq ft` : `${count(b.sqft)} sq ft`;

// The same few facts for every building in the same order, so an eye can run down them
const pairs = ({ service: s, building: b, outside, supply, owner, day, wants }: Compared) =>
  [
    day &&
      !isAll(day.own) && [
        `By ${spell(day.by)}`,
        `${percent(day.share)}${day.maybe > day.share + 0.005 ? `, or ${percent(day.maybe).toLowerCase()} at best` : ""}`,
      ],
    s.paper && !s.known && !s.main
      ? ["Electrical service", holds(s, wants)]
      : [s.main && !s.known ? IT.share : IT[s.by], `${count(s.amps)} amps at ${count(s.volts)} volts`],
    wants
      ? ["They ask for", askedOf(wants, s.need_amps, s.volts)]
      : [b.space ? "That space takes" : "The whole floor takes", `${count(s.need_amps)} amps`],
    s.ifs[0] && !isAll(s.ifs[0].share) && ["With half the amps", `${percent(s.ifs[0].share)} of the floor`],
    s.short_amps > 0 && ["More from the grid", outside.label],
    s.short_amps > 0 && ["Which usually takes", outside.wait],
    ["Under the roof", b.height ? `${Math.round(b.height * 3.281)} feet` : "Not mapped"],
    b.use && ["Marked on the map as", b.use],
    ["Owner", owner ? landlord(owner) : "No company on file"],
    supply && ["Substation", `${miles(supply.mi)} ${supply.way}`],
  ].filter(Boolean) as [string, string][];

const has = ({ service: s, wants }: Compared) =>
  tight(`${s.by === "size" && s.plant ? "Built as a factory. " : ""}${holds(s, wants)}`);

// How much of its amps the whole floor would take, which is what tells two buildings that both run it apart
const rest = ({ service: s, outside, mw: need, wants }: Compared) => {
  if (s.short_amps > 0)
    return tight(
      `${wants ? `They ask for ${wants}, so` : "For the whole floor,"} ask the utility for ${mw(need)}. Can the grid outside bring it? ${outside.label}. ${outside.why} It usually takes ${outside.wait}.`,
    );
  const half = s.ifs[0] && !isAll(s.ifs[0].share) ? ` With half as many it would run ${percent(s.ifs[0].share)}.` : "";
  const asked = wants && askedOf(wants, s.need_amps, s.volts);
  return tight(
    `${asked ? `They ask for ${asked}` : `The whole floor takes about ${count(s.need_amps)} of them`}.${half}`,
  );
};

// Many have no name on the map: "The substation is 1.3 miles southwest, 138 kV."
const substation = ({ text, mi, way }: NonNullable<Compared["supply"]>) => {
  const nameless = /^(?:Unnamed substation|Where mapped lines end), /;
  const far = `${miles(mi)} ${way}`;
  return `The substation is ${nameless.test(text) ? `${far}, ${text.replace(nameless, "")}` : `${text}, ${far}`}.`;
};

// What the building is, and what stands outside it
const stands = ({ building: b, supply, utility, owner }: Compared) =>
  tight(
    [
      `${b.height ? `${Math.round(b.height * 3.281)} feet to the roof` : "Roof height not mapped"}${b.use && `, marked ${b.use.toLowerCase()}`}.`,
      supply && substation(supply),
      utility && `The utility is likely ${utility}.`,
      owner && `The owner is ${[landlord(owner), owner.mail].filter(Boolean).join(", ")}.`,
    ]
      .filter(Boolean)
      .join(" "),
  );

// The comparison as plain text, ready to paste into an email
function sheet(facts: Start, kind: string, found: Compared[]) {
  const name = facts.plants.find((p) => p.id === kind)!.name.toLowerCase();
  return [
    `${found.length === 1 ? "One building" : `${found.length} buildings`}, checked for ${name}`,
    ...found.flatMap((b, i) => [
      "",
      `${i + 1}. ${called(b)}, ${b.place}`,
      size(b).replaceAll("sq ft", "square feet"),
      `Its power can run: ${b.service.says} of the floor`.replace("All of", "all of").replace("None of", "none of") +
        (b.service.helped > b.service.share + 0.005
          ? `, or ${part(b.service.helped)} with roof solar and a battery`
          : ""),
      `${has(b)}. ${rest(b)}${b.day ? ` ${b.day.says} ${b.day.ask}`.trimEnd() : ""}`,
      stands(b),
      `https://www.google.com/maps/@${b.lat},${b.lon},900m/data=!3m1!1e3`,
    ]),
    "",
    found.some((b) => b.service.by === "size")
      ? "Where it says likely, the amps are a guess from the building's size. Ask the landlord for the number on the main switchgear."
      : "",
    "Made with Pop Rocks from public building and grid data. Estimates, not an engineer's load study.",
  ]
    .filter((line, i, all) => line || all[i - 1])
    .join("\n")
    .replaceAll("\u00a0", " ");
}
