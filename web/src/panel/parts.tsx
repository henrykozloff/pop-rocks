import { Fragment, useEffect, useId, useRef, useState } from "react";
import type { Fit, Owned as Behind, Owner, Row, Service, Site, Start } from "../api";
import {
  ampsAt,
  ampsIn,
  asService,
  carries,
  count,
  inFull,
  isAll,
  MONTHS,
  money,
  mw,
  percent,
  quarters,
  spell,
  tight,
  typed,
} from "../format";
import { released } from "../press";
import { caseOf, type Moment } from "../three/blueprint";

// The pieces both reports are made of: the one about open land and the one about a building.

export function From({ site }: { site: Site }) {
  return (
    <a
      href={`https://www.google.com/maps/@${site.lat},${site.lon},${site.building ? 900 : 2500}m/data=!3m1!1e3`}
      target="_blank"
      rel="noreferrer"
    >
      See it from above
    </a>
  );
}

// Rows of facts. A source is named once, under the last row in a run that shares it
export function Facts({ title, rows, note }: { title: string; rows: Row[]; note?: string }) {
  return (
    <section className="card">
      <h2>{title}</h2>
      {note && <p>{note}</p>}
      <dl>
        {rows.map((row, i) => (
          <div className={row.flag ? "fact flag" : "fact"} key={row.label}>
            <dt>{row.label}</dt>
            <dd>{row.value}</dd>
            {row.detail && <p>{tight(row.detail)}</p>}
            {row.source && rows[i + 1]?.source !== row.source && (
              <small>
                {row.url ? (
                  <a href={row.url} target="_blank" rel="noreferrer">
                    {row.source}
                  </a>
                ) : (
                  row.source
                )}
              </small>
            )}
          </div>
        ))}
      </dl>
    </section>
  );
}

// Everyone worth a call and what to ask them. The utility has a phone number and the owner an address, since nobody
// publishes the owner's number
const WHO = { utility: "The utility", landlord: "The owner", electrician: "An electrician" };
const LETTER = { utility: "Copy an email to them", landlord: "Copy a letter to them", electrician: "" };
const LINE = {
  "new service": "Its line for new service",
  "business customers": "Its line for business customers",
  "customer service": "Its main customer line",
  "main office": "Its main office",
  "": "",
};
const PAGE = {
  "new business service": "Its page for new or bigger business service",
  "new service": "Its page for new service",
  "business customers": "Its page for business customers",
  contact: "Its contact page",
  "": "",
};
const UNOWNED = "Pop Rocks has no owner on file for this one. The listing or the county assessor should have it.";
const NO_NUMBER = "Pop Rocks couldn't confirm a phone number for it.";
const NOBODY = "No utility is mapped here. The state's utility commission can say who serves it.";
const host = (url: string) => new URL(url).host.replace(/^www\./, "");

export function Call({ call, onOwner }: { call: Site["call"]; onOwner?: (id: number) => void }) {
  return (
    <section className="card call">
      <h2>Who to call next</h2>
      {call.ask.map(({ who, ask, letter }) => (
        <Fragment key={who}>
          {call.ask.length > 1 && <h3>{WHO[who]}</h3>}
          {who === "utility" && <Utility call={call} />}
          {who === "landlord" && <Owned by={call.owner} onOwner={onOwner} />}
          <blockquote>
            {ask.map((q) => (
              <p key={q}>{tight(q)}</p>
            ))}
          </blockquote>
          {letter && <Copy text={() => letter} says={LETTER[who]} plain />}
        </Fragment>
      ))}
    </section>
  );
}

