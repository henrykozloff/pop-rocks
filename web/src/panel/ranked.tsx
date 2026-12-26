import { useEffect, useId, useRef, useState } from "react";
import * as api from "../api";
import type { Asked, Client, Known, Noted, Ranked, Roster, Start } from "../api";
import { ampsAt, count, isAll, percent, spell, tight } from "../format";
import { BookMaker, type Leaf, type OnBook } from "./book";
import { By, EARTH, holds, Kinds, landlord, Letters, Reach, robots, Sqft, Wants } from "./parts";

// The last list they ranked stays on this computer, so a reload or tomorrow morning finds it again, and so do lines
// they typed since and haven't ranked yet
const LIST = "pop-rocks-list",
  DRAFT = "pop-rocks-draft";
const store = (key: string, text: string) => {
  try {
    localStorage.setItem(key, text);
  } catch {
    // Too big to remember. It still works until the app closes
  }
};
export const kept = () => localStorage.getItem(LIST) ?? "";
export const keep = (text: string) => (store(LIST, text), localStorage.removeItem(DRAFT));

type Props = {
  facts: Start;
  text: string;
  runs: Asked; // what the ranking in front of them answers
  asked: Asked; // and what was last asked, which may still be loading
  found: Roster | null; // nothing until there is a list to rank
  busy: boolean;
  problem: string;
  files: File[]; // the ones they just dropped on the window
  onTaken: () => void;
  onRank: (text: string, change: Partial<Asked>) => void;
  onAsk: (change: Partial<Asked>) => void;
  onOpen: (r: Answered) => void;
  onLight: (id: number | null) => void;
  onBook: OnBook;
  onLearned: () => void; // they noted amps, so every other screen has old numbers
  onBack: () => void;
};
export type Answered = Exclude<Ranked, { how: "lost" }>;
const isAnswered = (r: Ranked): r is Answered => r.how !== "lost";
const runsAll = (r: Answered) => isAll(r.service.share);

