import { useEffect, useMemo, useRef, useState } from "react";
import type { Site } from "../api";
import { hour as hourText, isAll, isDark, money, MONTHS, mw, mwh, percent } from "../format";
import { at, caseOf, type Moment } from "../three/blueprint";

// The controls under the blueprint: one day of power, hour by hour. Drag across it to move the time.

const W = 720,
  H = 104,
  GAP = 2;

// One sentence on what the switches just did, in this site's own numbers
function story(site: Site, name: ReturnType<typeof caseOf>) {
  if (isDark(site))
    return "The grid here can't feed this plant, so the floor stays dark. The chart shows what it would need.";
  if (site.building && name.startsWith("big")) {
    const { cases } = site.energy,
      now = cases[name];
    const it = site.service!.grown!;
    const runs = `${it === "its own feed" ? "A new service with its own feed" : it.includes("services") ? it : `A new service of ${it}`} would run all of the floor, day and night.`;
    if (name === "big grid") return runs;
    if (name === "big battery") return `${runs} It would do that without the battery too.`;
    return `${runs} The roof would make ${now.own_share}% of what it uses.`;
  }
  if (site.building) {
    const { cases } = site.energy,
      [own, sun, stored, both] = [cases.grid, cases.solar, cases.battery, cases.both].map((c) => percent(c.share));
    if (site.energy.starved && !cases[name].share)
      return "This service looks too small even for plain storage, so the chart stops at the most it can bring in.";
    const lost = cases[name].wasted_mwh;
    if (name === "solar" && lost > 0.05 * site.energy.used_mwh)
      return "This roof makes more at noon than the service can send back out, so some of that sun goes to waste. A battery saves part of it.";
    if (own === "All") {
      if (name === "battery")
        return "The whole floor already runs on its own service. A battery would only move power around the day.";
      if (name !== "grid")
        return `The whole floor already runs on its own service. The roof would make ${cases[name].own_share}% of what it uses.`;
      const spare = site.energy.cap_mw! - site.energy.need_mw;
      return `Its own service carries the whole floor, day and night, ${spare > 0.05 * site.energy.need_mw ? `with ${mw(spare)} to spare on a typical summer afternoon` : "but only just"}.`;
    }
    if (name === "grid")
      return `The dashed line is the most its service can bring in. Under it, ${own === "None" ? "none" : own} of the floor is automated and the rest stays plain storage.${arcs(site)}`;
    if (name === "solar")
      return sun === own
        ? "The roof can't light any more of the floor by itself, because the robots work all night."
        : `With the roof, ${sun} of the floor runs instead of ${own}.`;
    if (name === "battery" && stored !== own) return `With the battery, ${stored} of the floor runs instead of ${own}.`;
    if (both === own)
      return "The rest of the building already takes all this service can bring, so the roof and a battery can't light more.";
    if (name === "battery") return "A battery alone only moves power around the day, and this load hardly rests.";
    return `Roof and battery together run ${both === "All" ? "all" : both} of the floor instead of ${own}.`;
  }
  const { cases } = site.energy,
    plain = cases.grid,
    now = cases[name];
  const cut = `${mw(plain.peak_mw)} to ${mw(now.peak_mw)}`,
    same = mw(plain.peak_mw) === mw(now.peak_mw);
  const saved =
    plain.cost !== null && now.cost !== null && plain.cost - now.cost > 20_000 ? money(plain.cost - now.cost) : "";
  if (name === "grid")
    return `On the grid alone it peaks at ${mw(now.peak_mw)} and barely rests, because the plant works all night.`;
  if (name === "battery")
    return same
      ? "The load is so steady that a battery hardly moves the peak. It buys time in an outage."
      : `Filling up when the plant needs least, the battery trims the peak from ${cut}.`;
  const bill = saved ? `takes up to ${saved} a year off the bill` : "covers some of the load";
  if (name === "solar")
    return same
      ? `The roof ${bill}, but not a megawatt off the peak, because the plant runs after dark.`
      : `The roof ${bill}, but the peak only falls from ${cut}, because the plant runs after dark.`;
  return `Together, sun and battery cut the peak from ${cut}${saved ? ` and take up to ${saved} a year off the bill` : ""}.`;
}

// The two dashed arcs the blueprint draws while the amps are a guess
function arcs({ service }: Site) {
  if (!service || service.known) return "";
  const seen = service.ifs.map((f) => f.share > 0.005 && !isAll(f.share));
  if (seen[0] && seen[1]) return " The faint arcs on the floor are where it would stop with half or twice the amps.";
  if (seen[0]) return " The faint arc on the floor is where it would stop with half the amps.";
  return seen[1] ? " The faint arc on the floor is where it would stop with twice the amps." : "";
}

