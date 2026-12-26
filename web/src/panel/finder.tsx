import { Fragment, useId, useRef } from "react";
import * as api from "../api";
import type { Match, Matches, Message, Need, Place, Start } from "../api";
import { ampsAt, count, isAll, miles, mw, spell, tight } from "../format";
import { By, EARTH, Kinds, landlord, Letters, robots, Sqft, Waiting, Wants, type Heard } from "./parts";

type Props = {
  facts: Start;
  need: Need; // what the list in front of them answers
  asked: Need; // and what was last asked, which may still be loading
  found: Matches;
  message?: Message; // what a client wrote, when the need was read from that
  heard: Heard | null;
  onHeard: (h: null) => void;
  onNeed: (change: Partial<Need>) => void;
  onOpen: (b: Match) => void;
  onLight: (id: number | null) => void;
  backTo: string;
  onBack: () => void;
  onLand: () => void;
};

// For a client with a need and no building yet: the buildings in one place whose power likely covers it
export function Finder(p: Props) {
  const { facts, need, asked, found, message, heard, onHeard, onNeed, onOpen, onLight, backTo, onBack, onLand } = p;
  const kind = useId();
  const where = need.where,
    inside = !!where?.states;
  return (
    <section className="results">
      <button className="text back" onClick={onBack}>
        {backTo}
      </button>
      <h1 className="title">
        Buildings {!where ? "in the lower 48" : inside ? `in ${place(need)}` : `near ${where.label}`}
      </h1>
      {where?.sub.endsWith("Address not mapped") && (
        <p className="lead">
          That address isn't on the map, but its {inside ? "state" : /^\d{5}$/.test(where.label) ? "ZIP code" : "town"}{" "}
          is. If you see the building on the map, click it.
        </p>
      )}
      {where?.sub === "Name not mapped" && (
        <p className="lead">
          No building goes by that name on the map, but its town is there. If you see the building, click it.
        </p>
      )}
      {where?.sub === "Town not mapped" && (
        <p className="lead">
          That town isn't on the map, but its state is. If you know a bigger town close by, try that one.
        </p>
      )}
      {where?.sub.startsWith("The middle of") && <p className="lead">{where.sub}, and 15 miles around it.</p>}
      {message && <Said message={message} need={need} onNeed={onNeed} />}
      <form className="card need" onSubmit={(e) => e.preventDefault()}>
        <div className="ask">
          <label htmlFor={kind}>Automation</label>
          <Kinds id={kind} facts={facts} kind={asked.kind} onKind={(kind) => onNeed({ kind })} />
          <small>{facts.plants.find((p) => p.id === need.kind)?.about}</small>
        </div>
        <Sqft
          label="Square feet to automate"
          sqft={need.sqft}
          least={20_000}
          most={facts.max_sqft}
          onSet={(sqft) => onNeed({ sqft })}
        />
        <Wants wants={asked.wants} onWants={(wants) => onNeed({ wants })} />
        <By by={asked.by} onBy={(by) => onNeed({ by })} />
        <p role="status">{told(found, need)}</p>
        {(need.filed || found.known > 0) && (
          <button type="button" className="text" onClick={() => onNeed({ filed: !need.filed })}>
            {need.filed
              ? "Show the others too"
              : `Show only the ${found.known === 1 ? "one" : count(found.known)} whose power isn't a guess`}
          </button>
        )}
        {found.split && (
          <p>
            {found.split.count} buildings of about {count(found.split.sqft)}
            {found.split.wants && tight(` with ${found.split.wants} each`)} would likely work, because each brings its
            own service.{" "}
            <button
              type="button"
              className="link"
              onClick={() => onNeed({ sqft: found.split!.sqft, wants: found.split!.wants })}
            >
              Find those
            </button>
          </p>
        )}
      </form>
      <Waiting heard={heard} onHeard={onHeard} />
      <ol>
        {found.picks.map((b) => (
          <li key={b.id}>
            <button
              className="pick"
              onClick={() => onOpen(b)}
              onPointerEnter={() => onLight(b.id)}
              onPointerLeave={() => onLight(null)}
              onFocus={() => onLight(b.id)}
              onBlur={() => onLight(null)}
            >
              <span className="name">{b.name}</span>
              <span>{count(b.sqft)} sq ft</span>
              <span className="more">
                {[b.known_as, b.place].filter(Boolean).join(", ")}
                {(b.known_as || b.place) && ". "}
                <span className={`level ${LEVEL[b.says]}`}>
                  {need.wants ? tight(HAS[b.says](b, need.wants)) : SAYS[b.says](b)}
                </span>
                {GOING[b.by] && `, going by ${GOING[b.by]}${b.paper}`}. {then(b)}
                {stands(b)} {more(b)}
                {b.owner && ` Owned by ${landlord(b.owner)}.`}
              </span>
            </button>
          </li>
        ))}
      </ol>
      {found.picks.length > 0 ? (
        <>
          <p className="fine">
            {need.filed
              ? "A permit says what the city approved and a meter what was used"
              : "Unless it says what it goes by, such as a permit or your note, what each one runs is a guess from its size, or from being a factory"}
            , so ask for the amps on the main switchgear before a tour. A plant that still works may already use its
            power. {!need.wants && robots(need.kind) && `${robots(need.kind)} `}
            Sizes are measured from the roof, and some roofs cover more than one building. Pop Rocks can't tell which
            ones are for lease or sale.
          </p>
          <a className="text" href={`api/find.csv?${api.needQuery(asked)}`} download>
            Download as a spreadsheet
          </a>
          <a className="text" href={`api/find.kml?${api.needQuery(asked)}`} download>
            {EARTH}
          </a>
          <Letters owners={found.picks.map((b) => b.owner)} href={`api/find/letters.docx?${api.needQuery(asked)}`} />
        </>
      ) : (
        <button className="text" onClick={onLand}>
          Search open land for a new plant instead
        </button>
      )}
    </section>
  );
}