// Who has it and where to write to them. A person's name stays on the county's own site
function Owned({ by, onOwner }: { by: Owner | null; onOwner?: (id: number) => void }) {
  if (!by) return <p>{UNOWNED}</p>;
  const more = by.more > 0 && by.id && onOwner;
  return (
    <>
      {by.who === "firm" ? (
        <p>
          <strong>{by.name}</strong>
          {by.mail && (
            <>
              <br />
              {by.mail}
            </>
          )}
        </p>
      ) : (
        <p>{UNNAMED[by.who]}</p>
      )}
      {by.aside && <p>{by.aside}</p>}
      {more && (
        <p>
          <button className="link" onClick={() => onOwner(by.id!)}>
            {by.more === 1 ? "One more building" : `${count(by.more)} more buildings`}
          </button>{" "}
          on the map {by.more === 1 ? "is" : "are"} {taxed(by)}
          {by.names > 1 && `, under ${by.names} names`}.
        </p>
      )}
      <small>
        {lot(by)}
        <a href={by.source.page} target="_blank" rel="noreferrer">
          {by.source.name}
        </a>
        , {by.source.as_of}
      </small>
    </>
  );
}
const taxed = ({ known, name, names }: Owner) =>
  known && known !== name ? `taxed to ${known}` : `taxed to the same ${names > 1 ? "address" : "owner"}`;
const UNNAMED: Record<string, string> = {
  person: "A private person has it, so Pop Rocks leaves out the name. The county shows it under the parcel number.",
  several: "This lot is split between several owners, like a condo. The county lists them under the parcel number.",
  hidden: "The county's map leaves the owner's name out. Its assessor can look it up by the parcel number.",
};
// "PSBP Industrial LLC (Link Logistics)", since few people know the first name
export const landlord = ({ name, known }: { name: string; known: string }) =>
  known && known !== name ? `${name} (${known})` : name;
const lot = ({ parcel, county }: Owner) =>
  [parcel && `Parcel ${parcel}`, county].filter(Boolean).join(", ") + (parcel || county ? ". " : "");

function Utility({ call: { utility, sure, map, contact, others, desk } }: { call: Site["call"] }) {
  if (!utility) return <p>{NOBODY}</p>;
  return (
    <>
      <p>
        {!sure && "Most likely "}
        <strong>{utility}</strong>
        {sure && map && ", by the state's own map"}
      </p>
      {contact?.phone ? (
        <p className="ring">
          <Phone number={contact.phone} />
          {LINE[contact.phone_for]}.{!desk.startsWith(contact.phone_for) && ` Ask for the ${desk}.`}
        </p>
      ) : (
        <p>
          {NO_NUMBER} Ask for the {desk}.
        </p>
      )}
      {(contact?.page || contact?.site) && (
        <p>
          <a className="page" href={contact.page || contact.site} target="_blank" rel="noreferrer">
            {contact.page ? PAGE[contact.page_about] : "Its website"}
          </a>
        </p>
      )}
      {contact?.phone && (
        <small>
          Read on{" "}
          <a href={contact.phone_page} target="_blank" rel="noreferrer">
            {host(contact.phone_page)}
          </a>
          , {contact.read}
        </small>
      )}
      {others.length > 0 && (
        <p>
          If it isn't theirs, try{" "}
          {others.map(({ name, contact }, i) => (
            <Fragment key={name}>
              {i > 0 && " or "}
              {name}
              {contact?.phone && (
                <>
                  {" at "}
                  <Phone number={contact.phone} />
                </>
              )}
            </Fragment>
          ))}
          .
        </p>
      )}
    </>
  );
}

const Phone = ({ number }: { number: string }) => <a href={`tel:+1${number.replaceAll("-", "")}`}>{number}</a>;

