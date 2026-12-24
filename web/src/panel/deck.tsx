import { useEffect, useMemo, useRef, useState } from "react";
import type { Site } from "../api";
import { hour as hourText, MONTHS, mw } from "../format";
import { at, caseOf, type Moment } from "../three/blueprint";

// The controls under the blueprint: one day of power, hour by hour. Drag across it to move the time.

const W = 720, H = 104, GAP = 2;

export function Deck({ site, moment, onMoment, onLook }: { site: Site; moment: Moment; onMoment: (m: Moment | ((m: Moment) => Moment)) => void; onLook: (what: "plant" | "around") => void }) {
  const { energy } = site, name = caseOf(moment), day = energy.cases[name];
  const [playing, setPlaying] = useState(false);
  const [near, setNear] = useState(true);
  const chart = useRef<SVGSVGElement>(null);

  useEffect(() => {
    if (!playing) return;
    let last = performance.now(), frame = 0;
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

  // What each source brings, hour by hour. Anything above the white line is charging the battery or going back to the grid
  const { hours, top } = useMemo(() => {
    const hours = day.grid[moment.month].map((g, h) => ({
      grid: Math.max(0, g), store: Math.max(0, day.battery[moment.month][h]), sun: moment.solar ? energy.solar[moment.month][h] : 0, load: energy.load[moment.month][h].reduce((a, b) => a + b, 0),
    }));
    // One scale for the whole year, so months can be compared
    const tall = (c: Site["energy"]["cases"]["grid"], sun: boolean) => Math.max(...c.grid.flatMap((m, i) => m.map((g, h) => Math.max(0, g) + Math.max(0, c.battery[i][h]) + (sun ? energy.solar[i][h] : 0))));
    const top = Math.max(tall(energy.cases.both, true), tall(energy.cases.solar, true), tall(energy.cases.battery, false), energy.peak_mw) * 1.06;
    return { hours, top };
  }, [energy, day, moment.month, moment.solar]);

  const y = (v: number) => H - (v / top) * H, bar = W / 24;
  const line = hours.map((h, i) => `${i ? "L" : "M"}${i * bar} ${y(h.load)}H${(i + 1) * bar}`).join("");
  const now = { grid: at(day.grid[moment.month], moment.hour), store: at(day.battery[moment.month], moment.hour), sun: moment.solar ? at(energy.solar[moment.month], moment.hour) : 0 };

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
          <select aria-label="Month" value={moment.month} onChange={(e) => onMoment((m) => ({ ...m, month: Number(e.target.value) }))}>
            {MONTHS.map((m, i) => (
              <option key={m} value={i}>
                {m}
              </option>
            ))}
          </select>
        </p>
        <button onClick={() => setPlaying(!playing)}>{playing ? "Pause" : "Play the day"}</button>
        <button className="look" onClick={() => (onLook(near ? "around" : "plant"), setNear(!near))}>{near ? "See the land around it" : "Back to the plant"}</button>
        <span className="push" />
        <Toggle on={moment.solar} label="Roof solar" size={mw(energy.solar_mwp)} onChange={(solar) => onMoment((m) => ({ ...m, solar }))} />
        <Toggle on={moment.battery} label="Battery" size={`${Math.round(energy.battery_mwh)} MWh`} onChange={(battery) => onMoment((m) => ({ ...m, battery }))} />
      </div>
      <div className="deck-now">
        <span className="key grid">{now.grid < -0.05 ? `Back to the grid ${mw(-now.grid)}` : `Grid ${mw(Math.max(0, now.grid))}`}</span>
        {moment.battery && <span className="key store">{now.store < -0.05 ? `Battery taking ${mw(-now.store)}` : now.store > 0.05 ? `Battery ${mw(now.store)}` : "Battery resting"}</span>}
        {moment.solar && <span className="key sun">Roof {mw(now.sun)}</span>}
        <span className="key load">Plant uses {mw(at(hours.map((h) => h.load), moment.hour))}</span>
      </div>
      <svg ref={chart} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="slider" tabIndex={0} aria-label="Hour of the day" aria-valuemin={0} aria-valuemax={23} aria-valuenow={Math.floor(moment.hour)} aria-valuetext={`${hourText(moment.hour)}, ${mw(Math.max(0, now.grid))} from the grid`}
        onPointerDown={drag} onPointerMove={drag}
        onKeyDown={(e) => {
          const step = e.key === "ArrowRight" || e.key === "ArrowUp" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? 23 : 0;
          if (!step) return;
          e.preventDefault();
          setPlaying(false);
          onMoment((m) => ({ ...m, hour: (Math.floor(m.hour) + step) % 24 }));
        }}>
        {hours.map((h, i) => {
          const a = y(h.grid), b = y(h.grid + h.store), c = y(h.grid + h.store + h.sun), lit = Math.floor(moment.hour) === i;
          return (
            <g key={i} opacity={lit ? 1 : 0.62}>
              <rect className="grid" x={i * bar + GAP / 2} width={bar - GAP} y={a} height={H - a} />
              <rect className="store" x={i * bar + GAP / 2} width={bar - GAP} y={b} height={Math.max(0, a - b - 1)} />
              <rect className="sun" x={i * bar + GAP / 2} width={bar - GAP} y={c} height={Math.max(0, b - c - 1)} />
            </g>
          );
        })}
        <path className="use" d={line} />
        <line className="head" x1={(moment.hour / 24) * W} x2={(moment.hour / 24) * W} y1={0} y2={H} />
      </svg>
      <div className="deck-axis" aria-hidden="true">
        {["Midnight", "6 AM", "Noon", "6 PM", "Midnight"].map((t, i) => (
          <span key={i}>{t}</span>
        ))}
      </div>
    </section>
  );
}

function Toggle({ on, label, size, onChange }: { on: boolean; label: string; size: string; onChange: (on: boolean) => void }) {
  return (
    <button className="toggle" role="switch" aria-checked={on} onClick={() => onChange(!on)}>
      <i />
      <span>
        {label}
        <small>, {size}</small>
      </span>
    </button>
  );
}