// A broker's own list of buildings, pasted in and ranked by how much automation each one could power
export function RankedList(p: Props) {
  const [editing, setEditing] = useState(false);
  const top = useRef<HTMLElement>(null),
    moved = useRef(false);
  const ready = !!p.found?.rows.some(isAnswered);
  const typing = editing || !ready;
  useEffect(() => {
    if (moved.current) top.current?.querySelector<HTMLElement>(typing ? "textarea" : "h1")?.focus();
    moved.current = false;
  }, [typing]);
  const turn = (to: boolean) => ((moved.current = true), setEditing(to));
  useEffect(() => void (editing && turn(false)), [p.found]); // the form stays until the new ranking is here
  useEffect(() => void (p.files.length && ready && turn(true)), [p.files]);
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

function Paste({ facts, text: was, runs, found, busy, problem: failed, files, onTaken, onRank }: Props) {
  const [text, setText] = useState(() => (files.length ? was : localStorage.getItem(DRAFT) || was || kept()));
  const [want, setWant] = useState(runs.kind);
  const [said, setSaid] = useState(""); // which files or sheet of a workbook this came from
  const [wrong, setWrong] = useState("");
  const [reading, setReading] = useState(""); // which of their files is being read
  const [fresh, setFresh] = useState(false); // typed since the last answer
  const file = useRef<HTMLInputElement>(null);
  const box = useId(),
    pick = useId();
  const put = (t: string, from = "") => (store(DRAFT, t), setText(t), setSaid(from), setWrong(""), setFresh(true));
  // A spreadsheet is a whole list, and takes the place of the one in the box. Flyers and several files go under it
  const open = async (files: File[]) => {
    const under = files.length > 1 || files.every(api.isFlyer),
      lines = under && text.trim() ? [text.trim()] : [],
      lost: string[] = [];
    let sheet = "",
      why = "";
    for (const [i, f] of files.entries()) {
      setReading(files.length > 1 ? `Reading file ${i + 1} of ${files.length}` : "Reading the file");
      try {
        const got = await api.rowsOf(f);
        lines.push(got.text);
        sheet = got.sheet;
      } catch (e) {
        lost.push(f.name);
        why = (e as Error).message;
      }
    }
    setReading("");
    if (lost.length < files.length) put(lines.join("\n"), sheet && !under ? `This is the sheet called ${sheet}.` : "");
    if (files.length > 1 && lost.length)
      why = `Pop Rocks got nothing out of ${lost.join(" or ")}. Type the address, and the amps if you have them.`;
    setWrong(why);
  };
  useEffect(() => {
    if (!files.length) return;
    onTaken();
    open(files);
  }, [files]);
  const example = () =>
    api.exampleList().then(
      (e) => put(e.text),
      (e) => setWrong(e.message),
    );
  const go = () =>
    text.trim() ? (setFresh(false), onRank(text, { kind: want })) : setWrong("Paste some addresses first.");
  const problem = wrong || failed || (found && !busy && !fresh && !found.rows.some(isAnswered) && none(found));
  return (
    <form className="start" onSubmit={(e) => (e.preventDefault(), go())}>
      <h1 className="title">Rank a list of buildings</h1>
      <p className="lead">
        Paste the ones that are available, straight out of a spreadsheet or an email, or drop their PDF flyers here. Pop
        Rocks finds each one on the map and puts the easiest to automate first.
      </p>
      <div className="field">
        <label htmlFor={box}>Your list</label>
        <textarea
          id={box}
          rows={9}
          spellCheck={false}
          wrap="off"
          readOnly={!!reading}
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
            Open a spreadsheet or flyers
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
          multiple
          accept=".xlsx,.xlsm,.csv,.tsv,.txt,.pdf"
          onChange={(e) => (open([...e.target.files!]), (e.target.value = ""))}
        />
      </div>
      <div className="field stack">
        <label htmlFor={pick}>Automation to run</label>
        <Kinds id={pick} facts={facts} kind={want} onKind={setWant} />
      </div>
      <div className="go">
        <button className="solid" disabled={busy || !!reading}>
          {reading || (busy ? "Finding the buildings" : "Rank them")}
        </button>
      </div>
    </form>
  );
}

function Ranking({
  facts,
  text,
  runs: { kind, by, need, wants },
  asked,
  found,
  busy,
  problem,
  onAsk,
  onOpen,
  onLight,
  onBook,
  onLearned,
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
  // The others could have somebody else's owner, or no room for the client
  const sure = answered.filter((r) => r.how === "address" && !r.small);
  const onMap = answered.filter((r) => r.how === "address").length;
  const leaves = answered.filter((r) => r.how !== "street" && !r.small),
    out = answered.length - leaves.length;
  const { news, remember, noted, line } = useNoted(answered, onLearned, setWrong);
  const save = async (file: Parameters<typeof api.rankFile>[0], name: string) => {
    setMaking(true);
    setWrong("");
    try {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await api.rankFile(file, text, asked));
      link.download = name;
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
        {told(answered, found, need, wants)}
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
        <Kinds id={id} facts={facts} kind={asked.kind} onKind={(kind) => onAsk({ kind })} />
      </div>
      <Sqft
        label="Square feet they need"
        sqft={need}
        least={5000}
        most={facts.max_sqft}
        onSet={(need) => onAsk({ need })}
        onClear={() => onAsk({ need: null })}
      />
      <Wants wants={asked.wants} onWants={(wants) => onAsk({ wants })} />
      <By by={asked.by} onBy={(by) => onAsk({ by })} />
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
                <Row row={r} wants={wants} />
              </div>
            ) : (
              <button className="pick" onClick={() => onOpen(r)} {...point(r)}>
                <Row row={r} wants={wants} />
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
        {!wants && robots(kind) && ` ${robots(kind)}`}
      </p>
      {news.length > 0 && (
        <button className="text" onClick={remember}>
          Remember the amps of {news.length === 1 ? "this building" : `these ${count(news.length)} buildings`} in every
          search
        </button>
      )}
      {noted > 0 && (
        <p className="fine" role="status" ref={line} tabIndex={-1}>
          Every search now starts from the amps of {noted === 1 ? "that building" : `those ${count(noted)} buildings`}.{" "}
          <a href="api/noted.csv">Download all you noted</a>
        </p>
      )}
      {onMap > 0 && (
        <button
          className="text"
          onClick={() => save("list.kml", `pop-rocks-ranked-${asked.kind}.kml`)}
          disabled={making}
        >
          {onMap < answered.length ? `Download the ${count(onMap)} on the map for Google Earth` : EARTH}
        </button>
      )}
      <Letters
        owners={sure.map((r) => r.owner)}
        unsure={answered.filter((r) => r.how === "street" && r.owner && !r.small).length}
        onMake={() => save("list/letters.docx", "pop-rocks-letters.docx")}
        busy={making}
      />
      <BookMaker
        count={leaves.length}
        paged={leaves.filter((r) => r.how === "address").length}
        busy={busy}
        aside={
          out
            ? `${said(out)} more ${out === 1 ? "is" : "are"} left out, too small or only the closest match on the map.`
            : ""
        }
        onMake={(line, onPage) =>
          onBook(
            leaves.map((r) => leafOf(r, { kind, by, wants })),
            { kind, by, need, wants },
            line,
            onPage,
          )
        }
      />
      <div className="acts">
        <button
          className="solid"
          onClick={() => save("list.csv", `pop-rocks-ranked-${asked.kind}.csv`)}
          disabled={making}
        >
          {making ? "Making the file" : "Download"}
        </button>
        <button className="line" onClick={onChange}>
          Change the list
        </button>
      </div>
    </>
  );
}

// The amps in their list that are about a whole building on the map. A suite's own amps, or those of a whole park, say
// nothing certain about the building
export const wholeOf = (r: Answered) =>
  r.how !== "address" || r.listed ? null : r.building.space ? r.main : r.suite || r.share_of ? null : r.amps;

// The same for one row that gets opened, where the page shows which building it is. Only a size a good bit over the roof's
// means a park then
export const isLoose = (r: Answered) =>
  r.how !== "address" || (r.listed ?? 0) > r.building.sqft / 0.85 || (!r.building.space && !!(r.suite || r.share_of));

// The buildings whose amps Pop Rocks doesn't start from yet, and how many it just took over. One that is in the list
// twice counts once, and not at all when its rows disagree
function useNoted(answered: Answered[], onLearned: () => void, onWrong: (why: string) => void) {
  const [known, setKnown] = useState<Noted[] | null>(null);
  const [noted, setNoted] = useState(0);
  const line = useRef<HTMLParagraphElement>(null);
  useEffect(() => void api.noted().then(setKnown, () => {}), []);
  useEffect(() => line.current?.focus(), [noted]); // the button is gone
  const said = new Map<string, Known[]>();
  for (const r of answered) {
    const { lon, lat } = r,
      amps = wholeOf(r),
      at = `${lon},${lat}`;
    if (amps) said.set(at, [...(said.get(at) ?? []), { lon, lat, amps, volts: r.volts ?? 480, source: "list" }]);
  }
  const alike = (a: Known, b: Omit<Known, "source">) =>
    a.lon === b.lon && a.lat === b.lat && a.amps === b.amps && a.volts === b.volts;
  const news = [...said.values()]
    .filter((all) => all.every((k) => alike(k, all[0])) && known && !known.some((k) => alike(all[0], k)))
    .map(([k]) => k);
  const remember = () =>
    api.jot(news).then(
      (now) => (setNoted(news.length), setKnown(now), onLearned()),
      (e) => onWrong(e.message),
    );
  return { news, remember, noted, line };
}

// The address the way the broker typed it, so they can find the row in their own list
const called = (r: Ranked) => [r.street || r.line, r.suite].filter(Boolean).join(", ");

// Its page in a client's book, which opens the way the row does
const leafOf = (r: Answered, client: Client): Leaf => ({
  name: r.shown,
  at: r.how === "address" ? { lon: r.lon, lat: r.lat } : null,
  fit: { ...client, amps: r.amps, volts: r.volts, space: r.space, main: r.main, suite: r.suite || null },
  row: r,
});

function Row({ row: r, wants }: { row: Answered; wants: string | null }) {
  const { service: s, building: b } = r;
  return (
    <>
      <span className="name">{called(r)}</span>
      <span className="score">{s.says}</span>
      <span className="more">
        {b.space ? `${count(b.space)} of ${count(b.sqft)}` : count(b.sqft)} sq ft in {r.place}
        {runsAll(r) ? <br /> : <Reach service={s} />}
        {tight(power(r, wants))}
        {s.short_amps > 0 && r.outside && ` ${BRINGS[r.outside.level]}`}
        {s.short_amps > 0 && (r.day ? ` ${r.day.says}` : r.outside && ` That usually takes ${r.outside.wait}.`)}
        {r.owner && <span className="note">Owned by {landlord(r.owner)}</span>}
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
function power(r: Answered, wants: string | null) {
  const { service: s } = r,
    whole = r.share_of ?? (s.main?.known ? s.main.amps : null),
    times = s.amps / Math.max(s.need_amps, 1),
    part = !!r.building.space;
  const has = whole ? `An even share of its ${ampsAt(whole, s.volts, wants)} is ${amps(s.amps)}` : holds(s, wants);
  return runsAll(r) && times >= 1.05
    ? `${has}, ${times < 10 ? +times.toFixed(1) : Math.round(times)} times what ${wants ? "they ask for" : `${part ? "that" : "the whole floor"} takes`}.`
    : wants
      ? `${has}.`
      : `${has}. ${part ? "That" : "The whole floor"} takes ${count(s.need_amps)}.`;
}

const amps = (n: number) => count(Math.round(n / 10) * 10);
const BRINGS = {
  yes: "The grid outside can likely bring the rest.",
  maybe: "The grid outside might bring the rest.",
  no: "The grid outside is unlikely to bring the rest without a new substation.",
};

// The whole list in a few sentences: how many do it, how sure that is, and what is missing
function told(answered: Answered[], { rows, left, guessed: names }: Roster, need: number | null, wants: string | null) {
  const roomy = answered.filter((r) => !r.small),
    small = answered.length - roomy.length,
    all = roomy.filter(runsAll).length,
    helped = roomy.filter((r) => !runsAll(r) && isAll(r.service.helped)).length,
    guessed = answered.filter((r) => r.service.by === "size").length,
    noted = answered.filter((r) => r.service.by === "noted").length,
    filed = answered.filter((r) => !["typed", "share", "size", "noted"].includes(r.service.by)).length,
    off = answered.filter((r) => r.how === "town").length;
  const n = rows.length,
    each = (k: number, one: string, more: string) => (k === 1 ? one : more);
  const out = [
    n === 1
      ? `Its own power runs ${percent(answered[0].service.share).toLowerCase()} of the floor.`
      : `${all === n ? `All ${said(n).toLowerCase()}` : all ? `${said(all)} of your ${said(n).toLowerCase()}` : "None of them"} ${wants ? `${each(all, "has", "have")} the ${wants} they ask for.` : `can run ${need ? `all ${count(need)} square feet` : "the whole floor"} on ${each(all, "its", "their")} own power.`}`,
  ];
  if (n > 1 && helped)
    out.push(`${said(helped)} ${all ? "more " : ""}could ${wants ? "do it " : ""}with roof solar and a battery.`);
  if (small) out.push(`${said(small)} ${each(small, "is", "are")} too small for that.`);
  if (guessed)
    out.push(
      guessed === answered.length
        ? `Your list has no amps, so ${each(guessed, "this is", "these are")} a guess from size.`
        : `${said(guessed)} ${each(guessed, "has", "have")} no amps in your list, so ${each(guessed, "that one is", "those are")} a guess from size.`,
    );
  if (noted) out.push(`${said(noted)} ${each(noted, "goes", "go")} by the amps you noted before.`);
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