// What the lines are when the view pulls back
function key({ building, around: { lines, highways, rail, ground } }: Site) {
  if (building && !lines.length)
    return "The faint outlines are the real buildings next door. The street lines that feed this one aren't on any public map.";
  if (!lines.length && !highways.length && !rail.length)
    return "No power line, freeway or railroad is mapped within 3 miles of here.";
  const others = [highways.length && "thick white ones are freeways", rail.length && "thin white ones are rail"]
    .filter(Boolean)
    .join(" and ");
  const wires = lines.length
    ? `Solid green lines are real power lines${others && `, ${others}`}.`
    : `No power line crosses this land${others && `, ${others}`}.`;
  return `${wires}${ground ? " The dots are what covered the ground in 2021." : ""} Only the floor plan is made up.`;
}

export function Deck({
  site,
  moment,
  onMoment,
  onLook,
}: {
  site: Site;
  moment: Moment;
  onMoment: (m: Moment | ((m: Moment) => Moment)) => void;
  onLook: (what: "plant" | "around") => void;
}) {
  const { energy } = site,
    name = caseOf(moment),
    day = energy.cases[name],
    cap = moment.bigger ? energy.big_mw : energy.cap_mw; // the most its service can bring in
  const [playing, setPlaying] = useState(false);
  const [near, setNear] = useState(true);
  const chart = useRef<SVGSVGElement>(null);

  useEffect(() => {
    if (!playing) return;
    let last = performance.now(),
      frame = 0;
    const tick = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      onMoment((m) => ({ ...m, hour: (m.hour + dt * 1.6) % 24 }));
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, onMoment]);

  useEffect(() => setNear(true), [site]);
  const dead = isDark(site);

  // What each source brings, hour by hour. Anything above the white line is charging the battery or going back to the grid
  const { hours, top } = useMemo(() => {
    const hours = day.grid[moment.month].map((g, h) => ({
      grid: Math.max(0, g),
      store: Math.max(0, day.battery[moment.month][h]),
      sun: moment.solar ? energy.solar[moment.month][h] : 0,
      load: day.load[moment.month][h],
      need: energy.load[moment.month][h].reduce((a, b) => a + b, 0),
    }));
    // One scale for the whole year, so months can be compared
    const tall = (c: Site["energy"]["cases"]["grid"], sun: boolean) =>
      Math.max(
        ...c.grid.flatMap((m, i) =>
          m.map((g, h) => Math.max(0, g) + Math.max(0, c.battery[i][h]) + (sun ? energy.solar[i][h] : 0)),
        ),
      );
    const brought = Math.max(
      tall(energy.cases.both, true),
      tall(energy.cases.solar, true),
      tall(energy.cases.battery, false),
      tall(day, moment.solar),
      (cap ?? 0) < 2 * energy.peak_mw ? (cap ?? 0) : 0, // far off the top it would only squash the rest
    );
    // A need far past what comes in runs off the top, so the part that does come in stays readable
    return { hours, top: Math.min(Math.max(brought, energy.peak_mw), brought * 1.3) * 1.06 };
  }, [energy, day, cap, moment.month, moment.solar]);

  const y = (v: number) => H - (v / top) * H,
    bar = W / 24;
  const small = site.mw * 0.002; // too little to talk about
  const all = at(
      hours.map((h) => h.need),
      moment.hour,
    ),
    used = at(
      hours.map((h) => h.load),
      moment.hour,
    );
  const short = hours.some((h) => h.need - h.load > small) && mw(all) !== mw(used);
  const line = hours.map((h, i) => `${i ? "L" : "M"}${i * bar} ${y(h.load)}H${(i + 1) * bar}`).join("");
  const now = {
    grid: at(day.grid[moment.month], moment.hour),
    store: at(day.battery[moment.month], moment.hour),
    sun: moment.solar ? at(energy.solar[moment.month], moment.hour) : 0,
  };

  const drag = (e: React.PointerEvent) => {
    if (e.type === "pointerdown") {
      chart.current!.setPointerCapture(e.pointerId);
      setPlaying(false);
    } else if (!e.buttons) return;
    const r = chart.current!.getBoundingClientRect();
    onMoment((m) => ({ ...m, hour: Math.min(23.99, Math.max(0, ((e.clientX - r.left) / r.width) * 24)) }));
  };

  return (
    <section className="deck" aria-label="Power through the day">
      <div className="deck-top">
        <p className="clock">
          {hourText(moment.hour)}
          <select
            aria-label="Month"
            value={moment.month}
            onChange={(e) => onMoment((m) => ({ ...m, month: Number(e.target.value) }))}
          >
            {MONTHS.map((m, i) => (
              <option key={m} value={i}>
                {m}
              </option>
            ))}
          </select>
        </p>
        <button onClick={() => setPlaying(!playing)}>{playing ? "Pause" : "Play"}</button>
        <button className="look" onClick={() => (onLook(near ? "around" : "plant"), setNear(!near))}>
          {near ? "Look around" : "Come back"}
        </button>
        {!dead && (
          <div className="ways">
            <Toggle
              on={moment.solar}
              label="Roof solar"
              short="Solar"
              size={mw(energy.solar_mwp)}
              onChange={(solar) => onMoment((m) => ({ ...m, solar }))}
            />
            <Toggle
              on={moment.battery}
              label="Battery"
              size={mwh(energy.battery_mwh)}
              onChange={(battery) => onMoment((m) => ({ ...m, battery }))}
            />
            {site.service?.grown && (
              <Toggle
                on={moment.bigger}
                label="New service"
                short="Service"
                size={site.service.grown.replace("services of ", "of ")}
                onChange={(bigger) => onMoment((m) => ({ ...m, bigger }))}
              />
            )}
          </div>
        )}
      </div>
      <div className="deck-now">
        <span className="key grid">
          {dead
            ? `Would need ${mw(Math.max(0, now.grid))}`
            : now.grid < -small
              ? `Back to the grid ${mw(-now.grid)}`
              : `Grid ${mw(Math.max(0, now.grid))}`}
        </span>
        {moment.battery && (
          <span className="key store">
            {now.store < -small
              ? `Battery taking ${mw(-now.store)}`
              : now.store > small
                ? `Battery ${mw(now.store)}`
                : "Battery resting"}
          </span>
        )}
        {moment.solar && <span className="key sun">Roof {mw(now.sun)}</span>}
        <span className="key load">
          {site.building ? "Floor uses" : "Plant uses"} {mw(used)}
        </span>
        {short && <span className="key unmet">All of it would take {mw(all)}</span>}
      </div>
      <svg
        ref={chart}
        viewBox={`0 0 ${W} ${H}`}
        preserveAspectRatio="none"
        role="slider"
        tabIndex={0}
        aria-label="Hour of the day"
        aria-valuemin={0}
        aria-valuemax={23}
        aria-valuenow={Math.floor(moment.hour)}
        aria-valuetext={`${hourText(moment.hour)}, ${mw(Math.max(0, now.grid))} from the grid`}
        onPointerDown={drag}
        onPointerMove={drag}
        onKeyDown={(e) => {
          const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: 23, ArrowDown: 23 }[e.key],
            end = { Home: 0, End: 23 }[e.key];
          if (step === undefined && end === undefined) return;
          e.preventDefault();
          setPlaying(false);
          onMoment((m) => ({ ...m, hour: end ?? (Math.floor(m.hour) + step!) % 24 }));
        }}
      >
        {hours.map((h, i) => {
          const a = y(h.grid),
            b = y(h.grid + h.store),
            c = y(h.grid + h.store + h.sun),
            lit = Math.floor(moment.hour) === i;
          return (
            <g key={i} opacity={lit ? 1 : 0.8}>
              {h.need - h.load > small && (
                <rect
                  className="unmet"
                  x={i * bar + GAP / 2 + 0.5}
                  width={bar - GAP - 1}
                  y={Math.max(0, y(h.need))}
                  height={Math.max(0, Math.min(y(h.load), c) - Math.max(0, y(h.need)) - 2)}
                />
              )}
              <rect className="grid" x={i * bar + GAP / 2} width={bar - GAP} y={a} height={H - a} />
              <rect className="store" x={i * bar + GAP / 2} width={bar - GAP} y={b} height={Math.max(0, a - b - 1)} />
              <rect className="sun" x={i * bar + GAP / 2} width={bar - GAP} y={c} height={Math.max(0, b - c - 1)} />
            </g>
          );
        })}
        <path className="use" d={line} />
        {cap !== null && cap < top && <line className="cap" x1={0} x2={W} y1={y(cap)} y2={y(cap)} />}
        <line className="head" x1={(moment.hour / 24) * W} x2={(moment.hour / 24) * W} y1={0} y2={H} />
      </svg>
      <div className="deck-axis" aria-hidden="true">
        {["Midnight", "6 AM", "Noon", "6 PM", "Midnight"].map((t, i) => (
          <span key={i}>{t}</span>
        ))}
      </div>
      <p className="story" role="status">
        {near ? story(site, name) : key(site)}
      </p>
    </section>
  );
}

function Toggle({
  on,
  label,
  short = label,
  size,
  onChange,
}: {
  on: boolean;
  label: string;
  short?: string; // on a phone
  size: string;
  onChange: (on: boolean) => void;
}) {
  return (
    <button
      className="toggle"
      role="switch"
      aria-label={`${label}, ${size}`}
      aria-checked={on}
      onClick={() => onChange(!on)}
    >
      <i />
      <span>
        <span className="long">{label}</span>
        <span className="short">{short}</span>
        <small>, {size}</small>
      </span>
    </button>
  );
}