// How a client's message was read, for whatever the boxes below don't show
function Said({ message, need, onNeed }: { message: Message; need: Need; onNeed: Props["onNeed"] }) {
  const { sqft, most, kind, by, where, also } = message;
  const was = useRef(need).current; // what it was first filled in with, since each of these is over once its box is changed
  const missing = [
    !sqft && need.sqft === was.sqft && "a size",
    !by && need.by === was.by && "a date",
    !kind && need.kind === was.kind && "what they'd run",
  ].filter(Boolean);
  const others = [where, ...also].filter((p): p is Place => !!p && p.label !== need.where?.label);
  return (
    <p className="lead">
      Filled in from your text.
      {most &&
        need.sqft === sqft &&
        ` They'd take ${count(sqft!)} to ${count(most)} square feet, and this goes by the smaller one.`}
      {!where &&
        !need.where &&
        ` It ${others.length ? "doesn't say where they want to be" : "names no town or state"}, so this looks at the whole country.`}
      {missing.length > 0 &&
        ` Pop Rocks didn't find ${missing.join(", ").replace(/, ([^,]*)$/, " or $1")} in it, so check that below.`}
      {others.length > 0 && (where ? " It also names " : " It names ")}
      {others.map((p, i) => (
        <Fragment key={p.label}>
          {i > 0 && (i === others.length - 1 ? " and " : ", ")}
          <button type="button" className="link" onClick={() => onNeed({ where: p })}>
            {p.label}
          </button>
        </Fragment>
      ))}
      {others.length > 0 && "."}
    </p>
  );
}

const place = ({ where }: Need) => (where!.kind === "region" ? `the ${where!.label}` : where!.label);
// Rounded down like in the spreadsheet, so it never says more than there is
const about = (sqft: number) =>
  sqft < 1000 ? "none of it" : `about ${count(Math.floor(sqft / 1000) * 1000)} square feet`;

const GOING: Partial<Record<Match["by"], string>> = {
  noted: "a note",
  permit: "its city permit",
  part: "its city permit",
  listing: "its listing",
  contract: "its power contract",
  least: "its power deal",
  meter: "its meter",
};
const LEVEL = { runs: "yes", just: "maybe", lease: "maybe", some: "no" };
const SAYS: Record<Match["says"], (b: Match) => string> = {
  runs: () => "Likely runs all of it",
  just: () => "Would only just run all of it",
  lease: (b) => `Runs ${about(b.runs)} on an even share of its power, and all of it if the lease promises more`,
  some: (b) => `Likely runs ${about(b.runs)}`,
};

