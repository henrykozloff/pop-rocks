import { useState } from "react";
import type { Row, Site, Start } from "../api";
import { count, miles, money, MONTHS, mw, tight } from "../format";
import { caseOf, type Moment } from "../three/blueprint";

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
  onNear: () => void;
  onOpen: (id: number) => void;
};

// Everything about one site: the answer first, then the plant's power, the land, and who to call.
export function SiteReport({
  site,
  facts,
  moment,
  kept,
  saving,
  backTo,
  onBack,
  onKeep,
  onFocus,
  onNear,
  onOpen,
}: Props) {
  const { answer, call, closest } = site;
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(asText(site, facts, moment));
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };
  return (
    <article className="site">
      <button className="text back" onClick={onBack}>
        {backTo}
      </button>
      <h1 className="title">{site.name}</h1>
      <p className="lead">
        {site.county}
        <br />
        {/^[-\d.]+, /.test(site.name) ? "" : `${site.lat.toFixed(4)}, ${site.lon.toFixed(4)}. `}
        <a
          href={`https://www.google.com/maps/@${site.lat},${site.lon},2500m/data=!3m1!1e3`}
          target="_blank"
          rel="noreferrer"
        >
          See it from above
        </a>
      </p>

      <section className={`card answer ${answer.level}`}>
        <h2>
          Can the grid feed {mw(site.mw)} here?
          <strong>{answer.label}</strong>
        </h2>
        <p>{tight(answer.why)}</p>
        {answer.reach_mw > site.mw && (
          <p>
            Lines this size often serve up to about {answer.reach_mw}&nbsp;MW. Only the utility knows how much of that
            is free.
          </p>
        )}
        <small>
          {answer.basis === "utility"
            ? `From the utility's own number: ${answer.source}`
            : `Our estimate. ${answer.source}`}
        </small>
        {closest?.within && (
          <button className="solid small" onClick={onNear}>
            See the best sites within 60 miles
          </button>
        )}
        {closest && !closest.within && (
          <>
            <p>
              The closest site that could take it is {miles(closest.mi)} {closest.way}, {closest.name}.
            </p>
            <button className="solid small" onClick={() => onOpen(closest.id)}>
              Open that one
            </button>
          </>
        )}
      </section>

      <Power site={site} moment={moment} onFocus={onFocus} />

      <section className="card">
        <h2>How it scores</h2>
        <Gauge score={site.score} />
        <ul className="bars">
          {site.parts.map((p) => (
            <li key={p.id}>
              <span>{p.name}</span>
              <span>{p.value}</span>
              <i>
                <b style={{ width: `${p.value}%` }} />
              </i>
            </li>
          ))}
        </ul>
        <small>
          Power counts for 35 of the 100 points. The last line comes from a model trained on 2,400 real US factories: it
          is the share of the land around them that this spot beats.
        </small>
      </section>

      {site.groups.map((g) => (
        <section className="card" key={g.title}>
          <h2>{g.title}</h2>
          {g.title === "The grid here" && (
            <p>
              A substation is where a big line steps down for local use. More kilovolts (kV) means it can carry more.
            </p>
          )}
          <dl>
            {g.rows.map((r) => (
              <Fact key={r.label} row={r} />
            ))}
          </dl>
        </section>
      ))}

      <section className="card">
        <h2>Who to call next</h2>
        <p>
          {call.utility ? (
            <>
              {call.sure ? "" : "Most likely "}
              <strong>{call.utility}</strong>. Ask for the {call.desk}.
              {call.others.length > 0 && ` If it isn't theirs, try ${call.others.join(" or ")}.`}
            </>
          ) : (
            "No utility is mapped here. The state's utility commission can say who serves it."
          )}
        </p>
        {call.ask.map((q) => (
          <blockquote key={q}>{q}</blockquote>
        ))}
      </section>

      <section className="card">
        <h2>What Pop Rocks can't see</h2>
        <dl>
          {site.gaps.map((g) => (
            <div className="gap" key={g.what}>
              <dt>{g.what}</dt>
              <dd>{g.text}</dd>
            </div>
          ))}
        </dl>
      </section>

      <details className="sources">
        <summary>Where the numbers come from</summary>
        <ul>
          {site.sources.map((s) => (
            <li key={s.name}>
              <a href={s.url} target="_blank" rel="noreferrer">
                {s.name}
              </a>
              , {s.as_of}
            </li>
          ))}
        </ul>
      </details>
      <div className="acts">
        <button className="solid" onClick={onKeep} disabled={saving}>
          {kept ? "Remove from saved" : "Save this site"}
        </button>
        <button className="line" onClick={copy}>
          {copied ? "Copied" : "Copy as text"}
        </button>
      </div>
    </article>
  );
}

