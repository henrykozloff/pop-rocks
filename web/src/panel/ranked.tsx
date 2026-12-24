import { useEffect, useId, useRef, useState } from "react";
import * as api from "../api";
import type { Ranked, Roster, Start } from "../api";
import { count, isAll, percent, spell, tight } from "../format";
import { By, holds, Reach, robots } from "./parts";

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
  by: string | null;
  found: Roster | null; // nothing until there is a list to rank
  busy: boolean;
  problem: string;
  onRank: (text: string, kind: string, by: string | null) => void;
  onOpen: (r: Answered) => void;
  onLight: (id: number | null) => void;
  onBack: () => void;
};
type Answered = Exclude<Ranked, { how: "lost" }>;
const isAnswered = (r: Ranked): r is Answered => r.how !== "lost";
const runsAll = (r: Answered) => isAll(r.service.share);

// A broker's own list of buildings, pasted in and ranked by how much automation each one could power
export function RankedList(p: Props) {
  const [editing, setEditing] = useState(false);
  const top = useRef<HTMLElement>(null),
    moved = useRef(false);
  const ready = !!p.found?.rows.some(isAnswered);
  const typing = editing || !ready;
  useEffect(() => setEditing(false), [p.found]); // the form stays until the new ranking is here
  useEffect(() => {
    if (moved.current) top.current?.querySelector<HTMLElement>(typing ? "textarea" : "h1")?.focus();
    moved.current = false;
  }, [typing]);
  const turn = (to: boolean) => ((moved.current = true), setEditing(to));
  // Escape closes the form first, before the app takes it as a step back
  useEffect(() => {
    if (!editing || !ready) return;
    const key = (e: KeyboardEvent) => e.key === "Escape" && (e.preventDefault(), turn(false));
    window.addEventListener("keydown", key, true);
    return () => window.removeEventListener("keydown", key, true);
  }, [editing, ready]);
  return (
    <section ref={top} className="results saved">
      <button className="text back" onClick={() => (editing && ready ? turn(false) : p.onBack())}>
        {editing && ready ? "Back to the ranking" : "Start over"}
      </button>
      {typing ? <Paste {...p} /> : <Ranking {...p} found={p.found!} onChange={() => turn(true)} />}
    </section>
  );
}

