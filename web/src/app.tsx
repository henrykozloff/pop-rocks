import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import * as api from "./api";
import type {
  Ask,
  Asked,
  Check,
  Client,
  Compared,
  Fit,
  Found,
  Gone,
  Held,
  Match,
  Matches,
  Message,
  Need,
  Place,
  Read,
  Roster,
  Saved,
  Site,
  Skyline,
  Spot,
  Start,
} from "./api";
import { ampsIn, carries, count, isAll, isDark } from "./format";
import { fromLink, toBuilding, toLink } from "./link";
import { bind, BookPages, draw, publish, type Book, type OnBook, type OnPage } from "./panel/book";
import { plan, TourPages, type OnTour } from "./panel/tour";
import { BuildingReport } from "./panel/building";
import { MapCredit } from "./panel/credits";
import { Deck } from "./panel/deck";
import { Finder } from "./panel/finder";
import { LandPanel } from "./panel/land";
import { OwnerPage } from "./panel/owner";
import { keep as remember, kept as remembered, RankedList, type Answered } from "./panel/ranked";
import { Results } from "./panel/results";
import { SavedSites } from "./panel/saved";
import { SiteReport } from "./panel/site";
import { StartPanel } from "./panel/start";
import type { Heard } from "./panel/parts";
import { released } from "./press";
import type { Moment } from "./three/blueprint";
import type { Near } from "./three/map";
import { Stage } from "./three/stage";

// One screen of the panel. The browser's own back button walks through them, and so does Escape
// and brings back where it was left: how far down, which row, and the switches under the blueprint
type Page = { from?: Page["view"]; scroll?: number; row?: number; on?: Switches } & (
  | { view: "start" | "land" }
  | ({ view: "saved"; told?: Told } & Client)
  | { view: "list"; ask: Ask; found: Found }
  | { view: "find"; need: Need; matches: Matches; message?: Message } // `message` is what the need was read from
  | ({ view: "ranked"; text: string; roster: Roster | null } & Asked)
  | ({ view: "owner"; held: Held; came: At | null } & Client) // from the page of one of theirs
  | { view: "site"; ask: Ask; site: Site }
  | { view: "building"; fit: Fit; site: Site; told?: Told; read?: Read | null } // `read` is what a listing says of its amps
);
type At = { lon: number; lat: number };
type Told = Partial<Pick<Client, "by" | "wants">>; // what someone set about their client on a page they go back from
type Switches = Pick<Moment, "solar" | "battery" | "bigger">;
type Clicked = { lon: number; lat: number; near: string | null };

const READING = {
  list: "Checking every site against the grid",
  find: "Looking through the buildings",
  ranked: "Finding your buildings on the map",
  owner: "Looking through what they own",
  site: "Reading the grid around this site",
  building: "Reading this building",
  asked: "Looking that up",
};
const PANEL = 448; // the panel and the gap beside it, in pixels. style.css has the same number
const BACK = {
  start: "All buildings",
  land: "Back to the plan",
  list: "All sites",
  find: "Back to the list",
  ranked: "Back to your list",
  owner: "Back to the owner",
  saved: "Saved",
  site: "Back",
  building: "Back",
};
const forget = async (ids: number[]) => {
  let left: Saved[] = [];
  for (const id of ids) left = await api.forget(id);
  return left;
};
// What the client wants, out of anything that says it
const clientOf = ({ kind, by, wants }: Client): Client => ({ kind, by, wants });
const USUAL_FLOOR = 200_000;
const USUAL = { amps: null, volts: null, space: null, main: null, suite: null, whose: null }; // nothing typed in yet
// A new plant is planned with a roof full of panels. A building is first shown the way it stands
const usual = (view: Page["view"]): Switches => ({ solar: view === "site", battery: view === "site", bigger: false });
const wide = () => window.innerWidth > 860;
const same = (a: { lon: number; lat: number }, b: { lon: number; lat: number }) =>
  Math.abs(a.lon - b.lon) < 1e-4 && Math.abs(a.lat - b.lat) < 1e-4;

