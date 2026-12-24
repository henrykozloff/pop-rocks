import type { Site, Start } from "../api";
import { count, miles, mw, tight } from "../format";
import type { Moment } from "../three/blueprint";
import { MapCredit } from "./credits";
import { Acts, asText, Call, Facts, From, Gaps, Mix, Power, Sources } from "./parts";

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

// Everything about one piece of open land: the answer first, then who to call, and then what is behind it.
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
        <From site={site} />
      </p>

      <section className={`card answer ${answer.level}`}>
        <h2>
          Can the grid here feed {mw(site.mw)}, for {count(site.sqft)} square feet of {site.kind_name.toLowerCase()}?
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
              The closest site that could take it is {closest.name}, {miles(closest.mi)} {closest.way}.
            </p>
            <button className="solid small" onClick={() => onOpen(closest.id)}>
              Open that one
            </button>
          </>
        )}
      </section>

      <Call call={call} />
      <Power site={site} moment={moment} onFocus={onFocus} />
      <Mix mix={site.mix} />

      <section className="card">
        <h2>
          How it scores <span className="right">{site.score} of 100</span>
        </h2>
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
        <Facts
          key={g.title}
          title={g.title}
          rows={g.rows}
          note={
            g.title === "The grid here"
              ? "A substation is where a big line steps down for local use. More kilovolts (kV) means it can carry more."
              : undefined
          }
        />
      ))}
      <Gaps gaps={site.gaps} />
      <Sources sources={site.sources} />
      <MapCredit />
      <Acts
        kept={kept}
        saving={saving}
        what="site"
        onKeep={onKeep}
        text={() =>
          asText(
            site,
            moment,
            [
              `${site.name} (${site.lat.toFixed(5)}, ${site.lon.toFixed(5)}), ${site.county}`,
              `${site.kind_name}, ${count(site.sqft)} square feet, asking for ${mw(site.mw)}`,
              "",
              `Can the grid feed it? ${answer.label}. ${answer.why}`,
              `Score ${site.score} of 100: ${site.parts.map((p) => `${p.name.toLowerCase()} ${p.value}`).join(", ")}`,
            ],
            `Made with Pop Rocks from ${count(facts.sites)} sites and public grid data. Estimates, not a utility study.`,
          )
        }
      />
    </article>
  );
}