// Half a ring, filled to the score
function Gauge({ score }: { score: number }) {
  const long = Math.PI * 80;
  return (
    <div className="gauge" role="img" aria-label={`Score ${score} out of 100`}>
      <svg viewBox="0 0 200 108">
        <path d="M20 100A80 80 0 0 1 180 100" />
        <path className="on" d="M20 100A80 80 0 0 1 180 100" strokeDasharray={`${(score / 100) * long} ${long}`} />
      </svg>
      <strong>{score}</strong>
      <span>out of 100</span>
    </div>
  );
}

function Power({ site, moment, onFocus }: { site: Site; moment: Moment; onFocus: (s: string | null) => void }) {
  const { energy } = site,
    name = caseOf(moment),
    now = energy.cases[name],
    plain = energy.cases.grid;
  const average = energy.systems
    .map((s, k) => ({ id: s, name: energy.names[s], mw: energy.load[moment.month].reduce((a, h) => a + h[k], 0) / 24 }))
    .filter((s) => s.mw > 0.005)
    .sort((a, b) => b.mw - a.mw);
  const saves = plain.cost !== null && now.cost !== null ? plain.cost - now.cost : 0;
  const with_ = {
    grid: "no solar or battery",
    solar: "roof solar",
    battery: "the battery",
    both: "roof solar and the battery",
  }[name];
  return (
    <section className="card">
      <h2>What the plant would draw</h2>
      <div className="figures">
        <p>
          <strong>{mw(now.peak_mw)}</strong>
          <span>
            most it pulls from the grid on a typical {now.peak_month} day, with {with_}
          </span>
        </p>
        <p>
          <strong>{now.cost === null ? `${count(now.bought_mwh)} MWh` : money(now.cost)}</strong>
          <span>
            {now.cost === null
              ? "bought from the grid each year"
              : `a year for ${count(now.bought_mwh)}\u00a0MWh, running nonstop at the 2025 average price`}
          </span>
        </p>
      </div>
      <p>
        It runs at about {mw(energy.mw)} and climbs to {mw(energy.peak_mw)} in the hottest hours. Asking the utility for{" "}
        {mw(site.mw)} leaves room for motors starting up.
      </p>
      {now.own_share > 0 && (
        <p>
          The roof covers {now.own_share}% of what the plant uses
          {saves > 20_000 ? `, worth ${money(saves)} a year at most` : ""}. A week of clouds still happens, so it
          doesn't lower what to ask for.
        </p>
      )}
      {name === "battery" && (
        <p>A battery alone doesn't make power. It trims the peak and carries the plant through a short outage.</p>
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
        Point at a line to light it up in the blueprint. These are planning estimates, not a quote. {site.why_mw} Sun
        and weather are NASA POWER averages.
      </small>
    </section>
  );
}

function Fact({ row }: { row: Row }) {
  return (
    <div className={row.flag ? "fact flag" : "fact"}>
      <dt>{row.label}</dt>
      <dd>{row.value}</dd>
      {row.detail && <p>{tight(row.detail)}</p>}
      {row.source && <small>{row.source}</small>}
    </div>
  );
}

function asText(s: Site, facts: Start, m: Moment) {
  const now = s.energy.cases[caseOf(m)];
  const lines = [
    `${s.name} (${s.lat.toFixed(5)}, ${s.lon.toFixed(5)}), ${s.county}`,
    `${s.kind_name}, ${count(s.sqft)} square feet, asking for ${mw(s.mw)}`,
    "",
    `Can the grid feed it? ${s.answer.label}. ${s.answer.why}`,
    `Score ${s.score} of 100: ${s.parts.map((p) => `${p.name.toLowerCase()} ${p.value}`).join(", ")}`,
    `Grid peak on a typical ${now.peak_month} day ${mw(now.peak_mw)}, ${count(now.bought_mwh)} MWh a year${now.cost ? `, about ${money(now.cost)}` : ""} (estimate)`,
  ];
  for (const g of s.groups)
    lines.push(
      "",
      g.title,
      ...g.rows.map(
        (r) => `${r.label}: ${r.value}${r.detail ? `. ${r.detail}` : ""}${r.source ? ` [${r.source}]` : ""}`,
      ),
    );
  lines.push("", "Who to call", `${s.call.utility ?? "No utility mapped"}, ${s.call.desk}`, ...s.call.ask);
  lines.push(
    "",
    "Not covered",
    ...s.gaps.map((g) => `${g.what}: ${g.text}`),
    "",
    `Made with Pop Rocks from ${count(facts.sites)} sites and public grid data. Estimates, not a utility study.`,
  );
  return lines.join("\n");
}