export function App() {
  const [facts, setFacts] = useState<Start | null>(null);
  const [page, setPage] = useState<Page>({ view: "start" });
  const [ask, setAsk] = useState<Ask>({ kind: "cells", sqft: 2_000_000, mw: null, where: null });
  const [kind, setKind] = useState("robotics"); // the automation, for every building
  const [by, setBy] = useState<string | null>(null); // and the month it has to be running, once someone gives one
  const [wants, setWants] = useState<string | null>(null); // and the service the client asked for
  const [heard, setHeard] = useState<Heard | null>(null); // amps in a listing whose building isn't found yet
  const [floor, setFloor] = useState(USUAL_FLOOR); // square feet a client wants to automate
  const [sky, setSky] = useState<Skyline | null>(null);
  const [check, setCheck] = useState<Check | null>(null);
  const [saved, setSaved] = useState<Saved[]>([]);
  const [beside, setBeside] = useState<(Compared | Gone)[]>([]); // the saved buildings, all running the same thing
  const [dropped, setDropped] = useState<Saved[]>([]); // what they just took off the saved list
  const [files, setFiles] = useState<File[]>([]); // what they just opened or dropped on the window
  const [held, setHeld] = useState(false); // while they hold one over it
  const [saving, setSaving] = useState(false);
  const [clicked, setClicked] = useState<Clicked | null>(null);
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");
  const [close, setClose] = useState<Near>("far");
  const [dotted, setDotted] = useState(false); // the sites are on the map
  const [noMap, setNoMap] = useState(false);
  const [sheets, setSheets] = useState<React.ReactNode>(null); // the pages of a PDF, only while it is being made
  const [moment, setMoment] = useState<Moment>({ month: 6, hour: 13, ...usual("start") });
  const host = useRef<HTMLDivElement>(null),
    card = useRef<HTMLDivElement>(null),
    panel = useRef<HTMLElement>(null);
  const stage = useRef<Stage | null>(null);
  const trail = useRef(new Map<string, Page>()), // every screen so far, by the key its history entry carries
    here = useRef(page);
  const turn = useRef(0); // the newest request wins
  // What the open page was last asked, even while the answer is still loading. A change starts from there, so two of
  // them right after each other both count
  const client = { kind, by, wants };
  const want = useRef<Fit>({ ...client, ...USUAL }), // a building
    needed = useRef<Need | null>(null), // a search
    asked = useRef<Asked>({ ...client, need: null }); // an owner or a pasted list
  const switches = useRef<Switches>(moment);
  switches.current = moment;
  const left = useRef<HTMLElement | null>(null); // where the focus was before the numbers changed
  const stays = useRef<Page | null>(null); // the newest page, when it is the same screen with other numbers

  // ---------- moving between screens ----------

  const settle = useCallback((p: Page) => {
    if (p.view === "building") want.current = p.fit;
    if (p.view === "find") needed.current = p.need;
    if (p.view === "ranked") asked.current = { ...clientOf(p), need: p.need };
    if (p.view === "owner") asked.current = { ...clientOf(p), need: p.held.need };
    const runs = p.view === "building" ? p.fit : p.view === "find" ? p.need : p;
    if ("kind" in runs) setKind(runs.kind);
    if ("by" in runs) (setBy(runs.by), setWants(runs.wants));
  }, []);
  const land = useCallback((next: Page) => {
    turn.current++; // whatever was still loading is no longer wanted
    here.current.scroll = panel.current?.scrollTop;
    here.current.row = rowsOn(panel.current).indexOf(document.activeElement as HTMLElement);
    const { solar, battery, bigger } = switches.current;
    here.current.on = { solar, battery, bigger };
    here.current = next;
    stays.current = null;
    setMoment((m) => ({ ...m, ...(next.on ?? usual(next.view)) }));
    settle(next);
    setBusy("");
    setProblem("");
    setClicked(null);
    setDropped([]);
    setPage(next);
    if (next.view === "list") setAsk(next.ask);
  }, []);
  const linkTo = (p: Page) =>
    p.view === "building"
      ? toBuilding(p.site, p.fit)
      : p.view === "ranked" || p.view === "saved"
        ? `./?${p.view}&${api.query({ ...clientOf(p), need: "need" in p ? p.need : null })}`
        : p.view === "owner"
          ? `./?owner=${p.held.id}&${api.query({ ...clientOf(p), need: p.held.need })}`
          : toLink(p.view, "ask" in p ? p.ask : "need" in p ? p.need : undefined, "site" in p ? p.site : undefined);
  const show = useCallback(
    (next: Page) => {
      const key = `${performance.timeOrigin} ${trail.current.size}`;
      next.from = here.current.view;
      trail.current.set(key, next);
      history.pushState(key, "", linkTo(next));
      land(next);
    },
    [land],
  );
  const run = useCallback(async <T,>(doing: string, work: () => Promise<T>, then: (t: T) => void) => {
    const mine = ++turn.current;
    setBusy(doing);
    setProblem("");
    try {
      const got = await work();
      await released();
      if (mine === turn.current) then(got);
    } catch (e) {
      if (mine !== turn.current) return;
      settle(here.current); // the page still answers what it was asked before
      setBusy("");
      setProblem((e as Error).message);
    }
  }, []);
  // For an answer that only decides where to go next
  const look = useCallback(
    <T,>(work: () => Promise<T>, then: (t: T) => void) =>
      void run(READING.asked, work, (got) => (setBusy(""), then(got))),
    [run],
  );
  // Builds the screen an address asks for, after a reload or from a copied link
  const restore = useCallback(() => {
    const to = fromLink(location.search);
    const put = (next: Page) => {
      trail.current.set(history.state, next);
      land(next);
      if ("ask" in next) setAsk(next.ask);
    };
    if (!to || to.view === "land") return put({ view: to?.view ?? "start" });
    if (to.view === "saved") return put(to);
    if (to.view === "building")
      return run(
        READING.building,
        () => api.building(to.at, to.fit),
        (site) => put({ view: "building", fit: to.fit, site }),
      );
    if (to.view === "owner") {
      const { owner, need } = to,
        client = clientOf(to);
      return run(
        READING.owner,
        () => api.holds(owner, { ...client, need }),
        (held) => put({ view: "owner", ...client, held, came: null }),
      );
    }
    if (to.view === "ranked") {
      const text = remembered();
      put({ ...to, text, roster: null });
      if (!text) return;
      return run(
        READING.ranked,
        () => api.rank(text, { ...clientOf(to), need: to.need }),
        (roster) => put({ ...to, text, roster }),
      );
    }
    if (to.view === "find")
      return run(
        READING.find,
        () => api.find(to.need),
        (matches) => (setFloor(to.need.sqft), put({ view: "find", need: to.need, matches })),
      );
    const { ask, spot } = to;
    if (to.view === "list")
      run(
        READING.list,
        () => api.scout(ask),
        (found) => put({ view: "list", ask, found }),
      );
    else
      run(
        READING.site,
        () => api.site(spot, ask),
        (site) => put({ view: "site", ask, site }),
      );
  }, [land, run]);

  const open = (spot: Spot, with_: Ask = ask) => {
    setClicked(null);
    stage.current?.map.light(null);
    run(
      READING.site,
      () => api.site(spot, with_),
      (site) => show({ view: "site", ask: with_, site }),
    );
  };
  // A service that was typed in belongs to one building, so the next one starts from what is usual. Only the amps of
  // a listing whose building wasn't found go to the building that gets opened next, and the page says so until then
  const said = heard && { amps: heard.amps, volts: heard.volts, whose: heard.whose };
  const openBuilding = (
    at: { lon: number; lat: number },
    with_: Fit = { ...client, ...USUAL, ...said },
    read?: Read,
  ) => {
    stage.current?.map.light(null);
    run(
      READING.building,
      () => api.building(at, with_),
      (site) => {
        setHeard(null);
        // A listing of another size than the building they picked for it may mean something else
        const size = (with_.amps || with_.main) && !read && heard?.sqft,
          times = size ? size / site.building!.sqft : 1,
          whose = with_.whose ?? (times > 1.5 ? "other" : times < 0.85 ? "suite" : null);
        show({ view: "building", fit: { ...with_, whose }, site, read });
      },
    );
  };
  // A client's need comes along to the building, so the list and the page answer the same question
  const openFor = (at: At, whole: number, sqft: number, client: Client) => {
    const space = whole > sqft * 1.02 ? sqft : null,
      told = said && (space ? { ...said, amps: null, main: said.amps } : said); // a listing names the whole service
    openBuilding(at, { ...client, ...USUAL, space, ...told });
  };
  const openMatch = (b: Match) => page.view === "find" && openFor(b, b.sqft, page.need.sqft, clientOf(page.need));
  const openOwn = (b: Held["all"][number]) => {
    if (page.view !== "owner") return;
    openFor(b, b.sqft, page.held.need ?? Infinity, clientOf(page));
  };
  // The same screen with other numbers on it
  const swap = (changed: Page, stay = true) => {
    const on = document.activeElement as HTMLElement;
    left.current = panel.current?.contains(on) ? on : null;
    trail.current.set(history.state, changed);
    history.replaceState(history.state, "", linkTo(changed));
    turn.current++;
    here.current = changed;
    stays.current = stay ? changed : null;
    setBusy("");
    setPage(changed);
  };
  // The same building with other automation or another service: the page stays, and only its numbers change
  // `first` is what has to be written down before the new numbers can come
  const refit = (change: Partial<Fit>, first?: () => Promise<unknown>) => {
    if (page.view !== "building") return;
    const typed = "amps" in change || "main" in change, // someone knows better than the listing
      { suite, space, whose } = want.current;
    // And what they typed for the whole building is its own. A suite's stays the suite's
    const its = "main" in change || ("amps" in change && !space && !(suite && whose === "suite"));
    const next = (want.current = { ...want.current, ...(its && { whose: null }), ...change });
    setKind(next.kind);
    setBy(next.by);
    setWants(next.wants);
    const { by, wants } = next;
    // Their number says nothing of other automation, so trying some of that isn't news about the client
    const told: Told = { ...("by" in change && { by }), ...("wants" in change && !("kind" in change) && { wants }) };
    run(
      READING.building,
      async () => (await first?.(), api.building(page.site, next)),
      (site) =>
        swap({
          ...page,
          fit: next,
          site,
          told: { ...page.told, ...told },
          read: typed ? null : page.read,
        }),
    );
  };
  // What somebody noted counts everywhere from now on, so every screen from before has old numbers
  const old = useRef(new Set<Page>());
  const [news, setNews] = useState(0);
  const [notes, setNotes] = useState(0); // how many buildings that is by now
  useEffect(
    () =>
      void api.noted().then(
        (n) => setNotes(n.length),
        () => {},
      ),
    [news],
  );
  const learned = () => ((old.current = new Set(trail.current.values())), setNews((n) => n + 1));
  // The amps of the whole building go into every search, or out of them again. They come from what was typed last, which
  // the page may still be working out
  const jot = (on: boolean) => {
    if (page.view !== "building") return;
    const { lon, lat } = page.site,
      { volts, space, main, amps } = want.current,
      all = space ? main : amps,
      note = page.site.service!.noted;
    if (on && !all) return;
    const change: Partial<Fit> = space ? { main: null } : { amps: null };
    // Taken back, nothing of the note stays, not even its volts
    refit(on ? change : { ...change, ...(volts === note?.volts && { volts: null }) }, async () => {
      await (on
        ? api.jot([{ lon, lat, amps: all!, volts, source: page.read?.quote ? "listing" : undefined }])
        : api.strike({ lon, lat }));
      setSaved(await api.saved()); // a saved one goes by the note as well
      learned();
    });
  };
  // Buildings for a need. Changing it on the list keeps the page, and only its rows change
  const find = (need: Need, message?: Message) => {
    const was = page.view === "find" ? page : null;
    needed.current = need;
    setKind(need.kind);
    setBy(need.by);
    setWants(need.wants);
    setFloor(need.sqft);
    run(
      READING.find,
      () => api.find(need),
      (matches) => (was ? swap({ ...was, need, matches }) : show({ view: "find", need, matches, message })),
    );
  };
  // A broker's own list. It opens empty, or with the last one still typed in, and ranks on the same page
  // `stay` is for a change to the ranking in front of them
  const rank = (text: string, change: Partial<Asked> = {}, stay = false) => {
    const was = page.view === "ranked" ? page : null;
    const runs = (asked.current = { ...(was ? asked.current : { ...client, need: null }), ...change });
    setKind(runs.kind);
    setBy(runs.by);
    setWants(runs.wants);
    if (!stay) remember(text);
    run(
      READING.ranked,
      () => api.rank(text, runs),
      (roster) => {
        const next: Page = { view: "ranked", from: was?.from, ...runs, text, roster };
        if (was) swap(next, stay);
        else show(next);
      },
    );
  };
  // Everything one owner has. Other automation, another month or more floor keeps the page
  const openOwner = (id: number, change: Partial<Asked> = {}) => {
    const was = page.view === "owner" ? page : null,
      from = page.view === "building" ? page : null,
      searched = from?.from === "find" ? (needed.current?.sqft ?? null) : null;
    const runs = (asked.current = {
      ...(was ? asked.current : { ...client, need: from?.fit.space ?? searched }),
      ...change,
    });
    setKind(runs.kind);
    setBy(runs.by);
    setWants(runs.wants);
    const under = clientOf(runs);
    run(
      READING.owner,
      () => api.holds(id, runs),
      (held) =>
        was
          ? swap({ ...was, ...under, held })
          : show({ view: "owner", ...under, held, came: from && { lon: from.site.lon, lat: from.site.lat } }),
    );
  };
  const openLine = (r: Answered) =>
    openBuilding(r, {
      ...(page.view === "ranked" ? clientOf(page) : client),
      amps: r.amps,
      volts: r.volts,
      space: r.space,
      main: r.main,
      suite: r.suite || null,
      whose: r.whose,
    });
  const openSaved = (s: Saved) =>
    s.building
      ? openBuilding(s, {
          ...client,
          ...{ amps: s.amps, volts: s.volts, space: s.space, main: s.main, suite: s.suite, whose: s.whose },
        })
      : open(
          { id: s.site, lon: s.lon, lat: s.lat },
          { kind: s.kind, sqft: s.sqft, mw: s.own_mw ? s.mw : null, where: null },
        );
  const scout = (a: Ask) =>
    run(
      READING.list,
      () => api.scout(a),
      (found) => show({ view: "list", ask: a, found }),
    );
  const goTo = (view: "start" | "land" | "saved") =>
    page.view === view
      ? stage.current?.map.home()
      : page.from === view
        ? history.back()
        : show(view === "saved" ? { view, ...client } : { view });
  // The saved ones side by side, with other automation or another month
  const line = (change: Partial<Client>) => {
    if (page.view !== "saved") return;
    const { kind: _, ...told } = change;
    const next = { ...page, ...change, told: { ...page.told, ...told } };
    setKind(next.kind);
    setBy(next.by);
    setWants(next.wants);
    swap(next);
  };
  const back = () => (page.from ? history.back() : show({ view: "start" }));
  // A list, or the flyers of several buildings, go to the page that ranks them. One flyer is read like a listing
  const toList = (text = "") => show({ view: "ranked", ...client, need: null, text, roster: null });
  const take = (files: File[]) => {
    if (!facts || !files.length) return;
    setFiles(files);
    if (page.view === "ranked") return;
    if (files.length > 1 || !api.isFlyer(files[0])) toList();
    else if (page.view !== "start") goTo("start");
  };
  // The map keeps one set of handlers for good, so it always calls the newest of these
  // A month or a service someone sets on a building or the saved ones is their client's, so the list they go back to
  // takes it on
  const carry = useRef<Told | null>(null);
  useEffect(() => {
    const said = carry.current;
    carry.current = null;
    const was = page.view === "find" ? page.need : "by" in page ? page : null,
      aged = old.current.has(page); // until its new answer takes its place
    if (aged && page.view === "building") refit({});
    if (!was || !(aged || Object.entries(said ?? {}).some(([k, v]) => was[k as keyof Told] !== v))) return;
    if (page.view === "find") find({ ...page.need, ...said });
    if (page.view === "ranked" && page.roster) rank(page.text, said ?? {}, true);
    else if (page.view === "ranked") (settle({ ...page, ...said }), swap({ ...page, ...said }));
    if (page.view === "saved") line(said ?? {});
    if (page.view === "owner") openOwner(page.held.id, said ?? {});
  }, [page]);
  // A client who wants "10 acres near Reno, 5 MW" has a plant in mind that fits on them
  const plotFor = ({ kind: runs, wants, where, sqft }: Message): Ask => ({
    kind: runs ?? kind,
    sqft: Math.min(Math.max(sqft ?? ask.sqft, facts!.min_sqft), facts!.max_sqft),
    mw: wants ? Math.round(carries(ampsIn(wants)) * 10) / 10 : null,
    where,
  });
  const act = useRef({
    site: (_: number) => {},
    spot: (_: number, __: number) => {},
    building: (_: { lon: number; lat: number }) => {},
    back: () => {},
    take: (_: File[]) => {},
  });
  act.current = {
    back,
    take,
    building: openBuilding,
    site: (id) => {
      const match = page.view === "find" && page.matches.picks.find((b) => b.id === id);
      if (match) return openMatch(match);
      const line = page.view === "ranked" && page.roster?.rows.find((r) => r.at === id);
      if (line && line.how !== "lost") return openLine(line);
      const own = page.view === "owner" && page.held.all.find((b) => b.id === id);
      if (own) return openOwn(own);
      const row = page.view === "saved" && saved.find((s) => s.id === id);
      if (row) openSaved(row);
      else open({ id });
    },
    spot: (lon, lat) => {
      setClicked({ lon, lat, near: null });
      api.place(lon, lat).then(
        ({ name }) => setClicked((c) => (c && c.lon === lon && c.lat === lat ? { ...c, near: name ?? "" } : c)),
        () => {},
      );
    },
  };

  // ---------- once, at the start ----------

  useEffect(() => {
    let s: Stage | null = null;
    const fit = () => s?.inset(wide() ? PANEL : 0);
    const moved = () => {
      const seen = trail.current.get(history.state),
        was = here.current;
      if ((was.view === "building" || was.view === "saved") && was.told && was.from === seen?.view) {
        carry.current = was.told;
        was.told = undefined;
      }
      if (seen) land(seen);
      else restore();
    };
    const key = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented || (e.target as HTMLElement).matches("input, select, textarea"))
        return;
      if (here.current.view === "start") stage.current?.map.home();
      else if (!stage.current?.plan.visit(-1)) act.current.back();
    };
    // A file can be dropped anywhere. Without this the window would open it instead of the app
    const over = (e: DragEvent) => {
      const file = !!e.dataTransfer?.types.includes("Files");
      if (file) e.preventDefault();
      setHeld(file && e.type === "dragover");
      return file;
    };
    const drop = (e: DragEvent) => over(e) && act.current.take([...e.dataTransfer!.files]);
    const away = (e: DragEvent) => !e.relatedTarget && setHeld(false);
    try {
      s = stage.current = new Stage(host.current!, {
        onSite: (id) => act.current.site(id),
        onSpot: (lon, lat) => act.current.spot(lon, lat),
        onBuilding: (at) => act.current.building(at),
        onClose: setClose,
      });
      s.map.load().catch(() => setProblem("The map files didn't load. Restart Pop Rocks."));
      api.sites().then(
        ({ ids, at }) => (s!.map.addSites(ids, at), setDotted(true)),
        () => {},
      );
    } catch {
      setNoMap(true); // the list and the reports still work without it
    }
    fit();
    history.replaceState(`${performance.timeOrigin} start`, "");
    trail.current.set(history.state, here.current);
    window.addEventListener("resize", fit);
    window.addEventListener("popstate", moved);
    window.addEventListener("keydown", key);
    window.addEventListener("dragover", over);
    window.addEventListener("drop", drop);
    window.addEventListener("dragleave", away);
    api.start().then(
      (f) => {
        setFacts(f);
        setAsk((a) => ({ ...a, ...f.default }));
        setKind(f.indoors);
        if (location.search) restore();
      },
      (e) => setProblem(e.message),
    );
    api.saved().then(setSaved, () => {});
    return () => {
      window.removeEventListener("resize", fit);
      window.removeEventListener("popstate", moved);
      window.removeEventListener("keydown", key);
      window.removeEventListener("dragover", over);
      window.removeEventListener("drop", drop);
      window.removeEventListener("dragleave", away);
      s?.dispose();
    };
  }, [land, restore]);

  // ---------- what the map shows ----------

  const { view } = page;

  // The map shows buildings, unless someone is looking for open land
  const compared = page.view === "saved" && saved.some((s) => s.building);
  const ranked = page.view === "ranked" && !!page.roster?.rows.some((r) => r.how !== "lost");
  const onLand = view === "land" || view === "list" || view === "site";
  useEffect(() => stage.current?.map.show(onLand ? "land" : "floor"), [onLand]);
  useEffect(() => {
    let live = true;
    api.skyline(kind).then(
      (s) => live && setSky(s),
      () => {},
    );
    stage.current?.map.floor.show(kind).catch(() => {});
    return () => void (live = false);
  }, [kind, news]);

  // The dots answer while the plant is still being sized
  useEffect(() => {
    let live = true;
    const wait = setTimeout(
      () =>
        api.check(ask).then(
          (c) => live && setCheck(c),
          () => {},
        ),
      70,
    );
    return () => {
      live = false;
      clearTimeout(wait);
    };
  }, [ask]);
  useEffect(() => void (check && dotted && stage.current?.map.setLevels(check.levels)), [check, dotted]);

  const seen = useRef(false);
  useEffect(() => {
    const s = stage.current;
    if (!s || (!seen.current && page.view === "start")) return;
    seen.current = true;
    if (page.view === "site" || page.view === "building") return s.enter(page.site);
    s.leave();
    const rings =
      page.view === "list"
        ? page.found.picks
        : page.view === "find"
          ? page.matches.picks.map((b) => ({ ...b, level: RING[b.says] }))
          : page.view === "ranked"
            ? (page.roster?.rows ?? []).flatMap((r) =>
                r.how === "address" || r.how === "street"
                  ? { ...r, id: r.at, name: r.street || r.name, level: ringOf(r.service.share) }
                  : [],
              )
            : page.view === "owner"
              ? page.held.all.map((b) => ({ ...b, level: ringOf(b.share) }))
              : page.view === "saved"
                ? saved.map((s) => {
                    const b = beside.find((b) => b.ids.includes(s.id));
                    return b && !("gone" in b) ? { ...s, level: ringOf(b.service.share) } : s;
                  })
                : [];
    s.map.setRings(rings);
    const where = page.view === "list" ? page.ask.where : null;
    const spots = page.view === "find" && !rings.length && page.need.where ? [page.need.where] : rings;
    if (page.view === "owner") s.map.frame(rings, 40);
    else if (page.view === "saved" || (page.view === "ranked" && rings.length))
      s.map.frame(rings, page.view === "saved" ? 500 : 14);
    else if (page.view === "find" && spots.length) s.map.frame(spots, page.need.where?.states ? 260 : 14);
    else if (where) s.map.frame(rings.length ? rings : [where]);
    else s.map.home();
  }, [page, page.view === "saved" && saved, page.view === "saved" && beside]);

  // The states being searched get a darker outline
  useEffect(
    () => void stage.current?.map.showStates((view === "saved" ? null : ask.where?.states) ?? []),
    [ask.where, view, dotted],
  );

  // The day chart covers the bottom of the blueprint, by more on some screens than others
  useEffect(() => {
    const deck = document.querySelector<HTMLElement>(".deck"),
      host_ = host.current;
    if (!deck || !host_) return;
    const watch = new ResizeObserver(() =>
      stage.current?.inset(
        wide() ? PANEL : 0,
        Math.max(0, host_.getBoundingClientRect().bottom - deck.getBoundingClientRect().top),
      ),
    );
    watch.observe(deck);
    return () => watch.disconnect();
  }, [page]);

  useEffect(() => void stage.current?.map.follow(clicked ? card.current : null, clicked ?? undefined), [clicked]);
  // A plant with no power has no use for a roof full of panels either, so its chart shows the bare need
  const shown = useMemo(() => {
    if (page.view === "site" && isDark(page.site)) return { ...moment, solar: false, battery: false, bigger: false };
    // Nor does a floor its own service already runs need a bigger one
    return page.view === "building" && page.site.energy.big_mw ? moment : { ...moment, bigger: false };
  }, [page, moment]);
  useEffect(() => void stage.current?.plan.set(shown), [shown]);

  // A new screen starts at its heading, or where it was left
  useEffect(() => {
    const title = panel.current?.querySelector<HTMLElement>("h1");
    document.title = page.view === "start" || !title ? "Pop Rocks" : `${title.textContent}, Pop Rocks`;
    const row = () => rowsOn(panel.current)[page.row ?? -1] ?? title;
    if (stays.current === page) {
      // Whoever changed a number is still working there, unless what they were on is gone
      const on = left.current;
      if (on && !on.isConnected) (on.matches(".pick") ? row() : title)?.focus({ preventScroll: true });
      return;
    }
    if (!page.from && page.view === "start" && page.scroll === undefined) return;
    title?.setAttribute("tabindex", "-1");
    // Coming back to a list picks up at the row that was opened, which lights its ring on the map too
    row()?.focus({ preventScroll: true });
    panel.current?.scrollTo(0, page.scroll ?? 0);
  }, [page]);

  // ---------- saving ----------

  const site = page.view === "site" || page.view === "building" ? page.site : null;
  const suite = page.view === "building" ? page.fit.suite : null; // when a broker's list named one
  const kept = useMemo(
    () =>
      site &&
      saved.find(
        (s) =>
          (site.id ? s.site === site.id : same(s, site)) &&
          s.sqft === site.sqft &&
          !!s.building === !!site.building &&
          // A saved building opens with whatever automation is picked then
          (!!s.building || (s.kind === site.kind && s.mw === site.mw)) &&
          (s.suite ?? null) === suite &&
          (s.amps ?? null) === (site.service?.known ? site.service.amps : null) &&
          (s.main ?? null) === (site.service?.main?.known ? site.service.main.amps : null) &&
          // One without amps of its own goes by the note, at whatever volts
          ((s.volts ?? 480) === (site.service?.volts ?? 480) || (!!site.service?.noted && !s.amps && !s.main)),
      ),
    [saved, site, suite],
  );
  // Whether it worked. When it didn't, the page says why
  const change = async (work: Promise<Saved[]>) => {
    setSaving(true);
    try {
      setSaved(await work);
      return true;
    } catch (e) {
      setProblem((e as Error).message);
      return false;
    } finally {
      setSaving(false);
    }
  };
  // One taken out by mistake can come back with its note
  const drop = async (ids: number[]) => {
    const was = await api.saved().catch(() => saved); // with a note that was still being typed a moment ago
    if (await change(forget(ids))) setDropped(was.filter((s) => ids.includes(s.id)));
  };
  const putBack = async () => {
    const again = async () => {
      let now = saved;
      for (const { id, saved_at, ...s } of [...dropped].reverse()) now = await api.save(s);
      return now;
    };
    if (await change(again())) setDropped([]);
  };
  // The page a client gets: the blueprint as a picture, then the whole report
  const toPaper = async () => {
    const paper = panel.current?.querySelector<HTMLImageElement>(".paper");
    if (paper && stage.current) {
      paper.src = stage.current.picture(1200, 440);
      await paper.decode().catch(() => {});
    }
    // On paper nothing can be opened, so the sources are
    const sources = panel.current?.querySelector<HTMLDetailsElement>(".sources"),
      open = sources?.open;
    if (sources) sources.open = true;
    print();
    if (sources) sources.open = !!open;
  };
  // A whole list of buildings, as one PDF. It is on the page while it is made, where nobody sees it
  const toBook: OnBook = (leaves, what, line, onPage) => {
    const pages = (made: Book) => lay(<BookPages book={made} facts={facts!} />);
    return onPaper("pop-rocks-client-book.pdf", onPage, async () => {
      const read = await bind(!!stage.current, leaves, what, line, onPage);
      return pages(await draw(stage.current, read, pages(read), onPage));
    });
  };
  // And the sheet for a tour of the saved ones
  const toTour: OnTour = (client, onPage) =>
    onPaper("pop-rocks-tour.pdf", onPage, async () =>
      lay(<TourPages tour={await plan(stage.current, client, onPage)} facts={facts!} />),
    );
  const lay = (pages: React.ReactNode) => (
    flushSync(() => setSheets(pages)),
    document.querySelector<HTMLElement>(".book")!
  );
  const making = useRef(false);
  const onPaper = async (file: string, onPage: OnPage, pages: () => Promise<HTMLElement>) => {
    if (making.current) throw new Error("Another PDF is still being made. Try again when it is done.");
    making.current = true;
    try {
      const laid = await pages();
      onPage("Making the PDF");
      await publish(laid, file);
    } finally {
      making.current = false;
      setSheets(null);
    }
  };
  // The same picture to keep, for an email or a slide
  const toPicture = (words: string[]) => {
    if (!stage.current) return setProblem("The picture needs 3D drawing, which is turned off here.");
    const a = document.createElement("a");
    a.href = stage.current.picture(1200, 675, words);
    a.download = `${words[0]}.jpg`;
    a.click();
  };
  const keep = () => {
    if (!site) return;
    if (kept) return drop([kept.id]);
    // Someone can press Save while the number they just typed is still loading, and that number is the one they mean
    const late = page.view === "building" && page.fit !== want.current;
    const now = late ? api.building(site, want.current) : Promise.resolve(site);
    // The same space saved before with other amps gives way to this one
    const older = (rows: Saved[], s: Site) =>
      rows.filter((o) => o.building && s.building && same(o, s) && o.sqft === s.sqft && (o.suite ?? null) === suite);
    change(
      now.then(async (s) => {
        const was = older(saved, s),
          note = [...was, ...older(dropped, s)].find((o) => o.note)?.note ?? null;
        const all = await put(s, note);
        return was.length ? forget(was.map((o) => o.id)) : all;
      }),
    ).then((ok) => ok && setDropped([]));
  };
  const put = ({ service, building, place, answer, ...s }: Site, note: string | null = null) =>
    api.save({
      name: [s.name, suite, place?.replace(/ \d{5}$/, "")].filter(Boolean).join(", "),
      ...{ lon: s.lon, lat: s.lat, site: s.id, kind: s.kind, sqft: s.sqft, mw: s.mw, own_mw: s.own_mw, score: s.score },
      level: answer.level,
      building: !!building,
      amps: service?.known ? service.amps : null,
      volts: service && service.volts !== 480 ? service.volts : null,
      space: building?.space ?? null,
      main: service?.main?.known ? service.main.amps : null,
      whose: (page.view === "building" && want.current.whose) || null,
      suite,
      note,
    });

  return (
    <>
      <div className="app" data-view={view}>
        <div className="scene" ref={host} />
        {!site && !noMap && close !== "far" && (
          <button className="wide" onClick={() => stage.current?.map.home()}>
            Whole country
          </button>
        )}
        <main className={held ? "panel held" : "panel"} ref={panel} aria-busy={!!busy}>
          <header className="top">
            <button className="brand" onClick={() => goTo("start")} aria-label="Pop Rocks, start over">
              <img src="./wordmark.svg" alt="Pop Rocks" height="26" />
            </button>
            {view === "saved" ? (
              <button className="quiet" onClick={back}>
                Close
              </button>
            ) : (
              (saved.length > 0 || notes > 0) && (
                <button className="quiet" onClick={() => goTo("saved")}>
                  {saved.length ? `Saved, ${saved.length}` : "Saved"}
                </button>
              )
            )}
          </header>
          {noMap && (
            <p className="problem">
              3D drawing is turned off here, so the map and blueprint can't show. The site list and reports still work.
            </p>
          )}
          {problem && view !== "ranked" && (
            <p className="problem" role="alert">
              {problem}
            </p>
          )}
          {facts && view === "start" && (
            <StartPanel
              facts={facts}
              kind={kind}
              sky={sky}
              busy={busy}
              heard={heard}
              onHeard={setHeard}
              client={client}
              onForget={() => (setBy(null), setWants(null), setFloor(USUAL_FLOOR))}
              onKind={setKind}
              onLook={look}
              onBuilding={(at, told, read) => openBuilding(at, told && { ...told, by, wants }, read)}
              onPlace={(where) => find({ ...client, sqft: floor, where })}
              onNeed={(m) =>
                find({ kind: m.kind ?? kind, by: m.by, wants: m.wants, sqft: m.sqft ?? floor, where: m.where }, m)
              }
              onOwner={openOwner}
              onLand={(said) => (said && setAsk(plotFor(said)), goTo("land"))}
              onList={(text) => (text ? rank(text) : toList(remembered()))}
              files={files}
              onTaken={() => setFiles([])}
              onFiles={take}
            />
          )}
          {facts && page.view === "ranked" && (
            <RankedList
              facts={facts}
              text={page.text}
              runs={{ ...clientOf(page), need: page.need }}
              asked={asked.current}
              found={page.roster}
              busy={busy === READING.ranked}
              problem={problem}
              files={files}
              onTaken={() => setFiles([])}
              onRank={rank}
              onAsk={(change) => rank(page.text, change, true)}
              onOpen={openLine}
              onLight={(id) => stage.current?.map.light(id)}
              onBook={toBook}
              onLearned={() => {
                learned();
                api.saved().then(setSaved, () => {}); // a saved one goes by the note as well
                rank(page.text, {}, true); // and so does another row about the same building
              }}
              onBack={() => goTo("start")}
            />
          )}
          {facts && view === "land" && (
            <LandPanel
              facts={facts}
              ask={ask}
              check={check}
              busy={busy}
              onAsk={setAsk}
              onLook={look}
              onGo={scout}
              onSpot={(p) => open({ lon: p.lon, lat: p.lat }, { ...ask, where: p })}
              onBack={() => goTo("start")}
            />
          )}
          {facts && view === "list" && (
            <Results
              facts={facts}
              found={page.found}
              ask={page.ask}
              onOpen={(id) => open({ id })}
              onLight={(id) => stage.current?.map.light(id)}
              onChange={() => goTo("land")}
            />
          )}
          {facts && page.view === "find" && (
            <Finder
              facts={facts}
              need={page.need}
              asked={needed.current!}
              found={page.matches}
              message={page.message}
              heard={heard}
              onHeard={setHeard}
              onNeed={(change) => find({ ...needed.current!, ...change })}
              onOpen={openMatch}
              onLight={(id) => stage.current?.map.light(id)}
              backTo={page.from === "building" ? "Back to the building" : "Start over"}
              onBack={() => (page.from === "building" ? back() : goTo("start"))}
              onLand={() => goTo("land")}
            />
          )}
          {facts && page.view === "owner" && (
            <OwnerPage
              facts={facts}
              held={page.held}
              asked={asked.current}
              heard={heard}
              onHeard={setHeard}
              onAsk={(change) => openOwner(page.held.id, change)}
              onOpen={(id) => openOwn(page.held.all.find((b) => b.id === id)!)}
              came={(page.came && page.held.all.find((b) => same(b, page.came!))) || null}
              onLight={(id) => stage.current?.map.light(id)}
              backTo={page.from === "building" ? "Back to the building" : "Start over"}
              onBack={() => (page.from === "building" ? back() : goTo("start"))}
            />
          )}
          {facts && page.view === "saved" && (
            <SavedSites
              facts={facts}
              rows={saved}
              client={clientOf(page)}
              onClient={line}
              onOpen={openSaved}
              onBuilding={openBuilding}
              news={news}
              onForget={drop}
              dropped={dropped}
              onPutBack={putBack}
              onNote={(ids, words) => change(api.note(ids, words))}
              onPower={(ids, said) => change(api.power(ids, said).then((s) => (learned(), s)))}
              onLight={(id) => stage.current?.map.light(id)}
              found={beside}
              onFound={setBeside}
              onBook={toBook}
              onTour={toTour}
            />
          )}
          {facts && page.view === "building" && (
            <BuildingReport
              // A box somebody typed in never outlives its building
              key={[page.site.lon, page.site.lat, suite].join()}
              onOpen={(at) => openBuilding(at)}
              onOwner={openOwner}
              onFind={() => find({ ...clientOf(page.fit), sqft: page.site.sqft, where: near(page.site) })}
              site={page.site}
              suite={suite}
              asked={want.current}
              read={page.read ?? null}
              facts={facts}
              moment={shown}
              kept={!!kept}
              saving={saving}
              backTo={BACK[page.from ?? "start"]}
              onBack={back}
              onKeep={keep}
              note={kept?.note ?? ""}
              noteOf={kept?.id ?? null}
              onNote={(words) => change(api.note([kept!.id], words))}
              onFocus={(s) => stage.current?.plan.focus(s)}
              onMoment={setMoment}
              onFit={refit}
              onJot={jot}
              onPrint={toPaper}
              onPicture={toPicture}
            />
          )}
          {facts && page.view === "site" && site && (
            <SiteReport
              site={site}
              facts={facts}
              moment={shown}
              kept={!!kept}
              saving={saving}
              backTo={BACK[page.from ?? "start"]}
              onBack={back}
              onKeep={keep}
              onFocus={(s) => stage.current?.plan.focus(s)}
              onNear={() => scout({ ...page.ask, where: near(site) })}
              onOpen={(id) => open({ id }, page.ask)}
            />
          )}
        </main>
        <p className="working" role="status" data-on={!!busy && view !== "start"}>
          {busy}
        </p>
        {site && !noMap && (
          <Deck site={site} moment={shown} onMoment={setMoment} onLook={(w) => stage.current?.plan.look(w)} />
        )}
        {!site &&
          !noMap &&
          (onLand ? (
            <LandLegend check={check} rings={view === "list"} close={close === "close" || close === "roofs"} />
          ) : (
            <FloorLegend
              sky={sky}
              near={close}
              rings={view === "find" ? NEED : ranked || compared || view === "owner" ? FLOOR : null}
            />
          ))}
        <div hidden>
          <div className="spot" ref={card}>
            {clicked && (
              <div>
                <strong>{clicked.near || `${clicked.lat.toFixed(3)}, ${clicked.lon.toFixed(3)}`}</strong>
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
      {sheets}
    </>
  );
}

// What the ring on the map says about a building in a search: it runs all of the need, it might, or it falls short
const rowsOn = (panel: HTMLElement | null) => [...(panel?.querySelectorAll<HTMLElement>("button.pick") ?? [])];
const RING = { runs: "yes", just: "half", lease: "half", some: "short" } as const;
const NEED = ["Runs all of it", "Might, if the amps or the lease allow", "Falls short"];
// And about one in a broker's own list, where the whole floor is the question
const ringOf = (share: number): "yes" | "half" | "short" => (isAll(share) ? "yes" : share >= 0.5 ? "half" : "short");
const FLOOR = ["Runs the whole floor", "Runs half of it or more", "Runs less than half"];

// What the columns, dots and outlines mean
function FloorLegend({ sky, near, rings }: { sky: Skyline | null; near: Near; rings: string[] | null }) {
  if (!sky) return null;
  if (rings)
    return (
      <div className="legend small">
        <ul className="one">
          <li className="ring yes">{rings[0]}</li>
          <li className="ring half">{rings[1]}</li>
          <li className="ring short">{rings[2]}</li>
        </ul>
        <MapCredit />
      </div>
    );
  const all = sky.floor.reduce((a, b) => a + b, 0) / 1000;
  const billion = (v: number) => `${v.toFixed(1)} billion sq ft`;
  return (
    <div className="legend">
      <ul className="one">
        <li className="lit">Its power could run{near === "far" && `, ${billion(all * sky.share)}`}</li>
        <li className="plain">It could not{near === "far" && `, ${billion(all * (1 - sky.share))}`}</li>
      </ul>
      {(near === "close" || near === "roofs") && (
        <ul>
          <li className="sub">Substation, bigger with voltage</li>
          <li className="plant">Power plant, bigger with output</li>
        </ul>
      )}
      <p>
        {near === "far"
          ? "A taller column means more big-building floor there. Click one to go down to its buildings."
          : near !== "roofs"
            ? "Every dot is a building of 50,000 square feet or more. Click to go closer."
            : "These are the real outlines. Click a building to open it."}
      </p>
      <MapCredit />
    </div>
  );
}

const near = (s: Site): Place => ({ kind: "spot", label: s.name, sub: "", lon: s.lon, lat: s.lat });

function LandLegend({ check, rings, close }: { check: Check | null; rings: boolean; close: boolean }) {
  const counts: [string, number, string][] = check
    ? [
        ["yes", check.powered, "likely yes"],
        ["maybe", check.maybe, "possibly"],
        ["no", check.room - check.powered - check.maybe, "unlikely"],
        ["small", check.checked - check.room, "too small"],
      ]
    : [];
  return (
    <div className="legend">
      {counts.length > 0 && (
        <ul>
          {counts.map(
            ([level, n, says]) =>
              n > 0 && (
                <li key={level} className={level}>
                  {count(n)} {says}
                </li>
              ),
          )}
        </ul>
      )}
      {close && (
        <ul>
          <li className="sub">Substation, bigger with voltage</li>
          <li className="plant">Power plant, bigger with output</li>
        </ul>
      )}
      <p>
        {rings ? "Rings are your best sites. " : "Each dot is an open, flat site near strong wires. "}
        {close
          ? "Click a dot, or any other spot, to check it."
          : "The ground is greener where the grid is stronger. Zoom in to see the wires, or click anywhere to check that spot."}
      </p>
      <MapCredit />
    </div>
  );
}
