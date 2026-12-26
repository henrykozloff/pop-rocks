import { Fragment, useEffect, useId, useRef, useState } from "react";
import * as api from "../api";
import type { Day, Easier, Fit, Fix, Read, Service, Site, Start } from "../api";
import { ampsAt, count, isAll, leastAmps, MOST_AMPS, mw, percent, plated, spell, tight, VOLTS } from "../format";
import { caseOf, type Moment } from "../three/blueprint";
import {
  robots,
  Acts,
  By,
  asText,
  Call,
  Facts,
  From,
  Gaps,
  Mix,
  Kinds,
  Note,
  part,
  Power,
  Reach,
  Sources,
  Sqft,
  switchedOn,
  Wants,
} from "./parts";
import { MapCredit } from "./credits";

// The last line of anything that leaves the app, on paper or as text
export const MADE = "Made with Pop Rocks from public building and grid data. Estimates, not an engineer's load study.",
  MAP = "Map data © OpenStreetMap contributors, Overture Maps Foundation";

type Props = {
  site: Site;
  suite: string | null;
  asked: Fit; // the newest question, which may still be loading
  read: Read | null; // what a pasted listing says of its amps
  facts: Start;
  moment: Moment;
  kept: boolean;
  saving: boolean;
  backTo: string;
  onBack: () => void;
  onKeep: () => void;
  note: string;
  noteOf: number | null; // which saved building that is about
  onNote: (words: string) => Promise<boolean>;
  onFocus: (system: string | null) => void;
  onMoment: (m: Moment | ((m: Moment) => Moment)) => void;
  onFit: (change: Partial<Fit>) => void;
  onJot: (on: boolean) => void; // what the whole building has, for every search from now on
  onOpen: (at: { lon: number; lat: number }) => void;
  onFind: () => void;
  onOwner: (id: number) => void;
  onPrint: () => void;
  onPicture: (words: string[]) => void;
};

