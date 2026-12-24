import { useId, useRef, useState } from "react";
import * as api from "../api";
import type { Fit, Ranked, Roster, Start } from "../api";
import { count, percent, tight } from "../format";
import { Reach, ROBOTS } from "./parts";

// The last list stays on this computer, so a reload or tomorrow morning finds it again
const KEEP = "pop-rocks-list";
export const kept = () => localStorage.getItem(KEEP) ?? "";
export const keep = (text: string) => {
  try {
    localStorage.setItem(KEEP, text);
  } catch {
    // Too big to remember. It still works until the app closes
  }
};

type Props = {
  facts: Start;
  text: string;
  kind: string;
  found: Roster | null; // nothing until there is a list to rank
  busy: boolean;
  onRank: (text: string, kind: string) => void;
  onOpen: (at: { lon: number; lat: number }, fit: Fit) => void;
  onLight: (id: number | null) => void;
  onBack: () => void;
};

// A broker's own list of buildings, pasted in and ranked by how much automation each one could power
export function RankedList(p: Props) {
  const [editing, setEditing] = useState(false);
  return (
    <section className="results saved">
      <button className="text back" onClick={() => (editing && p.found ? setEditing(false) : p.onBack())}>
        {editing && p.found ? "Back to the ranking" : "Start over"}
      </button>
      {p.found && !editing ? (
        <Ranking {...p} found={p.found} onChange={() => setEditing(true)} />
      ) : (
        <Paste {...p} onRank={(text, kind) => (setEditing(false), p.onRank(text, kind))} />
      )}
    </section>
  );
}

function Paste({ facts, text: was, kind, busy, onRank }: Props) {
  const [text, setText] = useState(was);
  const [want, setWant] = useState(kind);
  const [problem, setProblem] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const box = useId(),
    pick = useId();
  const open = (f?: File) => {
    if (f)
      api.rowsOf(f).then(
        (t) => (setText(t), setProblem("")),
        (e) => setProblem(e.message),
      );
  };
  const example = () =>
    api.exampleList().then(
      (e) => (setText(e.text), setProblem("")),
      (e) => setProblem(e.message),
    );
  const go = () => (text.trim() ? onRank(text, want) : setProblem("Paste some addresses first."));
  return (
    <form
      className="start"
      onSubmit={(e) => (e.preventDefault(), go())}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        if (!e.dataTransfer.files.length) return;
        e.preventDefault();
        open(e.dataTransfer.files[0]);
      }}
    >
      <h1 className="title">Rank a list of buildings</h1>
      <p className="lead">
        Paste the ones that are available, straight out of a spreadsheet or an email. Pop Rocks finds each one on the
        map and puts the easiest to automate first.
      </p>
      <div className="field">
        <label htmlFor={box}>Your list</label>
        <textarea
          id={box}
          rows={9}
          spellCheck={false}
          wrap="off"
          value={text}
          placeholder={
            "3800 E Philadelphia St, Ontario, CA, 248,738 SF, 2,000 amps\n2500 N Plaza Drive, Visalia, CA, 632,234 SF"
          }
          onChange={(e) => (setText(e.target.value), setProblem(""))}
        />
        {problem ? (
          <small className="lost" role="alert">
            {problem}
          </small>
        ) : (
          <small>
            One building a line, with its town. Square feet help find it, and amps make the answer certain. The list
            stays on this computer.
          </small>
        )}
        <p className="under">
          <button type="button" className="text" onClick={() => file.current!.click()}>
            Open a spreadsheet file
          </button>
          <button type="button" className="text" onClick={example}>
            Try nine real listings
          </button>
        </p>
        <input
          ref={file}
          type="file"
          hidden
          accept=".xlsx,.xlsm,.csv,.tsv,.txt"
          onChange={(e) => (open(e.target.files?.[0]), (e.target.value = ""))}
        />
      </div>
      <div className="field">
        <label htmlFor={pick}>What should they run?</label>
        <Kinds id={pick} facts={facts} kind={want} onKind={setWant} />
      </div>
      <div className="go">
        <button className="solid" disabled={busy}>
          {busy ? "Finding the buildings" : "Rank them"}
        </button>
      </div>
    </form>
  );
}

