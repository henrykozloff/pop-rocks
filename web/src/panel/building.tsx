import { useEffect, useId, useState } from "react";
import * as api from "../api";
import type { Easier, Fit, Fix, Service, Site, Start } from "../api";
import { count, mw, percent, tight } from "../format";
import { caseOf, type Moment } from "../three/blueprint";
import { ROBOTS, Acts, asText, Call, Facts, From, Gaps, Power, Reach, Sources, typed } from "./parts";

type Props = {
  site: Site;
  suite?: string;
  facts: Start;
  moment: Moment;
  kept: boolean;
  saving: boolean;
  backTo: string;
  onBack: () => void;
  onKeep: () => void;
  onFocus: (system: string | null) => void;
  onMoment: (m: Moment | ((m: Moment) => Moment)) => void;
  onFit: (change: Partial<Fit>) => void;
  onOpen: (at: { lon: number; lat: number }) => void;
  onFind: () => void;
  onPrint: () => void;
};

// One real building: how much of its floor could run, what would power the rest, and who can say for sure.
export function BuildingReport({
  site,
  suite,
  facts,
  moment,
  kept,
  saving,
  backTo,
  onBack,
  onKeep,
  onFocus,
  onMoment,
  onFit,
  onOpen,
  onFind,
  onPrint,
}: Props) {
  const service = site.service!,
    building = site.building!,
    kind = useId();
  const helped = moment.solar && moment.battery,
    now = site.energy.cases[caseOf(moment)].share; // follows the switches under the blueprint, like the lit floor
  return (
    <article className="site">
      <button className="text back" onClick={onBack}>
        {backTo}
      </button>
      <h1 className="title">
        {site.name}
        {suite && `, ${suite}`}
      </h1>
      <p className="lead">
        {building.name && `${building.name}. `}
        {count(building.sqft)} square feet{building.use && `, marked ${building.use.toLowerCase()}`}, in {site.place}.{" "}
        <From site={site} />
        <span className="offpaper">
          {" "}
          or{" "}
          <button className="link" onClick={onPrint}>
            print this page
          </button>
        </span>
      </p>

      <img className="paper" alt="" />

      <section className={`card answer ${site.answer.level}`}>
        <div className="ask">
          <label htmlFor={kind}>Automation</label>
          <select id={kind} value={site.kind} onChange={(e) => onFit({ kind: e.target.value })}>
            {facts.plants.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
        <Space whole={building.sqft} space={building.space} service={service} onFit={onFit} />
        <h2>
          How much of {building.space ? "that space" : "the floor"} its power can run
          <strong>{percent(now)}</strong>
        </h2>
        <Reach service={service} now={now} bigger={moment.bigger} />
        {service.ifs.length > 0 && <p className="unsure">{unsure(service)}</p>}
        <p>{tight(site.answer.why)}</p>
        {site.kind === "warehouse" && <p>{ROBOTS}</p>}
        <Amps service={service} onFit={onFit} />
      </section>

      {site.fixes!.length > 0 && (
        <section className="card">
          <h2>What would power the rest</h2>
          <dl>
            {site.fixes!.map((f, i) => {
              const roof = i === 0,
                on = roof ? helped : moment.bigger;
              return (
                <div className="fact" key={f.what}>
                  <dt>{f.what}</dt>
                  <dd>{percent(f.share)}</dd>
                  <p>{tight(f.text)}</p>
                  {(!roof || f.share > service.share + 0.005) && (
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
      {site.fixes!.length > 0 && <Waits fixes={site.fixes!} />}

      {service.like.length > 1 && <Alike service={service} whole={!!building.space} />}

      <section className="card">
        <h2>What else it could run</h2>
        <p>With the amps {building.space ? "that space" : "the whole floor"} would need for each.</p>
        <ul className="bars pickable">
          {site.others!.map((o) => (
            <li key={o.id}>
              <button aria-pressed={o.id === site.kind} onClick={() => onFit({ kind: o.id })}>
                <span>
                  {o.name}{" "}
                  <small>
                    {count(Math.round(o.amps / (o.amps < 1000 ? 10 : 100)) * (o.amps < 1000 ? 10 : 100))} amps
                  </small>
                </span>
                <span>{percent(o.share)}</span>
                {o.share <= 0.994 && (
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
      <Call call={site.call} />
      <Power site={site} moment={moment} onFocus={onFocus} />
      {site.groups.map((g) => (
        <Facts key={g.title} title={g.title} rows={g.rows} />
      ))}
      <Gaps gaps={site.gaps} />
      <Sources sources={site.sources} />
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
              `${site.name}, ${site.place}`,
              `https://www.google.com/maps/@${site.lat},${site.lon},900m/data=!3m1!1e3`,
              `${building.space ? `${count(building.space)} of its ` : ""}${count(building.sqft)} square feet, checked for ${site.kind_name.toLowerCase()}`,
              "",
              ...(service.known
                ? []
                : [`An estimate, because the building's real amps aren't public. ${unsure(service)}`]),
              `How much of the floor its power can run: ${service.says}. ${site.answer.why}`,
              ...(site.kind === "warehouse" ? [ROBOTS] : []),
              ...site.fixes!.map(
                (f) => `${f.what}: ${percent(f.share)}. ${f.text} Usually ${f.wait.says}. ${f.wait.text}`,
              ),
            ],
            "Made with Pop Rocks from public building and grid data. Estimates, not an engineer's load study.",
          )
        }
      />
    </article>
  );
}

// How long each way to more power has taken others, on one line of years
const YEARS = 5;
function Waits({ fixes }: { fixes: Fix[] }) {
  return (
    <section className="card">
      <h2>How long that takes</h2>
      <p>
        From asking for it to having it, as published by those who have done it. Nobody publishes it for one building.
      </p>
      <ul className="waits">
        {fixes.map(({ what, wait: { months, says, text, from } }) => (
          <li key={what}>
            <span>{what}</span>
            <span>{says}</span>
            <i>
              <b
                style={{
                  left: `${(100 * months[0]) / 12 / YEARS}%`,
                  width: `${(100 * (months[1] - months[0])) / 12 / YEARS}%`,
                }}
              />
            </i>
            <small>
              {text} From{" "}
              {from.map((f, i) => (
                <span key={f.name}>
                  {i > 0 && " and "}
                  <a href={f.url} target="_blank" rel="noreferrer">
                    {f.name}
                  </a>
                </span>
              ))}
              .
            </small>
          </li>
        ))}
        <li className="years" aria-hidden="true">
          {["Today", ...Array.from({ length: YEARS }, (_, i) => (i ? i + 1 : "1 year"))].map((y) => (
            <span key={y}>{y}</span>
          ))}
        </li>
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
  const find = (
    <button className="text" onClick={onFind}>
      Find buildings near here for all {count(site.sqft)} square feet
    </button>
  );
  if (!found.length) return <section className="card">{find}</section>;
  return (
    <section className="card">
      <h2>More room on the grid nearby</h2>
      <p>
        These are about this size and within 15 miles, and the grid beside them looks readier to bring the {mw(site.mw)}{" "}
        the whole floor would need. On its usual service, each would run at least as much of its floor. Pop Rocks can't
        tell which ones are for lease or sale.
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

// A tenant may only want one end of it. Empty means the whole building
type SpaceProps = { whole: number; space: number | null; service: Service; onFit: (change: Partial<Fit>) => void };
function Space({ whole, space: taken, service, onFit }: SpaceProps) {
  const now = count(taken ?? whole);
  const [text, setText] = useState(now);
  const id = useId();
  useEffect(() => setText(now), [now]);
  const set = () => {
    const sqft = Math.round(typed(text));
    if (!(sqft >= 5000)) return setText(now);
    const space = sqft >= whole ? null : sqft;
    if (space === taken) return setText(now);
    // What is known about the whole building stays true, and amps typed for one space say nothing about another
    const real = taken ? service.main?.known && service.main.amps : service.known && service.amps;
    onFit({ space, amps: space ? null : real || null, main: space ? real || null : null });
  };
  return (
    <form className="ask" onSubmit={(e) => (e.preventDefault(), set())}>
      <label htmlFor={id}>Square feet to use</label>
      <input
        id={id}
        type="text"
        inputMode="numeric"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onBlur={set}
        onFocus={(e) => e.target.select()}
      />
    </form>
  );
}

const part = (share: number) => ({ All: "all of it", None: "none of it" })[percent(share)] ?? percent(share);

// How far off the answer could be, since real services run from about half the guess to twice it
const unsure = ({ ifs: [half, twice] }: Service) =>
  half.share > 0.994
    ? "This rests on a guess of its amps, and even half as many would run all of it."
    : `This rests on a guess of its amps. Half as many would run ${part(half.share)}, and twice as many ${part(twice.share)}.`;

// The one number no public map has. It starts at what is usual, and anyone who knows better types it in. Someone who
// takes part of a building has two of them: what the whole building has, and what their space gets of it
function Amps({ service, onFit }: { service: Service; onFit: (change: Partial<Fit>) => void }) {
  const { main, known, usual, amps, volts } = service;
  return (
    <div className="amps">
      {main && (
        <Typed
          label="The building's electrical service"
          amps={main.amps}
          known={main.known}
          onSet={(main) => onFit({ main, amps: null })}
        >
          amps
        </Typed>
      )}
      <Typed
        label={main ? "What your space gets of it" : "Its electrical service"}
        amps={amps}
        known={known}
        onSet={(amps) => onFit({ amps })}
      >
        amps at
        <select
          aria-label="Volts"
          value={volts}
          onChange={(e) => onFit({ volts: Number(e.target.value) === 480 ? null : Number(e.target.value) })}
        >
          {[...new Set([208, 240, 480, 600, 4160, 12470, 13800, volts])].map((v) => (
            <option key={v} value={v}>
              {count(v)}
            </option>
          ))}
        </select>
        volts
      </Typed>
      {known && amps !== usual && (
        <button type="button" className="text" onClick={() => onFit({ amps: null })}>
          Go back to {main ? "an even share" : "what is usual"}, {count(usual)} amps
        </button>
      )}
      {!known && !main?.known && (
        <small>
          {service.plant
            ? "This is an average, and factories vary a lot. No public record lists the real number, but it's on the main switchgear, so type it when you have it."
            : "No public record lists this. The number is on the main switchgear, so type the real one when you have it."}
        </small>
      )}
    </div>
  );
}

type TypedProps = {
  label: string;
  amps: number;
  known: boolean;
  onSet: (amps: number) => void;
  children: React.ReactNode;
};
function Typed({ label, amps, known, onSet, children }: TypedProps) {
  const now = String(Math.round(amps));
  const [text, setText] = useState(now);
  const [wrong, setWrong] = useState(false);
  const id = useId();
  useEffect(() => (setText(now), setWrong(false)), [now]);
  // Pressing Return on the guess says it is the real number. Only passing through the box doesn't
  const set = (sure: boolean) => {
    const amps = Math.round(typed(text));
    if (!(amps >= 50 && amps <= 400_000)) return setWrong(text !== now);
    setWrong(false);
    if (String(amps) !== now || (sure && !known)) onSet(amps);
  };
  return (
    <form onSubmit={(e) => (e.preventDefault(), set(true))}>
      <label htmlFor={id}>{label}</label>
      <span>
        <input
          id={id}
          type="text"
          inputMode="numeric"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onBlur={() => set(false)}
          onFocus={(e) => e.target.select()}
        />
        {children}
      </span>
      {wrong && (
        <small className="lost" role="alert">
          Type a number of amps from 50 to 400,000.
        </small>
      )}
    </form>
  );
}
