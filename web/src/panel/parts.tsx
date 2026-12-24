import { useState } from "react";
import type { Row, Service, Site } from "../api";
import { count, MONTHS, money, mw, percent, tight } from "../format";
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
            {row.source && rows[i + 1]?.source !== row.source && <small>{row.source}</small>}
          </div>
        ))}
      </dl>
    </section>
  );
}

export function Call({ call }: { call: Site["call"] }) {
  return (
    <section className="card">
      <h2>Who to call next</h2>
      <p>
        {call.utility ? (
          <>
            {call.sure ? "The utility is " : "The utility is most likely "}
            <strong>{call.utility}</strong>. Ask for the {call.desk}.
            {call.others.length > 0 && ` If it isn't theirs, try ${call.others.join(" or ")}.`}
          </>
        ) : (
          "No utility is mapped here. The state's utility commission can say who serves it."
        )}
      </p>
      {call.ask.map((q) => (
        <blockquote key={q}>{tight(q)}</blockquote>
      ))}
    </section>
  );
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
      <button className="solid" onClick={onKeep} disabled={saving}>
        {kept ? "Remove from saved" : `Save this ${what}`}
      </button>
      <Copy text={text} />
    </div>
  );
}

export function Copy({ text }: { text: () => string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(text());
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };
  return (
    <button className="line" onClick={copy}>
      {copied ? "Copied" : "Copy as text"}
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
            <strong>{count(now.bought_mwh)}\u00a0MWh</strong>
            <span>
              bought from the grid each year{now.cost !== null && `, about ${money(now.cost)} at 2025 prices`}
            </span>
          </p>
        </div>
      )}
      <p>
        It runs at about {mw(energy.mw)} and climbs to {mw(energy.need_mw)} in the hottest hours. Asking the utility for{" "}
        {mw(site.mw)} leaves room for motors starting up.
      </p>
      {!site.building && now.own_share > 0 && (
        <p>
          The roof covers {now.own_share}% of what the plant uses
          {saves > 20_000 ? `, worth ${money(saves)} a year at most` : ""}. A week of clouds still happens, so it
          doesn't lower what to ask for.
        </p>
      )}
      <h3>Where it goes, on average in {MONTHS[moment.month]}</h3>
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
        Point at a line to light it up in the blueprint. These are planning estimates, not a quote. {site.why_mw}
      </small>
    </section>
  );
}

// The same report as plain text, for an email
export function asText(s: Site, m: Moment, top: string[], end: string) {
  const now = s.energy.cases[caseOf(m)];
  const lines = [
    ...top,
    `Grid peak on a typical ${now.peak_month} day ${mw(now.peak_mw)}, ${count(now.bought_mwh)} MWh a year (estimate)`,
    "",
    "Who to call",
    `${s.call.utility ?? "No utility mapped"}, ${s.call.desk}`,
    ...s.call.ask,
  ];
  for (const g of s.groups)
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

// The floor as one bar: what runs now, what a roof and a battery would add, and what is left dark
// Said wherever a robot warehouse gets an answer, because that load is the softest of them
export const ROBOTS =
  "This load is planned from busy ordinary distribution centers, because nobody publishes robot warehouses apart. Ask the robot supplier for theirs.";

// What the building runs on its own, and striped, what a roof of solar and a battery could add. `now` is how far it
// gets with the switches under the blueprint as they stand, so the bar fills along with the floor
export function Reach({
  service: { share, helped },
  now = share,
  bigger,
}: {
  service: Service;
  now?: number;
  bigger?: boolean;
}) {
  const more = helped > share + 0.005,
    added = Math.max(0, now - share);
  return (
    <div
      className="reach"
      role="img"
      aria-label={`${percent(share)} on its own, ${percent(helped)} with roof solar and a battery`}
    >
      <i>
        <b style={{ width: `${share * 100}%` }} />
        {added > 0 && <b className={bigger ? "new" : "sun"} style={{ width: `${added * 100}%` }} />}
        {more && <b className="more" style={{ width: `${Math.max(0, helped - share - added) * 100}%` }} />}
      </i>
      {(more || added > 0.005) && (
        <small>
          {added > 0.005
            ? `${percent(share)} on its own service, and the rest from what is switched on under the blueprint`
            : `${percent(helped)} with roof solar and a battery`}
        </small>
      )}
    </div>
  );
}

// "4,000 amps", "4000A" and "120,000 sq ft" are all just numbers
export const typed = (text: string) =>
  Number(text.replaceAll(",", "").replace(/\s*(a|amps?|sf|sq\.? ?ft\.?)$/i, "") || NaN);