function Paste({ facts, text: was, kind, by, found, busy, problem: failed, onRank }: Props) {
  const [text, setText] = useState(() => kept() || was);
  const [want, setWant] = useState(kind);
  const [said, setSaid] = useState(""); // which sheet of a workbook this came from
  const [wrong, setWrong] = useState("");
  const [fresh, setFresh] = useState(false); // typed since the last answer
  const file = useRef<HTMLInputElement>(null);
  const box = useId(),
    pick = useId();
  const put = (t: string, from = "") => (keep(t), setText(t), setSaid(from), setWrong(""), setFresh(true));
  const open = (f?: File) => {
    if (f)
      api.rowsOf(f).then(
        (got) => put(got.text, got.sheet && `This is the sheet called ${got.sheet}.`),
        (e) => setWrong(e.message),
      );
  };
  const example = () =>
    api.exampleList().then(
      (e) => put(e.text),
      (e) => setWrong(e.message),
    );
  const go = () => (text.trim() ? (setFresh(false), onRank(text, want, by)) : setWrong("Paste some addresses first."));
  const problem = wrong || failed || (found && !busy && !fresh && !found.rows.some(isAnswered) && none(found));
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
          placeholder={"3800 E Philadelphia St, Ontario, CA, 2,000 amps\n2500 N Plaza Dr, Visalia, CA, 632,234 SF"}
          onChange={(e) => put(e.target.value)}
        />
        {problem ? (
          <small className="lost" role="alert">
            {problem}
          </small>
        ) : (
          <small>
            {said} One building a line, with its town. Square feet help find it, and amps make the answer certain. The
            list stays on this computer.
          </small>
        )}
        <p className="under">
          <button type="button" className="text" onClick={() => file.current!.click()}>
            Open a spreadsheet file
          </button>
          {!text.trim() && (
            <button type="button" className="text" onClick={example}>
              Try nine real listings
            </button>
          )}
        </p>
        <input
          ref={file}
          type="file"
          hidden
          accept=".xlsx,.xlsm,.csv,.tsv,.txt"
          onChange={(e) => (open(e.target.files?.[0]), (e.target.value = ""))}
        />
      </div>
      <div className="field stack">
        <label htmlFor={pick}>Automation to run</label>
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
  by,
  found,
  problem,
  onRank,
  onOpen,
  onLight,
  onChange,
}: Props & { found: Roster; onChange: () => void }) {
  const id = useId();
  const end = useRef<HTMLHeadingElement>(null);
  const [making, setMaking] = useState(false);
  const [wrong, setWrong] = useState("");
  const answered = found.rows.filter(isAnswered),
    lost = found.rows.filter((r) => r.how === "lost");
  const one = found.rows.length === 1,
    aside = found.aside?.length ?? 0;
  const save = async () => {
    setMaking(true);
    setWrong("");
    try {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await api.rankCsv(text, kind, by));
      link.download = `pop-rocks-ranked-${kind}.csv`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
    } catch (e) {
      setWrong((e as Error).message);
    }
    setMaking(false);
  };
  const point = (r: Ranked) => ({
    onPointerEnter: () => onLight(r.at),
    onPointerLeave: () => onLight(null),
    onFocus: () => onLight(r.at),
    onBlur: () => onLight(null),
  });
  return (
    <>
      <h1 className="title" tabIndex={-1}>
        {one ? called(answered[0]) : `Your list, ${by ? `by what runs in ${spell(by)}` : "the easiest to power first"}`}
      </h1>
      <p className="lead" role="status">
        {told(answered, found)}
        {lost.length > 0 && (
          <>
            {" "}
            <button
              className="text"
              onClick={() => (end.current!.scrollIntoView({ block: "start" }), end.current!.focus())}
            >
              {said(lost.length)} got no answer
            </button>{" "}
            and {lost.length === 1 ? "is" : "are"} at the end.
          </>
        )}
      </p>
      <div className="ask">
        <label htmlFor={id}>Automation to run</label>
        <Kinds id={id} facts={facts} kind={kind} onKind={(k) => onRank(text, k, by)} />
      </div>
      <By by={by} onBy={(b) => onRank(text, kind, b)} />
      {(problem || wrong) && (
        <p className="problem" role="alert">
          {problem || wrong}
        </p>
      )}
      <ol>
        {answered.map((r) => (
          <li key={r.at}>
            {r.how === "town" ? (
              <div className="pick still">
                <Row row={r} />
              </div>
            ) : (
              <button className="pick" onClick={() => onOpen(r)} {...point(r)}>
                <Row row={r} />
              </button>
            )}
          </li>
        ))}
      </ol>
      {lost.length > 0 && (
        <>
          <h2 ref={end} tabIndex={-1}>
            No answer for {lost.length === 1 ? "this one" : `these ${lost.length}`}
          </h2>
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
        {aside > 0 &&
          `${said(aside)} ${aside === 1 ? "row has" : "rows have"} no address, so Pop Rocks left ${aside === 1 ? "it" : "them"} out. `}
        The download is a spreadsheet with your own columns, the answers beside them and the easiest building on top.
        {robots(kind) && ` ${robots(kind)}`}
      </p>
      <div className="acts">
        <button className="solid" onClick={save} disabled={making}>
          {making ? "Making the file" : "Download"}
        </button>
        <button className="line" onClick={onChange}>
          Change the list
        </button>
      </div>
    </>
  );
}

// The address the way the broker typed it, so they can find the row in their own list
const called = (r: Ranked) => [r.street || r.line, r.suite].filter(Boolean).join(", ");

function Row({ row: r }: { row: Answered }) {
  const { service: s, building: b } = r;
  return (
    <>
      <span className="name">{called(r)}</span>
      <span className="score">{s.says}</span>
      <span className="more">
        {b.space ? `${count(b.space)} of ${count(b.sqft)}` : count(b.sqft)} sq ft in {r.place}
        {runsAll(r) ? <br /> : <Reach service={s} />}
        {tight(power(r))}
        {s.short_amps > 0 &&
          r.outside &&
          ` ${BRINGS[r.outside.level]} ${r.day ? r.day.says : `That usually takes ${r.outside.wait}.`}`}
        {r.notes.map((n, i) => (
          <span className={i || r.how === "address" ? "note" : "note check"} key={n}>
            {n}
          </span>
        ))}
      </span>
    </>
  );
}

// What it has next to what the floor takes, and whether the number came from the list
function power(r: Answered) {
  const { service: s } = r,
    whole = r.share_of ?? (s.main?.known ? s.main.amps : null),
    times = s.amps / Math.max(s.need_amps, 1);
  const has = whole ? `An even share of its ${count(whole)} amps is ${amps(s.amps)}` : holds(s);
  return runsAll(r) && times >= 1.05
    ? `${has}, ${times < 10 ? times.toFixed(1) : Math.round(times)} times what the whole floor takes.`
    : `${has}. The whole floor takes ${amps(s.need_amps)}.`;
}

const amps = (n: number) => count(Math.round(n / 10) * 10);
const BRINGS = {
  yes: "The grid outside can likely bring the rest.",
  maybe: "The grid outside might bring the rest.",
  no: "The grid outside is unlikely to bring the rest without a new substation.",
};

// The whole list in a few sentences: how many do it, how sure that is, and what is missing
function told(answered: Answered[], { rows, left, guessed: names }: Roster) {
  const all = answered.filter(runsAll).length,
    helped = answered.filter((r) => !runsAll(r) && isAll(r.service.helped)).length,
    guessed = answered.filter((r) => r.service.by === "size").length,
    filed = answered.filter((r) => ["permit", "listing", "meter"].includes(r.service.by)).length,
    off = answered.filter((r) => r.how === "town").length;
  const n = rows.length,
    each = (k: number, one: string, more: string) => (k === 1 ? one : more);
  const out = [
    n === 1
      ? `Its own power runs ${percent(answered[0].service.share).toLowerCase()} of the floor.`
      : `${all === n ? `All ${said(n).toLowerCase()}` : all ? `${said(all)} of your ${said(n).toLowerCase()}` : "None of them"} can run the whole floor on ${each(all, "its", "their")} own power.`,
  ];
  if (n > 1 && helped) out.push(`${said(helped)} ${all ? "more " : ""}could with roof solar and a battery.`);
  if (guessed)
    out.push(
      guessed === answered.length
        ? `Your list has no amps, so ${each(guessed, "this is", "these are")} a guess from size.`
        : `${said(guessed)} ${each(guessed, "has", "have")} no amps in your list, so ${each(guessed, "that one is", "those are")} a guess from size.`,
    );
  if (filed) out.push(`${said(filed)} ${each(filed, "goes", "go")} by a number on record, such as a city permit.`);
  if (n > 1 && off) out.push(`${said(off)} ${each(off, "isn't", "aren't")} on the map.`);
  if (names)
    out.push(
      `Your rows came without names over their columns, so Pop Rocks read them as ${names}. Paste the row with the names if that is wrong.`,
    );
  if (left) out.push(`Pop Rocks reads 200 lines at a time, so the last ${count(left)} were left out.`);
  return tight(out.join(" "));
}

// Nothing in the list could be found: why, when every line has the same trouble
function none({ rows }: Roster) {
  const why = new Set(rows.map((r) => r.notes[0]));
  if (rows.length && rows.every((r) => r.notes[0].includes("how big")))
    return "None of these are on the map. Add the square feet to each line and Pop Rocks can still work out an answer.";
  return why.size === 1
    ? `None of these got an answer. ${[...why][0]}`
    : "None of these could be found. Give each line a street address, its town and state, and its square feet.";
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