// The same as plain text
function callText({ utility, sure, contact, others, desk, ask, owner }: Site["call"]) {
  const who = {
    landlord: !owner
      ? UNOWNED
      : owner.who === "firm"
        ? [`${landlord(owner)}, ${owner.mail}`.replace(/, $/, ""), owner.aside, lot(owner).trim()]
            .filter(Boolean)
            .join("\n")
        : `${UNNAMED[owner.who]} ${lot(owner)}`.trim(),
    electrician: "",
    utility: !utility
      ? NOBODY
      : [
          `${sure ? "" : "Most likely "}${utility}, ${desk}`,
          contact?.phone ? `${contact.phone} (${LINE[contact.phone_for].toLowerCase()})` : NO_NUMBER,
          contact?.page || contact?.site,
          others.length > 0 &&
            `If it isn't theirs: ${others.map((o) => [o.name, o.contact?.phone].filter(Boolean).join(", ")).join(" or ")}`,
        ]
          .filter(Boolean)
          .join("\n"),
  };
  return ask.flatMap((g) => [`${WHO[g.who]}: ${who[g.who]}`.replace(/: $/, ""), ...g.ask.map((q) => `- ${q}`)]);
}

export function Gaps({ gaps }: { gaps: Site["gaps"] }) {
  return (
    <section className="card">
      <h2>What Pop Rocks can't see</h2>
      <dl>
        {gaps.map((g) => (
          <div className="gap" key={g.what}>
            <dt>{g.what}</dt>
            <dd>{g.text}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function Sources({ sources }: { sources: Site["sources"] }) {
  return (
    <details className="sources">
      <summary>Where the numbers come from</summary>
      <ul>
        {sources.map((s) => (
          <li key={s.name}>
            <a href={s.url} target="_blank" rel="noreferrer">
              {s.name}
            </a>
            , {s.as_of}
          </li>
        ))}
      </ul>
    </details>
  );
}

type ActsProps = { kept: boolean; saving: boolean; what: string; onKeep: () => void; text: () => string };
export function Acts({ kept, saving, what, onKeep, text }: ActsProps) {
  return (
    <div className="acts">
      <button className="solid" onClick={() => saving || onKeep()} aria-disabled={saving}>
        {kept ? "Remove from saved" : `Save this ${what}`}
      </button>
      <Copy text={text} />
    </div>
  );
}

// What is left to do on the letters to these owners
export function signed(owners: (Behind | null)[]) {
  const has = owners.filter((o) => o !== null),
    all = new Set(has.map((o) => o.one)).size,
    blank = all - new Set(has.filter((o) => o.post).map((o) => o.one)).size,
    names = `${all === 1 ? "It leaves" : "Each letter leaves"} a blank for your name and number`;
  const mail =
    !blank || all === 1
      ? blank && " and for their address, which no parcel map has"
      : `, and ${count(blank)} of them ${blank === 1 ? "leaves" : "leave"} one for an address that no parcel map has`;
  return `A Word file. ${names}${mail || ""}.`;
}

// The way to write to every owner on a list at once: a link when the file has an address, or else a button that makes
// it. `unsure` is how many more have an owner who may be somebody else's
type LettersProps = {
  owners: (Behind | null)[];
  unsure?: number;
  href?: string;
  onMake?: () => void;
  busy?: boolean;
};
export function Letters({ owners, unsure = 0, href, onMake, busy }: LettersProps) {
  const has = owners.filter((o) => o !== null),
    many = new Set(has.map((o) => o.one)).size,
    none = owners.length - has.length;
  if (!many) return null;
  const says = many === 1 ? "Download a letter to the owner" : `Download letters to the ${count(many)} owners`;
  return (
    <>
      {href ? (
        <a className="text" href={href} download>
          {says}
        </a>
      ) : (
        <button className="text" onClick={onMake} disabled={busy}>
          {says}
        </button>
      )}
      <p className="fine">
        {signed(owners)}
        {many < has.length && " An owner with more than one of these gets one letter about all of them."}
        {none > 0 && ` ${count(none)}\u00a0of these ${none === 1 ? "has" : "have"} no company on file.`}
        {unsure > 0 &&
          ` ${count(unsure)}\u00a0more ${unsure === 1 ? "is only the closest match, so check it" : "are only the closest match, so check them"} on the map before you write.`}
      </p>
    </>
  );
}

// A map file with every outline on it. The owners and the notes stay out, since a map gets passed on
export const EARTH = "Download for Google Earth";

// Something to remember about a building they saved. It is kept when they stop typing, leave the box or close the page,
// so nothing typed gets lost, and when it can't be kept the box stays open with the words in it. `onKeep` says whether
// it was
type NoteProps = { words: string; about: string; onKeep: (words: string) => Promise<boolean> };
export function Note({ words, about, onKeep }: NoteProps) {
  const [typed, setTyped] = useState<string | null>(null); // nothing while the box is closed
  const open = useRef<HTMLButtonElement>(null),
    back = useRef(false); // whether closing the box puts the focus on the button that opened it
  const keep = useRef(async () => true);
  keep.current = async () => typed === null || typed.trim() === words || onKeep(typed.trim());
  useEffect(() => {
    const wait = setTimeout(() => keep.current(), 1000);
    return () => clearTimeout(wait);
  }, [typed]);
  useEffect(() => {
    const leave = () => void keep.current();
    window.addEventListener("pagehide", leave);
    return () => (window.removeEventListener("pagehide", leave), leave());
  }, []);
  useEffect(() => {
    if (typed === null && back.current) open.current?.focus();
    back.current = false;
  }, [typed === null]);
  // Everything under the box moves up when it closes, so a press on something there is let through first
  const close = async (stay: boolean) => {
    if (!(await keep.current())) return;
    await released();
    back.current = stay;
    setTyped(null);
  };
  if (typed === null)
    return (
      <>
        {words && <p className="noted">{words}</p>}
        <button
          ref={open}
          className="text"
          onClick={() => setTyped(words)}
          aria-label={`${words ? "Change the" : "Add a"} note about ${about}`}
        >
          {words ? "Change the note" : "Add a note"}
        </button>
      </>
    );
  return (
    <div
      className="writing"
      onBlur={(e) => {
        if (e.currentTarget.contains(e.relatedTarget)) return;
        if (document.hasFocus()) close(false);
        else keep.current(); // they went to another window, and may come back to it
      }}
    >
      <textarea
        className="noted"
        rows={3}
        maxLength={2000}
        autoFocus
        aria-label={`Your note about ${about}`}
        placeholder="What the owner said, or when it comes free"
        value={typed}
        onChange={(e) => setTyped(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape" || (e.key === "Enter" && (e.metaKey || e.ctrlKey))) close(true);
        }}
      />
      <button className="text" onClick={() => close(true)}>
        Keep it
      </button>
    </div>
  );
}

type CopyProps = { text: () => string; says?: string; plain?: boolean };
export function Copy({ text, says = "Copy as text", plain }: CopyProps) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(text());
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };
  return (
    <button className={plain ? "text letter" : "line"} onClick={copy}>
      {copied ? "Copied" : says}
    </button>
  );
}

// What the automation draws and where it goes. Pointing at a line lights that system up in the blueprint
export function Power({ site, moment, onFocus }: { site: Site; moment: Moment; onFocus: (s: string | null) => void }) {
  const { energy } = site,
    name = caseOf(moment),
    now = energy.cases[name],
    plain = energy.cases.grid;
  const average = energy.systems
    .map((s, k) => ({ id: s, name: energy.names[s], mw: energy.load[moment.month].reduce((a, h) => a + h[k], 0) / 24 }))
    .filter((s) => s.mw > 0.0005)
    .sort((a, b) => b.mw - a.mw);
  const saves = plain.cost !== null && now.cost !== null ? plain.cost - now.cost : 0;
  const with_ = {
    grid: "no solar or battery",
    solar: "roof solar",
    battery: "the battery",
    both: "roof solar and the battery",
  }[caseOf({ ...moment, bigger: false }) as "grid"];
  return (
    <section className="card">
      <h2>{site.building ? "What the whole floor would draw" : "What the plant would draw"}</h2>
      {!site.building && (
        <div className="figures">
          <p>
            <strong>{mw(now.peak_mw)}</strong>
            <span>
              most it pulls from the grid on a typical {now.peak_month} day, with {with_}
            </span>
          </p>
          <p>
            <strong>{count(now.bought_mwh)}&nbsp;MWh</strong>
            <span>
              bought from the grid each year{now.cost !== null && `, about ${money(now.cost)} at 2025 prices`}
            </span>
          </p>
        </div>
      )}
      <p>
        It runs at about {mw(energy.mw)} in its busy hours
        {mw(energy.mw) !== mw(energy.need_mw) && ` and climbs to ${mw(energy.need_mw)} in the hottest ones`}.{" "}
        {site.wants
          ? "The service they ask for carries that."
          : `Asking the utility for ${mw(site.mw)} leaves room for motors starting up.`}
        {!site.building && ` Over a whole year, quiet hours included, it averages about ${mw(energy.used_mwh / 8760)}.`}
      </p>
      {!site.building && now.own_share > 0 && (
        <p>
          The roof covers {now.own_share}% of what the plant uses
          {saves > 20_000 ? `, worth ${money(saves)} a year at most` : ""}. A week of clouds still happens, so it
          doesn't lower what to ask for.
        </p>
      )}
      <h3>Where it goes on a busy {MONTHS[moment.month]} day</h3>
      <ul className="bars focus" onPointerLeave={() => onFocus(null)}>
        {average.map((s) => (
          <li
            key={s.id}
            tabIndex={0}
            onPointerEnter={() => onFocus(s.id)}
            onFocus={() => onFocus(s.id)}
            onBlur={() => onFocus(null)}
          >
            <span>{s.name}</span>
            <span>{mw(s.mw)}</span>
            <i>
              <b style={{ width: `${(s.mw / average[0].mw) * 100}%` }} />
            </i>
          </li>
        ))}
      </ul>
      <small>
        <span className="offpaper">Point at a line to light it up in the blueprint. </span>These are planning estimates,
        not a quote. {site.why_mw}
      </small>
    </section>
  );
}

// What the power itself is made from. It is the mix of a whole region, because it all flows together on the way
export function Mix({ mix }: { mix: Site["mix"] }) {
  return (
    <section className="card mix">
      <h2>What the grid here runs on</h2>
      <p>
        This is what power plants in {mix.place} made electricity from in {mix.year}. It all flows together on the way,
        so nobody can say which plant feeds this address.
      </p>
      <ul className="bars">
        {mix.made.map((m) => (
          <li key={m.name}>
            <span>{m.name}</span>
            <span>{percent(m.share)}</span>
            <i>
              <b style={{ width: `${m.share * 100}%` }} />
            </i>
          </li>
        ))}
      </ul>
      <small>EPA eGRID, {mix.year}, the newest year it has</small>
    </section>
  );
}

// The same report as plain text, for an email
export function asText(s: Site, m: Moment, top: string[], end: string) {
  const now = s.energy.cases[caseOf(m)],
    on = switchedOn(m);
  const lines = [
    ...top,
    `${on ? `With ${on} and ${part(now.share)} running, the` : "The"} grid peak on a typical ${now.peak_month} day is ${mw(now.peak_mw)}, and a year of ordinary hours takes ${count(now.bought_mwh)} MWh (estimate)`,
    `Power plants in ${s.mix.place} made theirs in ${s.mix.year} from ${s.mix.made.map((r) => `${r.name.toLowerCase()} ${percent(r.share)}`).join(", ")}`,
    "",
    "Who to call",
    ...callText(s.call),
  ];
  for (const g of [s.record, ...s.groups].filter((g) => !!g))
    lines.push(
      "",
      g.title,
      ...g.rows.map(
        (r) => `${r.label}: ${r.value}${r.detail ? `. ${r.detail}` : ""}${r.source ? ` [${r.source}]` : ""}`,
      ),
    );
  lines.push("", "Not covered", ...s.gaps.map((g) => `${g.what}: ${g.text}`), "", end);
  return lines.join("\n");
}

// How sure the amps of a building are, as the words before them
export const IT = {
  typed: "It has",
  noted: "By your notes it has",
  share: "An even share gives it",
  permit: "A city permit gives it",
  part: "A city permit gives it at least",
  listing: "Its listing gives it",
  contract: "Its power contract gives it",
  least: "Its power deal gives it at least",
  meter: "Its meter points to",
  size: "It likely has",
};

// What it has, and how sure that is
export function holds({ amps, volts, known, main, by, paper }: Service, wants: string | null = null) {
  const all = ampsAt(amps, volts, wants, known || main ? "" : paper);
  if (known) return `Has ${all}`;
  if (main) return `Gets ${all} as an even share`;
  if (by === "noted") return `Has ${all}, going by a note${paper}`;
  if (by === "permit") return `Has ${all}, going by a city permit${paper}`;
  if (by === "part") return `Likely has ${all} or more, going by a city permit${paper}`;
  if (by === "listing") return `Has ${all}, going by its listing${paper}`;
  if (by === "contract") return `Has ${all}, going by its power contract${paper}`;
  if (by === "least") return `Likely has ${all} or more, going by its power deal${paper}`;
  return by === "meter" ? `Likely has ${all}, going by its meter` : `Likely has ${all}`;
}

// Amps out of a pasted listing whose building isn't found yet. They go to the next one that gets opened
export type Heard = Pick<Fit, "amps" | "volts" | "whose"> & { sqft: number | null };
const heardSays = ({ amps, volts }: Heard) =>
  tight(`The listing says ${count(amps!)} amps at ${count(volts ?? 480)} volts`);
export function Waiting({ heard, onHeard }: { heard: Heard | null; onHeard: (h: null) => void }) {
  if (!heard) return null;
  return (
    <p className="fine">
      {heardSays(heard)}. The next building you open gets those.{" "}
      <button type="button" className="link" onClick={() => onHeard(null)}>
        Forget them
      </button>
    </p>
  );
}

// What is switched on under the blueprint, as words to go on with
export const switchedOn = ({ solar, battery, bigger }: Moment) =>
  [
    bigger && "a new service",
    solar && battery ? "the roof and a battery" : solar ? "roof solar" : battery && "a battery",
  ]
    .filter(Boolean)
    .join(solar && battery ? ", " : " and ");

export const part = (share: number) => ({ All: "all of it", None: "none of it" })[percent(share)] ?? percent(share);

// Said wherever a robot warehouse gets an answer, because no two of them are alike
export const robots = (kind: string) =>
  ({
    warehouse:
      "This is planned for robots on one level. Six real robot warehouses set the number, so ask the robot supplier for theirs.",
    fulfillment:
      "This is planned for robots on several levels, from the meters of nine real ones. They run from about half of it to two and a half times as much, so ask the robot supplier for theirs.",
  })[kind];

const ofIt = (share: number) => percent(share) + (isAll(share) || share < 0.005 ? " of it" : "");

// What the building runs on its own, and striped, what a roof of solar and a battery could add. `now` is how far it
// gets with the switches under the blueprint as they stand, so the bar fills along with the floor, and `on` names them
export function Reach({
  service: { share, helped },
  now = share,
  on = "",
}: {
  service: Service;
  now?: number;
  on?: string;
}) {
  const more = helped > share + 0.005,
    added = Math.max(0, now - share),
    bigger = on.startsWith("a new service");
  const says =
    added > 0.005
      ? `${ofIt(share)} on the service it has, and ${isAll(now) ? "all of it" : `${percent(added)} more`} with ${on}`
      : `${more ? "" : `${ofIt(share)} on the service it has, and `}${ofIt(helped)} with roof solar and a battery`;
  return (
    <div className="reach" role="img" aria-label={says}>
      <i>
        <b style={{ width: `${share * 100}%` }} />
        {added > 0 && <b className={bigger ? "new" : "sun"} style={{ width: `${added * 100}%` }} />}
        {more && <b className="more" style={{ width: `${Math.max(0, helped - share - added) * 100}%` }} />}
      </i>
      {(more || added > 0.005) && <small>{says}</small>}
    </div>
  );
}

// The kinds of automation to pick from, wherever that is asked
type KindsProps = { id: string; facts: Start; kind: string; onKind: (kind: string) => void };
export function Kinds({ id, facts, kind, onKind }: KindsProps) {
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

// The month a client has to open, wherever that is asked
export function By({ by, onBy }: { by: string | null; onBy: (by: string | null) => void }) {
  const id = useId();
  return (
    <div className="ask">
      <label htmlFor={id}>Must be running by</label>
      <select id={id} value={by ?? ""} onChange={(e) => onBy(e.target.value || null)}>
        <option value="">No date</option>
        {quarters(by).map((q) => (
          <option key={q} value={q}>
            {spell(q)}
          </option>
        ))}
      </select>
    </div>
  );
}

// One box for a number someone types, wherever it is asked. What it can't take stays in the box, with the reason under it
// `read` finds the answer in what they typed, if there is one, and `onClear` is for a box that may stay empty
type BoxProps<T> = {
  label: string;
  value: T | null;
  says: (value: T) => string;
  read: (text: string) => T | null;
  needs: string; // what to type instead
  more?: string; // what there is to say about the number
  long?: boolean; // room for words like "2,000 amps at 208 volts"
  onSet: (value: T) => void;
  onClear?: () => void;
};
function Box<T>({ label, value, says, read, needs, more, long, onSet, onClear }: BoxProps<T>) {
  const now = value ? says(value) : "",
    id = useId();
  const [text, setText] = useState(now);
  const [wrong, setWrong] = useState(false);
  useEffect(() => (setText(now), setWrong(false)), [now]);
  const set = () => {
    if (onClear && !text.trim()) return (setWrong(false), value !== null && onClear());
    if (text === now) return setWrong(false);
    const got = read(text);
    setWrong(got === null);
    if (got === null) return;
    setText(says(got));
    if (got !== value) onSet(got);
  };
  return (
    <div className={long ? "ask long" : "ask"}>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        inputMode={long ? "text" : "numeric"}
        value={text}
        placeholder={onClear && "Not said"}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && set()}
        onBlur={set}
        onFocus={(e) => e.target.select()}
      />
      {wrong ? (
        <small className="lost" role="alert">
          {needs}
        </small>
      ) : (
        more && <small>{more}</small>
      )}
    </div>
  );
}

type SqftProps = Pick<BoxProps<number>, "label" | "onSet" | "onClear"> & {
  sqft: number | null;
  least: number;
  most: number;
};
export function Sqft({ sqft, least, most, ...box }: SqftProps) {
  const read = (text: string) => {
    const n = Math.round(typed(text));
    return n >= least && n <= most ? n : null;
  };
  const needs = `Type a number of square feet, from ${count(least)} to ${count(most)}.`;
  return <Box {...box} value={sqft} says={count} read={read} needs={needs} />;
}

// The service a client asks for. Without one, what the floor takes goes by the automation and its size
type WantsProps = { wants: string | null; onWants: (wants: string | null) => void };
export function Wants({ wants, onWants }: WantsProps) {
  const amps = wants ? ampsIn(wants) : 0,
    same = wants && (inFull(wants) === wants ? `the same as ${count(amps)} amps at 480 volts` : "at 480 volts");
  return (
    <Box
      long
      label="Power they ask for"
      value={wants}
      says={(words) => words}
      read={asService}
      needs="Type amps, like 4,000 amps or 2,000 amps at 208 volts. MW and kVA work too."
      more={wants ? tight(`That is ${same}, and carries ${mw(carries(amps))} around the clock.`) : undefined}
      onSet={onWants}
      onClear={() => onWants(null)}
    />
  );
}
