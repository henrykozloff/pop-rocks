import { useState } from "react";
import type { Row, Site, Start } from "../api";
import { count, money, mw } from "../format";
import { caseOf, type Moment } from "../three/blueprint";

// Everything about one site: the answer first, then the plant's power, the land, and who to call.
export function SiteReport({ site, facts, moment, kept, backTo, onBack, onKeep, onFocus }: {
  site: Site; facts: Start; moment: Moment; kept: boolean; backTo: string; onBack: () => void; onKeep: () => void; onFocus: (system: string | null) => void;
}) {
  const { answer, call } = site;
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
      <h2>{site.name}</h2>
      <p className="lead">
        {site.county}. {site.kind_name}, {count(site.sqft)} square feet, asking for {mw(site.mw)}.
      </p>

      <section className="card answer">
        <Gauge score={site.score} />
        <h3 className={`level ${answer.level}`}>{answer.label}</h3>
        <p>{answer.why}</p>
        {answer.reach_mw > site.mw && <p>The wires here look strong enough for about {answer.reach_mw} MW, so there is room to grow.</p>}
        <small>{answer.basis === "utility" ? `From the utility's own number: ${answer.source}` : `Estimated. ${answer.source}`}</small>
      </section>

      <section className="card">
        <h3>What the score is made of</h3>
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
        <small>Track record is how much of the land near 2,400 real US factories this spot beats, in a model trained on EPA's list of facilities.</small>
      </section>

      <Power site={site} facts={facts} moment={moment} onFocus={onFocus} />

      {site.groups.map((g) => (
        <section className="card" key={g.title}>
          <h3>{g.title}</h3>
          <dl>
            {g.rows.map((r) => (
              <Fact key={r.label} row={r} />
            ))}
          </dl>
        </section>
      ))}

      <section className="card">
        <h3>Who to call next</h3>
        <p>
          {call.utility ? (
            <>
              {call.sure ? "" : "Most likely "}
              <strong>{call.utility}</strong>. Ask for the {call.desk}.{call.others.length > 0 && ` If it isn't theirs, try ${call.others.join(" or ")}.`}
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
        <h3>What Pop Rocks can't see</h3>
        <dl>
          {site.gaps.map((g) => (
            <div className="gap" key={g.what}>
              <dt>{g.what}</dt>
              <dd>{g.text}</dd>
            </div>
          ))}
        </dl>
      </section>

      <div className="acts">
        <button className="solid" onClick={onKeep}>
          {kept ? "Remove from saved" : "Save this site"}
        </button>
        <button className="line" onClick={copy}>
          {copied ? "Copied" : "Copy as text"}
        </button>
      </div>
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
    </article>
  );
}

// Half a ring, filled to the score
function Gauge({ score }: { score: number }) {
  const r = 80, long = Math.PI * r;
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

function Power({ site, facts, moment, onFocus }: { site: Site; facts: Start; moment: Moment; onFocus: (s: string | null) => void }) {
  const { energy } = site, name = caseOf(moment), now = energy.cases[name], plain = energy.cases.grid;
  const average = energy.systems.map((s, k) => ({ id: s, name: facts.systems[s], mw: energy.load[moment.month].reduce((a, h) => a + h[k], 0) / 24 })).filter((s) => s.mw > 0.005).sort((a, b) => b.mw - a.mw);
  const most = average[0].mw;
  const saves = plain.cost !== null && now.cost !== null ? plain.cost - now.cost : 0;
  const with_ = { grid: "no solar or battery", solar: "roof solar", battery: "the battery", both: "roof solar and the battery" }[name];
  return (
    <section className="card">
      <h3>The plant's power</h3>
      <div className="figures">
        <p>
          <strong>{mw(now.peak_mw)}</strong>
          <span>most it pulls from the grid on a typical day, with {with_}</span>
        </p>
        <p>
          <strong>{now.cost === null ? `${count(now.bought_mwh)} MWh` : money(now.cost)}</strong>
          <span>{now.cost === null ? "bought from the grid each year" : `a year for ${count(now.bought_mwh)} MWh`}</span>
        </p>
      </div>
      {now.own_share > 0 && (
        <p>
          The roof covers {now.own_share}% of what the plant uses{saves > 20_000 ? `, worth about ${money(saves)} a year` : ""}. Keep asking the utility for the full {mw(site.mw)}, because a week of clouds still happens.
        </p>
      )}
      {name === "battery" && <p>A battery alone doesn't make power. It evens out the peak and keeps the robots moving through a short outage.</p>}
      <h4>Where it goes</h4>
      <ul className="bars focus" onPointerLeave={() => onFocus(null)}>
        {average.map((s) => (
          <li key={s.id} tabIndex={0} onPointerEnter={() => onFocus(s.id)} onFocus={() => onFocus(s.id)} onBlur={() => onFocus(null)}>
            <span>{s.name}</span>
            <span>{mw(s.mw)}</span>
            <i>
              <b style={{ width: `${(s.mw / most) * 100}%` }} />
            </i>
          </li>
        ))}
      </ul>
      <small>
        Point at a line to light it up in the blueprint. These are planning estimates, not a quote. {site.why_mw} Sun and weather are NASA POWER averages.
      </small>
    </section>
  );
}

function Fact({ row }: { row: Row }) {
  return (
    <div className={row.flag ? "fact flag" : "fact"}>
      <dt>{row.label}</dt>
      <dd>{row.value}</dd>
      {row.detail && <p>{row.detail}</p>}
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
    `Grid peak on a typical day ${mw(now.peak_mw)}, ${count(now.bought_mwh)} MWh a year${now.cost ? `, about ${money(now.cost)}` : ""} (estimate)`,
  ];
  for (const g of s.groups) lines.push("", g.title, ...g.rows.map((r) => `${r.label}: ${r.value}${r.detail ? `. ${r.detail}` : ""}${r.source ? ` [${r.source}]` : ""}`));
  lines.push("", "Who to call", `${s.call.utility ?? "No utility mapped"}, ${s.call.desk}`, ...s.call.ask);
  lines.push("", "Not covered", ...s.gaps.map((g) => `${g.what}: ${g.text}`), "", `Made with Pop Rocks from ${count(facts.sites)} sites and public grid data. Estimates, not a utility study.`);
  return lines.join("\n");
}