// The same for a client who asks for a service, next to what each building likely has. When they take only a part of one,
// that is an even share of its amps
const own = (b: Match, wants: string) =>
  b.main > b.amps
    ? `${ampsAt(b.main, 480, wants, b.paper)}, ${count(b.amps)} of them as an even share`
    : ampsAt(b.amps, 480, wants, b.paper);
const HAS: Record<Match["says"], (b: Match, wants: string) => string> = {
  runs: (b, wants) => `Likely has ${own(b, wants)}`,
  just: (b, wants) => `Likely has about ${own(b, wants)}, just what they ask for`,
  lease: (b, wants) => `Likely has ${own(b, wants)}, and all they ask for if the lease promises more`,
  some: (b, wants) => `Likely has ${own(b, wants)}, short of the ${wants} they ask for`,
};

// By the date, for one that would need more power first. What it runs today is already said
function then({ day, says }: Match) {
  if (!day || says === "runs" || says === "just") return "";
  if (day.share > day.own + 0.005) return `${day.says} `;
  if (says === "lease") return "";
  const [, or] = day.says.split(", or ");
  return or
    ? `Could be ${or.replace(" if ", ` by ${spell(day.by)} if `)} `
    : `More power would likely come after ${spell(day.by)}. `;
}

// What a broker rules one out on before the drive: how tall it is, and what it is now
function stands(b: Match) {
  const tall = b.height ? `${Math.round(b.height * 3.281)} feet to the roof` : "Roof height not mapped",
    what = b.factory ? "built as a factory" : b.use && `marked ${b.use.toLowerCase()}`;
  return `${[tall, what].filter(Boolean).join(", ")}.`;
}