function Ranking({
  facts,
  text,
  kind,
  found,
  onRank,
  onOpen,
  onLight,
  onChange,
}: Props & { found: Roster; onChange: () => void }) {
  const id = useId();
  const answered = found.rows.filter((r) => r.how !== "lost"),
    lost = found.rows.filter((r) => r.how === "lost");
  const save = async () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await api.rankCsv(text, kind));
    link.download = `pop-rocks-ranked-${kind}.csv`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
  };
  const point = (r: Ranked) => ({
    onPointerEnter: () => onLight(r.at),
    onPointerLeave: () => onLight(null),
    onFocus: () => onLight(r.at),
    onBlur: () => onLight(null),
  });
  return (
    <>
      <h1 className="title">Your list, the easiest to power first</h1>
      <p className="lead" role="status">
        {told(found)}
      </p>
      <div className="ask">
        <label htmlFor={id}>Automation to run</label>
        <Kinds id={id} facts={facts} kind={kind} onKind={(k) => onRank(text, k)} />
      </div>
      <ol>
        {answered.map((r) => (
          <li key={r.at}>
            {r.how === "town" ? (
              <div className="pick still">
                <Row row={r} />
              </div>
            ) : (
              <button
                className="pick"
                onClick={() => onOpen(r, { kind, amps: r.amps, volts: r.volts, space: r.space, main: r.main })}
                {...point(r)}
              >
                <Row row={r} />
              </button>
            )}
          </li>
        ))}
      </ol>
      {lost.length > 0 && (
        <>
          <h2>No answer for {lost.length === 1 ? "this one" : `these ${lost.length}`}</h2>
          <ol>
            {lost.map((r) => (
              <li key={r.at}>
                <div className="pick still">
                  <span className="name">{r.line}</span>
                  <span className="more">{r.notes[0]}</span>
                </div>
              </li>
            ))}
          </ol>
        </>
      )}
      <p className="fine">
        The spreadsheet keeps your rows and columns the way they came and adds the answers on the right.
        {kind === "warehouse" && ` ${ROBOTS}`}
      </p>
      <div className="acts">
        <button className="solid" onClick={save} disabled={!answered.length}>
          Download spreadsheet
        </button>
        <button className="line" onClick={onChange}>
          Change the list
        </button>
      </div>
    </>
  );
}

type Answered = Exclude<Ranked, { how: "lost" }>;

function Row({ row: r }: { row: Answered }) {
  const { service: s, building: b } = r;
  return (
    <>
      <span className="name">{r.name}</span>
      <span className="score">{s.says}</span>
      <span className="more">
        {b.space ? `${count(b.space)} of ${count(b.sqft)}` : count(b.sqft)} sq ft in {r.place}
        <Reach service={s} />
        {tight(power(r))}
        {s.short_amps > 0 && r.outside && ` ${BRINGS[r.outside.level]}`}
        {r.notes.map((n) => (
          <span className={r.how === "address" ? "note" : "note check"} key={n}>
            {n}
          </span>
        ))}
      </span>
    </>
  );
}

// What it has next to what the floor takes, and whether the number came from the list
function power({ service: s }: Answered) {
  const takes = `the ${amps(s.need_amps)} the whole floor takes`,
    fits = s.short_amps > 0 ? "fall short of" : "cover";
  if (s.known) return `Its ${count(s.amps)} amps ${fits} ${takes}.`;
  if (s.main?.known)
    return `An even share of the building's ${count(s.main.amps)} amps is ${amps(s.amps)}, and this floor takes ${amps(s.need_amps)}.`;
  return `Your list doesn't give its amps. Buildings this size usually have ${count(s.amps)}, which would ${fits} ${takes}.`;
}

const amps = (n: number) => count(Math.round(n / 10) * 10);
const BRINGS = {
  yes: "The grid outside can likely bring the rest.",
  maybe: "The grid outside might bring the rest.",
  no: "The grid outside is unlikely to bring the rest.",
};

// The whole list in a few sentences: how many do it, how sure that is, and what is missing
function told({ rows, left }: Roster) {
  const answered = rows.filter((r): r is Answered => r.how !== "lost"),
    all = answered.filter((r) => r.service.share > 0.994),
    helped = answered.filter((r) => r.service.share <= 0.994 && r.service.helped > 0.994),
    guessed = answered.filter((r) => !r.service.known && !r.service.main?.known);
  if (!answered.length)
    return "None of these could be found. Give each line a street address, its town and state, and its square feet.";
  const n = answered.length;
  const out = [
    n === 1
      ? `Its own power runs ${percent(answered[0].service.share).toLowerCase()} of the floor.`
      : `${all.length === n ? `All ${n}` : all.length ? `${said(all.length)} of the ${said(n).toLowerCase()}` : "None of them"} can run the whole floor on ${all.length === 1 ? "its" : "their"} own power.`,
  ];
  if (n > 1 && helped.length) out.push(`${said(helped.length)} more could with roof solar and a battery.`);
  if (guessed.length)
    out.push(
      `${guessed.length === n ? (n === 1 ? "The amps are" : "All the amps are") : `${said(guessed.length)} ${guessed.length === 1 ? "has" : "have"} no amps in your list, so ${guessed.length === 1 ? "that one is" : "those are"}`} a guess from size.`,
    );
  if (left) out.push(`Pop Rocks reads 200 lines at a time, so the last ${count(left)} were left out.`);
  return tight(out.join(" "));
}

const SMALL = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"];
const said = (n: number) => SMALL[n] ?? count(n);

function Kinds({ id, facts, kind, onKind }: { id: string; facts: Start; kind: string; onKind: (k: string) => void }) {
  return (
    <select id={id} value={kind} onChange={(e) => onKind(e.target.value)}>
      {facts.plants.map((p) => (
        <option key={p.id} value={p.id}>
          {p.name}
        </option>
      ))}
    </select>
  );
}
