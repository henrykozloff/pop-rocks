import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import * as api from "./api";
import type { Ask, Found, Saved, Site, Spot, Start } from "./api";
import { Deck } from "./panel/deck";
import { Results } from "./panel/results";
import { SavedSites } from "./panel/saved";
import { SiteReport } from "./panel/site";
import { StartPanel } from "./panel/start";
import type { Moment } from "./three/blueprint";
import { Stage } from "./three/stage";

type View = "start" | "list" | "site" | "saved";
type Clicked = { lon: number; lat: number; near: string };

const PANEL = 448; // the panel and the gap beside it, in pixels. style.css has the same number
const wide = () => window.innerWidth > 860;

export function App() {
  const [facts, setFacts] = useState<Start | null>(null);
  const [view, setView] = useState<View>("start");
  const [ask, setAsk] = useState<Ask>({ kind: "robotics", sqft: 1_000_000, mw: null, where: null });
  const [found, setFound] = useState<Found | null>(null);
  const [site, setSite] = useState<Site | null>(null);
  const [saved, setSaved] = useState<Saved[]>([]);
  const [clicked, setClicked] = useState<Clicked | null>(null);
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");
  const [close, setClose] = useState(false); // zoomed in far enough to see the wires
  const [noMap, setNoMap] = useState(false);
  const [moment, setMoment] = useState<Moment>({ month: 6, hour: 13, solar: true, battery: true });
  const host = useRef<HTMLDivElement>(null), card = useRef<HTMLDivElement>(null), panel = useRef<HTMLElement>(null);
  const stage = useRef<Stage | null>(null);
  const turn = useRef(0); // the newest request wins

  const run = useCallback(async <T,>(doing: string, work: () => Promise<T>, then: (t: T) => void) => {
    const mine = ++turn.current;
    setBusy(doing);
    setProblem("");
    try {
      const got = await work();
      if (mine === turn.current) then(got);
    } catch (e) {
      if (mine === turn.current) setProblem((e as Error).message);
    } finally {
      if (mine === turn.current) setBusy("");
    }
  }, []);

  const open = useCallback(
    (spot: Spot, with_: Ask = ask) => {
      setClicked(null);
      run("Reading the grid around this site", () => api.site(spot, with_), (s) => {
        setSite(s);
        setView("site");
        stage.current?.enter(s);
      });
    },
    [ask, run],
  );
  const openRef = useRef(open);
  openRef.current = open;

  useEffect(() => {
    let s: Stage | null = null;
    const fit = () => s?.inset(wide() ? PANEL : 0);
    try {
      s = stage.current = new Stage(host.current!, {
        onSite: (id) => openRef.current({ id }),
        onSpot: (lon, lat, near) => setClicked({ lon, lat, near }),
        onClose: setClose,
      });
      s.map.load().catch(() => setProblem("The map files didn't load. Restart Pop Rocks."));
    } catch {
      setNoMap(true); // the list and the reports still work without it
    }
    fit();
    window.addEventListener("resize", fit);
    run("", api.start, (f) => {
      setFacts(f);
      setAsk((a) => ({ ...a, ...f.default }));
    });
    api.saved().then(setSaved, () => {});
    return () => {
      window.removeEventListener("resize", fit);
      s?.dispose();
    };
  }, [run]);

  useEffect(() => void stage.current?.map.follow(clicked ? card.current : null, clicked ?? undefined), [clicked]);
  useEffect(() => void stage.current?.plan.set(moment), [moment]);
  useEffect(() => void panel.current?.scrollTo(0, 0), [view, site?.lon]);

  const leave = () => {
    turn.current++;
    setBusy("");
    stage.current?.leave();
  };

  const scout = (a: Ask) => {
    setAsk(a);
    setClicked(null);
    run("Checking every site against the grid", () => api.scout(a), (f) => {
      setFound(f);
      setView("list");
      stage.current?.map.setPicks(f.picks);
      stage.current?.map.showState(a.where?.kind === "state" ? a.where.state! : null);
      if (a.where) stage.current?.map.frame(f.picks.length ? f.picks : [a.where]);
      else stage.current?.map.home();
    });
  };

  const back = () => {
    leave();
    setSite(null);
    if (found) {
      setView("list");
      if (ask.where) stage.current?.map.frame(found.picks);
      else stage.current?.map.home();
    } else restart();
  };

  const restart = () => {
    leave();
    setSite(null);
    setFound(null);
    setClicked(null);
    setView("start");
    stage.current?.map.setPicks([]);
    stage.current?.map.home();
  };

  const kept = useMemo(() => site && saved.find((s) => (site.id ? s.site === site.id : Math.abs(s.lon - site.lon) < 1e-4 && Math.abs(s.lat - site.lat) < 1e-4) && s.kind === site.kind && s.sqft === site.sqft && s.mw === site.mw), [saved, site]);
  const keep = () => {
    if (!site) return;
    const { name, lon, lat, id, kind, sqft, mw, score, answer } = site;
    (kept ? api.forget(kept.id) : api.save({ name, lon, lat, site: id, kind, sqft, mw, score, level: answer.level })).then(setSaved, (e) => setProblem(e.message));
  };

  return (
    <div className="app" data-view={view}>
      <div className="stage" ref={host} />
      <main className="panel" ref={panel} aria-busy={!!busy}>
        <header className="top">
          <button className="brand" onClick={restart} aria-label="Pop Rocks, start over">
            <img src="./wordmark.svg" alt="Pop Rocks" height="26" />
          </button>
          {saved.length > 0 && view !== "saved" && (
            <button className="quiet" onClick={() => (leave(), setSite(null), setView("saved"), stage.current?.map.frame(saved, 500))}>
              Saved sites, {saved.length}
            </button>
          )}
          {view === "saved" && (
            <button className="quiet" onClick={back}>
              Close
            </button>
          )}
        </header>
        {noMap && <p className="problem">This browser has 3D drawing turned off, so the map and blueprint can't show. The site list and reports still work.</p>}
        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}
        {view === "start" && facts && <StartPanel facts={facts} ask={ask} busy={busy} onAsk={setAsk} onGo={scout} />}
        {view === "list" && found && facts && <Results facts={facts} found={found} ask={ask} onOpen={(id) => open({ id })} onLight={(id) => stage.current?.map.light(id)} onChange={restart} />}
        {view === "site" && site && facts && (
          <SiteReport site={site} facts={facts} moment={moment} kept={!!kept} backTo={found ? "All sites" : "Start over"} onBack={back} onKeep={keep} onFocus={(s) => stage.current?.plan.focus(s)} />
        )}
        {view === "saved" && facts && <SavedSites facts={facts} rows={saved} onOpen={(s) => {
          const a = { ...ask, kind: s.kind, sqft: s.sqft, mw: s.mw };
          open(s.site ? { id: s.site } : { lon: s.lon, lat: s.lat }, a);
        }} onForget={(id) => api.forget(id).then(setSaved, (e) => setProblem(e.message))} />}
      </main>
      <p className="working" role="status" data-on={!!busy && view !== "start"}>
        {busy}
      </p>
      {view === "site" && site && <Deck site={site} moment={moment} onMoment={setMoment} onLook={(w) => stage.current?.plan.look(w)} />}
      {view !== "site" && <Legend picks={!!found} close={close} />}
      <div hidden>
        <div className="spot" ref={card}>
          {clicked && (
            <div>
              <strong>{clicked.near}</strong>
              <button className="solid small" onClick={() => open({ lon: clicked.lon, lat: clicked.lat })}>
                Check this spot
              </button>
              <button className="quiet" onClick={() => setClicked(null)}>
                Close
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Legend({ picks, close }: { picks: boolean; close: boolean }) {
  return (
    <div className="legend">
      {close ? (
        <p>
          <i className="sub" /> Substation, bigger with voltage
          <br />
          <i className="plant" /> Power plant, bigger with output
        </p>
      ) : (
        <span className="ramp" aria-hidden="true" />
      )}
      <p>
        <strong>Taller, greener dots have a stronger grid,</strong> with more substations, big lines and power plants close by. {picks ? "Rings are your best sites." : close ? "Click anywhere to check that spot." : "Zoom in to see the wires, or click anywhere to check that spot."}
      </p>
    </div>
  );
}