// The whole answer in a few sentences: how many there are, how many likely do it, and what to do when none would
function told(f: Matches, need: Need) {
  const around = need.where && !need.where.states ? `within 15 miles` : "there";
  if (!f.checked && need.filed) return `Pop Rocks only has guesses for the power of the buildings ${around}.`;
  if (!f.checked) return `Pop Rocks has no building of 50,000 square feet or more ${around}. Try a bigger town.`;
  const one = f.fit === 1,
    where = `${around}${need.filed ? " whose power isn't a guess" : ""}`,
    these = `${count(f.checked)} buildings ${where}`;
  const start =
    f.checked === 1
      ? `The only ${need.filed ? "" : "big "}building ${where} is the ${one ? "right" : "wrong"} size`
      : f.fit
        ? `${count(f.fit)} of the ${these} ${one ? "is" : "are"} the right size`
        : `None of the ${these} is the right size`;
  if (!f.fit) return `${start}.`;
  const usual = need.filed
      ? "Going by that"
      : `On the power ${one ? "a building" : "buildings"} this size usually ${one ? "has" : "have"}`,
    sure = f.does - f.just;
  // A low roof, a shop floor or a company's plant is a poor fit however good its power is, so those are counted apart
  const POOR = "a low roof, shops in it or a company's name on it",
    last = after(f);
  const them = need.wants ? `the ${need.wants} they ask for` : "",
    likely = (n: number) =>
      need.wants ? `likely ${n === 1 ? "has" : "have"} ${them}` : `likely run${n === 1 ? "s" : ""} it`;
  const runs = !f.does
    ? f.poor
      ? `${usual}, ${count(f.poor)} ${likely(f.poor)}, but ${f.poor === 1 ? "it has" : "each has"} ${POOR}${last}.`
      : `${usual}, none is likely to have ${them || `the ${mw(f.mw)} it takes`}.`
    : one && f.just
      ? `${usual}, it ${need.wants ? `has just about ${them}` : "would only just run it"}.`
      : need.wants
        ? `${usual}, ${sure ? `${all(sure, f.fit)} ${likely(sure === f.fit ? 1 : sure)}` : `none likely has more than ${them}`}${f.just ? `${sure ? ", and" : ", but"} ${count(f.just)} ${sure ? "more " : ""}${f.just === 1 ? "has" : "have"} just about that` : ""}.`
        : `${usual}, ${sure ? `${all(sure, f.fit)} ${likely(sure === f.fit ? 1 : sure)}` : "none runs it with room to spare"}${f.just ? `${sure ? ", and" : ", but"} ${count(f.just)} ${sure ? "more " : ""}would only just` : ""}.`;
  const filed =
    !need.filed && f.filed
      ? ` ${f.filed === f.does ? (f.filed === 1 ? "That one goes" : "All of those go") : f.filed === 1 ? "One of those goes" : `${count(f.filed)} of those go`} by a real number, such as a city permit or one you noted.`
      : "";
  const others =
    f.does && f.poor
      ? ` ${f.poor === 1 ? "One more has" : `Another ${count(f.poor)} have`} the power but also ${POOR}${last}.`
      : "";
  const lease = f.lease
    ? ` ${f.does || f.poor ? `Another ${count(f.lease)}` : count(f.lease)} would if the lease promises more than an even share of the building's power.`
    : "";
  const best =
    (need.filed ? f.fit : f.does + f.poor + f.lease) > f.picks.length
      ? ` The ${count(f.picks.length)} best are below.`
      : "";
  return tight(`${start}. ${runs}${filed}${others}${lease}${best}${byThen(f.picks, need.by)}`);
}
// Where the ones that run it but are a poor fit ended up in the list
function after({ picks, poor }: Matches) {
  const theirs = (p: Match) => p.poor && (p.says === "runs" || p.says === "just"),
    first = picks.findIndex(theirs);
  if (first < 0) return poor === 1 ? ", so it isn't below" : ", so they aren't below";
  if (picks.slice(first).every((p) => p.poor)) return poor === 1 ? ", so it comes last" : ", so they come last";
  return "";
}
// How many of the ones in the list make a date, and what the others are waiting on
function byThen(picks: Match[], by: string | null) {
  const dated = picks.filter((p) => p.day);
  if (!by || !dated.length) return "";
  const short = dated.filter((p) => !isAll(p.day!.share) && isAll(p.day!.maybe)),
    just = dated.filter((p) => p.says === "just").length,
    will = dated.filter((p) => isAll(p.day!.share)).length - just,
    lease = short.filter((p) => p.day!.needs === "lease").length,
    power = short.length - lease;
  const start = `By ${spell(by)}`,
    of = (n: number) => `${n === dated.length ? `all ${count(n)}` : `${count(n)} of the ${count(dated.length)}`} below`;
  if (!will && !just && !short.length)
    return ` ${start}, none of those below would likely have the power for all of it.`;
  const out = [];
  if (will)
    out.push(`${start}, ${of(will)} would likely run all of it${just ? `, and ${count(just)} only just` : ""}.`);
  else if (just) out.push(`${start}, ${of(just)} would only just run all of it.`);
  const first = lease || power,
    more = out.length
      ? `${first === 1 ? "One more" : `Another ${count(first)}`} might`
      : `${start}, ${of(first)} might`;
  const PROMISE = "if the lease promises more",
    POWER = "if more power is done in time";
  if (first) out.push(`${more} ${lease ? PROMISE : POWER}${lease && power ? `, and ${count(power)} ${POWER}` : ""}.`);
  return ` ${out.join(" ")}`;
}
const all = (n: number, of: number) => (n === of ? (n === 1 ? "it" : "every one") : count(n));

// What the grid outside could add
function more(b: Match) {
  if (b.spare === 0) return "The utility shows no spare room close by.";
  if (b.spare !== null)
    return b.level === "yes"
      ? `The utility shows ${mw(b.spare)} spare close by.`
      : `The utility shows only ${mw(b.spare)} spare close by.`;
  if (b.supply_mi === null) return "No strong substation is close by.";
  const kv = b.supply_kv ? `${b.supply_kv.toFixed(0)}\u00a0kV ` : "";
  return `${kv ? "A" : "The closest"} ${kv}${b.supply_tap ? "line" : "substation"} is ${miles(b.supply_mi)} away.`;
}
