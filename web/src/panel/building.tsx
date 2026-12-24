import { useEffect, useId, useState } from "react";
import * as api from "../api";
import type { Easier, Fit, Service, Site, Start } from "../api";
import { count, mw, percent, tight } from "../format";
import type { Moment } from "../three/blueprint";
import { Acts, asText, Call, Facts, From, Gaps, Power, Reach, Sources } from "./parts";

type Props = {
  site: Site;
  facts: Start;
  moment: Moment;
  kept: boolean;
  saving: boolean;
  backTo: string;
  onBack: () => void;
  onKeep: () => void;
  onFocus: (system: string | null) => void;
  onMoment: (m: Moment | ((m: Moment) => Moment)) => void;
  onFit: (f: Fit) => void;
  onOpen: (at: { lon: number; lat: number }) => void;
  onPrint: () => void;
};

// One real building: how much of its floor could run, what would power the rest, and who can say for sure.
export function BuildingReport({
  site,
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
  onPrint,
}: Props) {
  const service = site.service!,
    building = site.building!,
    kind = useId();
  const fit: Fit = {
    kind: site.kind,
    amps: service.known ? service.amps : null,
    volts: service.volts === 480 ? null : service.volts,
    space: building.space,
  };
  const helped = moment.solar && moment.battery;
  return (
    <article className="site">
      <button className="text back" onClick={onBack}>
        {backTo}
      </button>
      <h1 className="title">{site.name}</h1>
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
          <select id={kind} value={site.kind} onChange={(e) => onFit({ ...fit, kind: e.target.value })}>
            {facts.plants.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
        <Space whole={building.sqft} fit={fit} onFit={onFit} />
        <h2>
          How much of {building.space ? "that space" : "the floor"} its power can run
          <strong>{service.says}</strong>
        </h2>
        <Reach service={service} />
        {service.ifs.length > 0 && (
          <p className="unsure">
            This rests on a guess of its amps. Half as many would run {part(service.ifs[0].share)}, and twice as many{" "}
            {part(service.ifs[1].share)}.
          </p>
        )}
        <p>{tight(site.answer.why)}</p>
        <Amps service={service} fit={fit} onFit={onFit} />
      </section>

      {site.fixes!.length > 0 && (
        <section className="card">
          <h2>What would power the rest</h2>
          <dl>
            {site.fixes!.map((f, i) => (
              <div className="fact" key={f.what}>
                <dt>{f.what}</dt>
                <dd>{percent(f.share)}</dd>
                <p>{tight(f.text)}</p>
                {i === 0 && f.share > service.share + 0.005 && (
                  <button
                    className="text"
                    onClick={() => onMoment((m) => ({ ...m, solar: !helped, battery: !helped }))}
                  >
                    {helped ? "Take them off the blueprint" : "Show it on the blueprint"}
                  </button>
                )}
              </div>
            ))}
          </dl>
        </section>
      )}

      <section className="card">
        <h2>What else it could run</h2>
        <p>With the amps {building.space ? "that space" : "the whole floor"} would need for each.</p>
        <ul className="bars pickable">
          {site.others!.map((o) => (
            <li key={o.id}>
              <button aria-pressed={o.id === site.kind} onClick={() => onFit({ ...fit, kind: o.id })}>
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

      {service.short_amps > 0 && <Nearby site={site} onOpen={onOpen} />}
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
                : [
                    `An estimate. The building's real amps aren't public, so this starts from what is usual for its size. Half as many would run ${part(service.ifs[0].share)}, and twice as many ${part(service.ifs[1].share)}.`,
                  ]),
              `How much of the floor its power can run: ${service.says}. ${site.answer.why}`,
              ...site.fixes!.map((f) => `${f.what}: ${percent(f.share)}. ${f.text}`),
            ],
            "Made with Pop Rocks from public building and grid data. Estimates, not an engineer's load study.",
          )
        }
      />
    </article>
  );
}

// When this one falls short: buildings about its size, a short drive away, where the grid has more to give
function Nearby({ site, onOpen }: { site: Site; onOpen: Props["onOpen"] }) {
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
  if (!found.length) return null;
  return (
    <section className="card">
      <h2>Easier to power nearby</h2>
      <p>
        These are about this size and within 15 miles, and the grid beside them looks readier to bring the {mw(site.mw)}{" "}
        the whole floor would need. Pop Rocks can't tell which ones are for lease or sale.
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
                {count(b.sqft)} sq ft in {b.place}. {tight(b.why)}
              </small>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

// A tenant may only want one end of it. Empty means the whole building
function Space({ whole, fit, onFit }: { whole: number; fit: Fit; onFit: (f: Fit) => void }) {
  const now = count(fit.space ?? whole);
  const [text, setText] = useState(now);
  const id = useId();
  useEffect(() => setText(now), [now]);
  const set = () => {
    const sqft = Math.round(Number(text.replaceAll(",", "")));
    if (!(sqft >= 5000)) return setText(now);
    const space = sqft >= whole ? null : sqft;
    if (space === fit.space) return setText(now);
    onFit({ ...fit, space, amps: null }); // amps typed for one space say nothing about another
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

// The one number no public map has. It starts at what is usual, and anyone who knows better types it in
function Amps({ service, fit, onFit }: { service: Service; fit: Fit; onFit: (f: Fit) => void }) {
  const [text, setText] = useState(String(service.amps));
  const [wrong, setWrong] = useState(false);
  const id = useId();
  useEffect(() => (setText(String(service.amps)), setWrong(false)), [service.amps]);
  const set = () => {
    const amps = Number(text.replaceAll(",", ""));
    if (!(amps >= 50 && amps <= 100_000)) return setWrong(true);
    setWrong(false);
    if (amps !== service.amps) onFit({ ...fit, amps });
  };
  return (
    <form className="amps" onSubmit={(e) => (e.preventDefault(), set())}>
      <label htmlFor={id}>Its electrical service</label>
      <span>
        <input
          id={id}
          type="text"
          inputMode="numeric"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onBlur={set}
          onFocus={(e) => e.target.select()}
        />
        amps at
        <select
          aria-label="Volts"
          value={service.volts}
          onChange={(e) => onFit({ ...fit, volts: Number(e.target.value) === 480 ? null : Number(e.target.value) })}
        >
          {[...new Set([208, 240, 480, 600, 4160, 12470, service.volts])].map((v) => (
            <option key={v} value={v}>
              {count(v)}
            </option>
          ))}
        </select>
        volts
      </span>
      {wrong && (
        <small className="lost" role="alert">
          Type a number of amps from 50 to 100,000.
        </small>
      )}
      {service.known ? (
        service.amps !== service.usual && (
          <button type="button" className="text" onClick={() => onFit({ ...fit, amps: null })}>
            Go back to what is usual, {count(service.usual)} amps
          </button>
        )
      ) : (
        <small>
          {service.plant
            ? "Likely low, because factories are often wired for several times what a warehouse gets. No public record says how much, so type the number off the main switchgear when you have it."
            : "No public record lists this. The number is on the main switchgear, so type the real one when you have it."}
        </small>
      )}
    </form>
  );
}