// One real building: how much of its floor could run, what would power the rest, and who can say for sure.
export function BuildingReport({
  site,
  suite,
  asked,
  read,
  facts,
  moment,
  kept,
  saving,
  backTo,
  onBack,
  onKeep,
  note,
  noteOf,
  onNote,
  onFocus,
  onMoment,
  onFit,
  onJot,
  onOpen,
  onFind,
  onOwner,
  onPrint,
  onPicture,
}: Props) {
  const service = site.service!,
    building = site.building!,
    kind = useId();
  // The amps a client asked for belong to one kind of automation, so they come back with it after a look at others
  const theirs = useRef(asked);
  if (asked.wants || asked.kind === theirs.current.kind) theirs.current = asked;
  const helped = moment.solar && moment.battery,
    on = switchedOn(moment),
    now = site.energy.cases[caseOf(moment)].share, // follows the switches under the blueprint, like the lit floor
    title = [site.name, suite].filter(Boolean).join(", ");
  // What the picture says in its corner. It goes to people who never see this page, so a tenant's part is named as one
  const whole = service.main,
    firm = whole?.known || ["noted", "permit", "listing", "contract"].includes(service.by),
    evenly = whole ? `, an even share of the building's ${firm ? "" : "likely "}${count(whole.amps)}` : "";
  const caption = () => [
    title,
    `${percent(now)} of ${building.space ? `${count(building.space)} of its` : "its"} ${count(building.sqft)} square feet has the power for ${facts.plants.find((p) => p.id === site.kind)!.one}`,
    `On ${count(service.amps)} amps at ${service.volts} volts${service.known ? "" : evenly}${whole && service.by === "size" ? "" : from(service)}${on && `, with ${on}`}`,
    ...(site.day ? [site.day.says] : []),
    MADE,
    MAP,
  ];
  return (
    <article className="site">
      <button className="text back" onClick={onBack}>
        {backTo}
      </button>
      <h1 className="title">{title}</h1>
      <p className="lead">
        {building.name && `${building.name}. `}
        {count(building.sqft)} square feet{building.use && `, marked ${building.use.toLowerCase()}`}, in {site.place}.{" "}
        <From site={site} />
        <span className="offpaper">
          .{" "}
          <button className="link" onClick={onPrint}>
            Print this page
          </button>{" "}
          or{" "}
          <button className="link" onClick={() => onPicture(caption())}>
            save the picture
          </button>
          .
        </span>
      </p>

      <img className="paper" alt="" />

      <section className={`card answer ${site.answer.level}`}>
        <div className="ask">
          <label htmlFor={kind}>Automation</label>
          <Kinds id={kind} facts={facts} kind={asked.kind} onKind={(kind) => onFit({ kind })} />
        </div>
        <Space whole={building.sqft} space={building.space} service={service} asked={asked} onFit={onFit} />
        <Wants wants={asked.wants} onWants={(wants) => onFit({ wants })} />
        <By by={asked.by} onBy={(by) => onFit({ by })} />
        <h2>
          How much of {building.space ? "that space" : "the floor"}{" "}
          {on ? `it could run with ${on}` : "its power can run"}
          <strong>{percent(now)}</strong>
        </h2>
        <Reach service={service} now={now} on={on} />
        {site.day && (
          <p className="then">
            {site.day.says} {site.day.ask}
          </p>
        )}
        {service.by !== "typed" && <p className="unsure">{unsure(service)}</p>}
        <p>{tight(isAll(now) ? site.answer.why.replace(/ Whatever it can't reach.*/, "") : site.answer.why)}</p>
        {!site.wants && robots(site.kind) && <p>{robots(site.kind)}</p>}
        <Amps service={service} asked={asked} read={read} onFit={onFit} onJot={onJot} />
      </section>
      {site.record && <Facts {...site.record} />}

      {site.fixes!.length > 0 && (
        <section className="card">
          <h2>What would power the rest</h2>
          <dl>
            {site.fixes!.map((f) => {
              const roof = f.id === "roof",
                on = roof ? helped : moment.bigger;
              return (
                <div className="fact" key={f.what}>
                  <dt>{f.what}</dt>
                  <dd>{percent(f.share)}</dd>
                  <p>{tight(f.text)}</p>
                  {f.id !== "lease" && f.share > service.share + 0.005 && (
                    <button
                      className="text"
                      onClick={() =>
                        onMoment((m) => (roof ? { ...m, solar: !on, battery: !on } : { ...m, bigger: !on }))
                      }
                    >
                      {on ? `Take ${roof ? "them" : "it"} off the blueprint` : "Show it on the blueprint"}
                    </button>
                  )}
                </div>
              );
            })}
          </dl>
        </section>
      )}
      {site.fixes!.length > 0 && <Waits fixes={site.fixes!} day={site.day} />}

      {service.like.length > 1 && <Alike service={service} whole={!!building.space} />}

      <section className="card">
        <h2>What else it could run</h2>
        <p>
          With the amps {building.space ? "that space" : "the whole floor"} would need for each.
          {site.wants &&
            tight(
              ` The ${site.wants} your client asks for only count for the one picked here, and the others go by an estimate.`,
            )}
        </p>
        <ul className="bars pickable">
          {site.others!.map((o) => (
            <li key={o.id}>
              <button
                aria-pressed={o.id === site.kind}
                onClick={() =>
                  o.id !== site.kind &&
                  onFit({ kind: o.id, wants: o.id === theirs.current.kind ? theirs.current.wants : null })
                }
              >
                <span>
                  {o.name} <small>{ampsAt(rounded(o.amps, service.amps), service.volts, site.wants)}</small>
                </span>
                <span>{percent(o.share)}</span>
                {!isAll(o.share) && (
                  <i>
                    <b style={{ width: `${o.share * 100}%` }} />
                  </i>
                )}
              </button>
            </li>
          ))}
        </ul>
      </section>

      {service.short_amps > 0 && <Nearby site={site} onOpen={onOpen} onFind={onFind} />}
      <Call call={site.call} onOwner={onOwner} />
      {kept && (
        <div className="under offpaper">
          <Note key={noteOf} words={note} about={title} onKeep={onNote} />
        </div>
      )}
      <Power site={site} moment={moment} onFocus={onFocus} />
      <Mix mix={site.mix} />
      {site.groups.map((g) => (
        <Facts key={g.title} title={g.title} rows={g.rows} />
      ))}
      <Gaps gaps={site.gaps} />
      <Sources sources={site.sources} />
      <MapCredit />
      <p className="onpaper">{MADE}</p>
      <Acts
        kept={kept}
        saving={saving}
        what="building"
        onKeep={onKeep}
        text={() =>
          asText(
            site,
            moment,
            [
              [site.name, suite, site.place].filter(Boolean).join(", "),
              `https://www.google.com/maps/@${site.lat},${site.lon},900m/data=!3m1!1e3`,
              `${building.space ? `${count(building.space)} of its ` : ""}${count(building.sqft)} square feet, checked for ${site.kind_name.toLowerCase()}`,
              "",
              ...(service.by === "typed" ? [] : [unsure(service)]),
              `How much of the floor its power can run: ${service.says}. ${site.answer.why}`,
              ...(site.day ? [`${site.day.says} ${site.day.ask}`.trim()] : []),
              ...(!site.wants && robots(site.kind) ? [robots(site.kind)!] : []),
              ...site.fixes!.map(
                (f) =>
                  `${f.what}: ${percent(f.share)}. ${f.text}${f.wait ? ` How long: ${f.wait.says}. ${f.wait.text}` : ""}`,
              ),
            ],
            MADE,
          )
        }
      />
    </article>
  );
}

// How long each way to more power has taken others, on one line of years
const YEARS = 5;
const at = (months: number) => `${(100 * months) / 12 / YEARS}%`;
const MAKES = { yes: "Likely in time", maybe: "Could go either way", no: "Likely too late" };
function Waits({ fixes, day }: { fixes: Fix[]; day?: Day | null }) {
  return (
    <section className="card">
      <h2>How long that takes</h2>
      <p>
        What others have published. Nobody publishes it for one building, so ask the utility for a date.
        {day &&
          ` The dark line is ${spell(day.by)}, counted from asking today. These are averages, so it is only called likely with half as much time again. Installing the machines comes after.`}
      </p>
      <ul className="waits">
        <li className="years" aria-hidden="true">
          {Array.from({ length: YEARS + 1 }, (_, i) => (
            <span key={i} style={{ left: at(12 * i) }}>
              {["Today", "1 year"][i] ?? i}
            </span>
          ))}
        </li>
        {fixes.map(
          ({ id, what, wait }) =>
            wait && (
              <li key={id}>
                <span>{what}</span>
                <span>{wait.says}</span>
                {wait.months && (
                  <i>
                    <b style={{ left: at(wait.months[0]), width: at(wait.months[1] - wait.months[0]) }} />
                    {day && <u style={{ left: at(Math.min(day.months, 12 * YEARS)) }} />}
                  </i>
                )}
                <small>
                  {wait.months && day?.ways[id] && (
                    <>
                      <span className={`level ${day.ways[id]}`}>{MAKES[day.ways[id]]}</span>.{" "}
                    </>
                  )}
                  {wait.text}
                  {wait.from.length > 0 && " From "}
                  {wait.from.map((f, i) => (
                    <span key={f.name}>
                      {i > 0 && " and "}
                      <a href={f.url} target="_blank" rel="noreferrer">
                        {f.name}
                      </a>
                    </span>
                  ))}
                  {wait.from.length > 0 && "."}
                </small>
              </li>
            ),
        )}
      </ul>
    </section>
  );
}

// What the listings of real buildings this size say, next to the guess. A broker checks a price the same way
function Alike({ service, whole }: { service: Service; whole: boolean }) {
  const { like, tested, plant } = service,
    what = plant ? "factories" : "warehouses",
    most = Math.max(...like.map((b) => b.amps));
  return (
    <section className="card">
      <h2>
        What {what} {whole ? "as big as the whole building" : "this size"} are listed with
      </h2>
      <p>
        Real listings that state their service, as amps at 480 volts. The guess came within half to twice the real
        number for {tested.good} of the {tested.of} {what} checked.
      </p>
      <ul className="bars">
        {like.map((b) => (
          <li key={b.url + b.address}>
            <a href={b.url} target="_blank" rel="noreferrer">
              {b.address}
            </a>
            <span>{count(b.amps)} amps</span>
            <i>
              <b style={{ width: `${(100 * b.amps) / most}%` }} />
            </i>
            <small>
              {count(b.sqft)} square feet in {b.place}
            </small>
          </li>
        ))}
      </ul>
    </section>
  );
}

// When this one falls short: buildings about its size, a short drive away, where the grid has more to give
function Nearby({ site, onOpen, onFind }: { site: Site } & Pick<Props, "onOpen" | "onFind">) {
  const [found, setFound] = useState<Easier[]>([]);
  useEffect(() => {
    let live = true;
    setFound([]);
    api.easier(site, site.kind).then(
      (f) => live && setFound(f),
      () => {},
    );
    return () => {
      live = false;
    };
  }, [site]);
  // The list of buildings has none that a need under 20,000 square feet would fill
  const find = site.sqft >= 20_000 && (
    <button className="text" onClick={onFind}>
      Find buildings near here for all {count(site.sqft)} square feet
    </button>
  );
  if (!found.length) return find && <section className="card">{find}</section>;
  const readier = found[0].readier;
  return (
    <section className="card">
      <h2>{readier ? "More room on the grid nearby" : "Closer to a substation nearby"}</h2>
      <p>
        These are about the size you need and within 15 miles, and{" "}
        {readier
          ? `the grid beside them looks readier to bring the ${mw(site.mw)} to ask the utility for`
          : "their substation is closer, which usually makes more power quicker to bring"}
        . On its usual service, each would run at least as much floor as this one. Pop Rocks can't tell which ones are
        for lease or sale.
      </p>
      <ul className="nearby">
        {found.map((b) => (
          <li key={`${b.lon},${b.lat}`}>
            <button onClick={() => onOpen(b)}>
              <span>{b.name}</span>
              <span>
                {b.mi.toFixed(1)} mi {b.way}
              </span>
              <small>
                {count(b.sqft)} sq ft in {b.place}, about {part(b.share)} on its own power. {tight(b.why)}
              </small>
            </button>
          </li>
        ))}
      </ul>
      {find}
    </section>
  );
}

// A tenant may only want one end of it. All of it means the whole building
type SpaceProps = { whole: number; space: number | null } & Pick<Props, "asked" | "onFit"> & { service: Service };
function Space({ whole, space: taken, service, asked: { whose }, onFit }: SpaceProps) {
  const set = (sqft: number) => {
    const space = sqft === whole ? null : sqft;
    if (space === taken) return;
    if (whose === "suite" && !taken) return onFit({ space }); // its amps are its own, whatever its size
    // What is known about the whole building stays true, and amps typed for one space say nothing about another
    const real = taken ? service.main?.known && service.main.amps : service.known && service.amps;
    onFit({ space, amps: space ? null : real || null, main: space ? real || null : null, whose });
  };
  return <Sqft label="Square feet to use" sqft={taken ?? whole} least={5000} most={whole} onSet={set} />;
}

// Where the amps on a saved picture come from
const FROM = {
  typed: "",
  noted: ", from a note",
  share: "",
  size: ", our guess from its size",
  permit: ", from a city permit",
  part: ", the least there is going by a city permit",
  listing: ", from its listing",
  contract: ", from its power contract",
  least: ", the least there is going by its power deal",
  meter: ", from what its meter shows",
};
const from = ({ by, known, paper }: Service) => `${FROM[by]}${known ? "" : paper}`;

// Amps the way people say them, but never on the other side of the amps there are
const rounded = (amps: number, has: number) => {
  const to = (step: number) => Math.max(1, Math.round(amps / step) * step),
    near = to(amps < 100 ? 1 : amps < 1000 ? 10 : 100);
  return near > has === amps > has ? near : to(10) > has === amps > has ? to(10) : Math.ceil(amps);
};

// How far off the answer could be, since real services run from about half the guess to twice it
export const unsure = ({ by, ifs: [half, twice] }: Service) => {
  if (by === "share") return "This rests on an even share of the building's amps. The lease can promise more or less.";
  if (by === "noted") return "This rests on the amps noted for it by hand.";
  if (by === "permit") return "This rests on a real number, the amps on a city permit.";
  if (by === "part")
    return "This rests on a city permit that may be for only a part of the building, so it could have more.";
  if (by === "listing") return "This rests on the amps its own listing gives.";
  if (by === "contract") return "This rests on a real number, the power its utility agreed to keep ready.";
  if (by === "least") return "This rests on the power someone agreed to bring here, so it could have more.";
  if (by === "meter")
    return "This rests on what its meter points to, a yearly total, and the real number may be a little lower or higher.";
  return isAll(half.share)
    ? "This rests on a guess of its amps, and even half as many would run all of it."
    : `This rests on a guess of its amps. Half as many would run ${part(half.share)}, and twice as many ${part(twice.share)}.`;
};

const CAME = {
  share: "an even share",
  noted: "the amps you noted",
  permit: "the city permit",
  part: "a city permit",
  listing: "its listing",
  contract: "its power contract",
  least: "its power deal",
  meter: "what its meter shows",
  size: "our guess",
};

// The one number no public map has. It starts at what is usual, and anyone who knows better types it in. Someone who
// takes part of a building has two of them: what the whole building has, and what their space gets of it
type AmpsProps = { service: Service } & Pick<Props, "asked" | "read" | "onFit" | "onJot">;
function Amps({ service, asked: { suite, whose }, read, onFit, onJot }: AmpsProps) {
  const { main, known, usual, usual_by, amps, volts, paper, noted } = service;
  // What they know about all of it. A suite's own amps, or a whole park's, say nothing certain about this building
  const whole = !whose && (main ? main.known && main.amps : known && amps),
    same = !!whole && noted?.amps === whole && noted.volts === volts;
  const jot = (on: boolean) => (box.current!.focus(), onJot(on)); // the button goes away
  const box = useRef<HTMLInputElement>(null);
  return (
    <div className="amps">
      {main && (
        <Typed
          label="The building's electrical service"
          amps={main.amps}
          known={main.known && !whose}
          volts={volts}
          onSet={(main) => onFit({ main, amps: null })}
        >
          amps
        </Typed>
      )}
      <Typed
        label={main ? "What your space gets of it" : "Its electrical service"}
        amps={amps}
        known={known && !whose}
        volts={volts}
        onSet={(amps) => onFit({ amps })}
        box={box}
      >
        amps at
        <select
          aria-label="Volts"
          value={volts}
          onChange={(e) => onFit({ volts: Number(e.target.value) === 480 ? null : Number(e.target.value) })}
        >
          {[...new Set([...VOLTS, volts])].map((v) => (
            <option key={v} value={v}>
              {count(v)}
            </option>
          ))}
        </select>
        volts
      </Typed>
      {known && amps !== usual && (
        <button type="button" className="text" onClick={() => (box.current!.focus(), onFit({ amps: null }))}>
          Go back to {main ? CAME.share : `${CAME[usual_by]}${paper}`}, {ampsAt(usual, volts, null, main ? "" : paper)}
        </button>
      )}
      {whole && !same && (
        <button type="button" className="text" onClick={() => jot(true)}>
          Remember {main ? `the building's ${count(whole)} amps` : "these amps"} in every search
        </button>
      )}
      {(service.by === "noted" || same) && (
        <button type="button" className="text" onClick={() => jot(false)}>
          Forget the amps you noted
        </button>
      )}
      {whose && (main ? main.known : known && !suite) && (
        <small className="offpaper">
          {whose === "suite"
            ? "Those may be the amps of only one suite."
            : "Those may be the amps of another building, or of more than this one."}{" "}
          If this building has them, press Return on that number.
        </small>
      )}
      {read && (read.quote || read.also.length > 0) && (
        <small>
          {read.quote && `Read from your listing: ${read.quote.replace(/\.$/, "")}. `}
          {read.also.length > 0 && "Use "}
          {read.also.map((n, i) => (
            <Fragment key={n}>
              {i > 0 && (i === read.also.length - 1 ? " or " : ", ")}
              <button
                type="button"
                className="link"
                onClick={() => onFit({ ...(main && !known ? { main: n, amps: null } : { amps: n }), whose })}
              >
                {count(n)} amps
              </button>
            </Fragment>
          ))}
          {read.also.length > 0 && " instead."}
        </small>
      )}
      {service.note && <small className={service.by === "noted" ? "offpaper" : ""}>{service.note}</small>}
    </div>
  );
}

type TypedProps = {
  label: string;
  amps: number;
  known: boolean;
  volts: number;
  onSet: (amps: number) => void;
  box?: React.Ref<HTMLInputElement>;
  children: React.ReactNode;
};
function Typed({ label, amps, known, volts, onSet, box, children }: TypedProps) {
  const now = String(Math.round(amps)),
    least = leastAmps(volts);
  const [text, setText] = useState(now);
  const [wrong, setWrong] = useState(false);
  const id = useId();
  const typing = useRef(false); // leaving the box only counts when somebody typed in it
  useEffect(() => (setText(now), setWrong(false), void (typing.current = false)), [now]);
  // Pressing Return on the guess says it is the real number. Only passing through the box doesn't
  const set = (sure: boolean) => {
    const amps = plated(text, volts);
    typing.current = false;
    if (!(amps >= least && amps <= MOST_AMPS)) return setWrong(text !== now);
    setWrong(false);
    if (String(amps) !== now || (sure && !known)) onSet(amps);
  };
  return (
    <form onSubmit={(e) => (e.preventDefault(), set(true))}>
      <label htmlFor={id}>{label}</label>
      <span>
        <input
          id={id}
          ref={box}
          type="text"
          inputMode="numeric"
          value={text}
          onChange={(e) => (setText(e.target.value), (typing.current = true))}
          onBlur={() => typing.current && set(false)}
          onFocus={(e) => e.target.select()}
        />
        {children}
      </span>
      {wrong && (
        <small className="lost" role="alert">
          Type a number of amps from {least} to {count(MOST_AMPS)}, or the kVA of its transformer, like 1,000 kVA.
        </small>
      )}
    </form>
  );
}
