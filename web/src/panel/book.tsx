import { useEffect, useId, useRef, useState } from "react";
import * as api from "../api";
import type { Asked, Compared, Fit, Fix, Site, Start } from "../api";
import { ampsAt, askedOf, count, inFull, isAll, miles, percent, spell, tight, toYou } from "../format";
import type { Mark } from "../three/map";
import type { Stage } from "../three/stage";
import { MADE, MAP, unsure } from "./building";
import { Reach, robots } from "./parts";

// A client's own copy of a list: one PDF with a map, the ranking and a page for every building. The owners' names and
// the notes stay out of it, since those are the broker's, so a building is called what `shown` says and nothing else

export const PAGES = 20; // the rest of a long list is in the ranking only
// A letter page inside its margins, in pixels on a screen. The style has the same size
const WIDE = 718,
  TALL = 960,
  AROUND = 26, // the space above and below a picture
  LEAST = 190; // how tall the map has to be

// One building of the list, and what its page shows once that is drawn
export type Leaf = {
  name: string;
  at: { lon: number; lat: number } | null; // nothing when it isn't on the map
  fit: Fit;
  row: Pick<Compared, "place" | "building" | "service" | "day"> & {
    outside: Compared["outside"] | null;
    share_of?: number | null;
    listed?: number | null;
  };
};
type Page = { site: Site; picture: string };
export type Book = {
  asked: Asked;
  line: string;
  map: string | null; // nothing where there is none to draw
  tight: boolean; // whether closer rows keep the ranking on one page
  leaves: (Leaf & { page: Page | null })[];
};
export type OnPage = (says: string) => void; // it throws once nobody is waiting for the book any more

// Reads one building after another. The pictures come after that, because what a page says decides how much room it has
export async function bind(pictures: boolean, leaves: Leaf[], asked: Asked, line: string, onPage: OnPage) {
  const paged = leaves.filter((l) => l.at).slice(0, PAGES),
    read = new Map<Leaf, Page>();
  for (const [i, leaf] of paged.entries()) {
    onPage(`Reading building ${i + 1} of ${paged.length}`);
    read.set(leaf, { site: await api.building(leaf.at!, leaf.fit), picture: "" });
  }
  const book: Book = {
    asked,
    line,
    map: pictures && leaves.some((l) => l.at) ? "" : null,
    tight: false,
    leaves: leaves.map((l) => ({ ...l, page: read.get(l) ?? null })),
  };
  return book;
}

// Draws every blueprint as tall as its page has room for, so nothing runs over the edge and no label gets cut off. The
// map stays on the screen meanwhile
export async function draw(stage: Stage | null, book: Book, paper: HTMLElement, onPage: OnPage): Promise<Book> {
  if (!stage || book.map === null) return book;
  const pages = [...paper.querySelectorAll(".leaf")].map((leaf) => {
    const left = leaf.getBoundingClientRect().bottom - leaf.lastElementChild!.getBoundingClientRect().bottom;
    return Math.min(Math.max(left - AROUND, 150), 380);
  });
  const cover = paper.querySelector<HTMLElement>(".cover")!,
    left = () => TALL - cover.offsetHeight - AROUND;
  const wide = left();
  cover.classList.add("tight");
  const most = wide < LEAST ? left() : wide,
    tight = wide < LEAST && most >= LEAST,
    map = most < LEAST ? 335 : Math.min(most, 420); // a long table goes on over the page anyway
  cover.classList.remove("tight");
  const leaves = [];
  let i = 0;
  for (const leaf of book.leaves) {
    if (leaf.page) {
      onPage(`Drawing page ${i + 1} of ${pages.length}`);
      await new Promise((done) => setTimeout(done, 30)); // so the button can say so, and a click gets through
      const tall = pages[i++],
        w = Math.max(1200, (500 * WIDE) / tall); // the labels need 500 pixels from top to bottom
      const picture = stage.drawing(leaf.page.site, Math.round(w), Math.round((w * tall) / WIDE));
      leaves.push({ ...leaf, page: { ...leaf.page, picture } });
    } else leaves.push(leaf);
  }
  const marks = leaves.flatMap(({ at, row }, i): Mark[] =>
    at ? [{ ...at, no: i + 1, level: levelOf(row.service.share), place: row.place }] : [],
  );
  return { ...book, tight, leaves, map: stage.atlas(marks, 1200, Math.round((1200 * map) / WIDE)) };
}
export const levelOf = (share: number) => (isAll(share) ? "yes" : share >= 0.5 ? "half" : "short");

// Puts it on paper: as a file in the desktop app, and through the browser's own print window anywhere else
declare global {
  interface Window {
    popRocks?: { savePdf: (name: string) => Promise<boolean> };
  }
}
export async function publish(paper: HTMLElement, file: string) {
  const was = document.title,
    own = paper.querySelector("h1")!.textContent!; // a PDF is called what its page is called
  document.title = own;
  try {
    await Promise.all([...paper.querySelectorAll("img")].map((i) => i.decode().catch(() => {})));
    if (window.popRocks) await window.popRocks.savePdf(file);
    else
      await new Promise((done) => {
        window.addEventListener("afterprint", done, { once: true });
        print();
      });
  } finally {
    if (document.title === own) document.title = was; // they may be on another page by now
  }
}

// What goes under the title is theirs, and stays on this computer for the next one
const LINE = "pop-rocks-book-line";
export type OnBook = (leaves: Leaf[], what: Asked, line: string, onPage: OnPage) => Promise<void>;
type MakerProps = {
  count: number; // the buildings in it
  paged: number; // how many of them are on the map, so they can have a page
  aside?: string; // what is left out
  busy: boolean; // while a new answer is on its way
  onMake: (line: string, onPage: OnPage) => Promise<void>;
};
export function BookMaker({ count: all, paged, aside, busy, onMake }: MakerProps) {
  const [line, setLine] = useState(() => localStorage.getItem(LINE) ?? "");
  const id = useId();
  if (!paged) return null;
  const make = (onPage: OnPage) => (localStorage.setItem(LINE, line), onMake(line.trim(), onPage));
  return (
    <Maker title="A book for your client" button="Make the book" busy={busy} onMake={make}>
      <p>
        One PDF with a map, {all === 1 ? "the numbers" : "this ranking"} and a page with the blueprint for{" "}
        {paged > PAGES ? `the first ${PAGES} buildings` : all === 1 ? "the building" : "each building"}. The owners and
        your notes stay out of it.
        {paged < all &&
          ` ${said(all - paged)} of them ${all - paged === 1 ? "isn't on the map, so it only gets a line" : "aren't on the map, so they only get a line"} in the ranking, by address or by town.`}
        {aside && ` ${aside}`}
      </p>
      <label htmlFor={id}>Under the title</label>
      <input
        id={id}
        type="text"
        value={line}
        maxLength={120}
        placeholder="Prepared for Acme Robotics by Dana Lee"
        onChange={(e) => setLine(e.target.value)}
      />
    </Maker>
  );
}

// One PDF to make. Its button says how far it is
export type PressProps = {
  title: string;
  button: string;
  busy: boolean;
  onMake: (onPage: OnPage) => Promise<void>;
  children: React.ReactNode;
};
export function Maker({ title, button, busy, onMake, children }: PressProps) {
  const [says, setSays] = useState("");
  const [wrong, setWrong] = useState("");
  const [pressed, setPressed] = useState(false);
  const here = useRef(true);
  useEffect(() => ((here.current = true), () => void (here.current = false)), []);
  const start = () => {
    setWrong("");
    setSays("Reading the buildings");
    setPressed(true);
  };
  const make = async () => {
    const page = (says: string) => {
      if (!here.current) throw new Error("They went to another page");
      setSays(says);
    };
    await onMake(page).catch((e) => setWrong((e as Error).message));
    setSays("");
  };
  // Somebody who types a new date and presses right away wants the book for that date, so it waits for the answer
  useEffect(() => {
    if (pressed && !busy) (setPressed(false), void make());
  }, [pressed, busy]);
  return (
    <form className="maker" onSubmit={(e) => (e.preventDefault(), says || start())}>
      <h2>{title}</h2>
      {children}
      <button className="line" aria-disabled={!!says}>
        {says || button}
      </button>
      <p role="status" className="hush">
        {says}
      </p>
      {wrong && (
        <p className="problem" role="alert">
          {wrong}
        </p>
      )}
    </form>
  );
}

const SMALL = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"];
export const said = (n: number) => SMALL[n] ?? count(n);
const FROM = {
  typed: "",
  noted: "as noted by hand",
  share: "an even share",
  permit: "from a city permit",
  part: "or more, from a city permit",
  listing: "from its listing",
  contract: "from its power contract",
  least: "or more, from its power deal",
  meter: "from its meter",
  size: "a guess from its size",
};
// Where the whole building's amps come from, when a space gets its share of them
const WHOLE = {
  ...{ typed: "", share: "", size: "" },
  noted: " noted for it",
  permit: " on a city permit",
  part: " on a city permit",
  listing: " in its listing",
  contract: " in its power contract",
  least: " in its power deal",
  meter: " its meter points to",
};
const size = ({ building: b }: Leaf["row"]) => (b.space ? `${count(b.space)} of ${count(b.sqft)}` : count(b.sqft));
export const from = ({ service: { by, known, main, paper }, share_of }: Leaf["row"]) =>
  share_of
    ? `an even share of ${count(share_of)}`
    : main && by !== "size"
      ? `an even share of the ${count(main.amps)}${WHOLE[by]}${paper}`
      : `${FROM[by]}${known ? "" : paper}`;

export function BookPages({ book, facts }: { book: Book; facts: Start }) {
  const { leaves, asked } = book,
    n = leaves.length,
    plant = facts.plants.find((p) => p.id === asked.kind)!,
    guessed = leaves.filter((l) => l.row.service.by === "size").length,
    part = leaves.some((l) => l.row.building.space);
  const seeks = [asked.need && `${count(asked.need)} square feet`, asked.wants && inFull(asked.wants)]
    .filter(Boolean)
    .join(" and ");
  // Several suites can be in one building
  const spots = new Set(leaves.map((l) => (l.at ? `${l.at.lon},${l.at.lat}` : l))).size,
    what = spots < n ? "space" : "building";
  return (
    <div className="book">
      <section className={book.tight ? "cover tight" : "cover"}>
        <h1>
          {said(n)} {n === 1 ? what : `${what}s`} for {plant.one}
        </h1>
        {book.line && <p className="for">{book.line}</p>}
        <p>
          {seeks && `Looking for ${seeks}. `}
          {asked.by && `To be running by ${spell(asked.by)}. `}
          {new Date().toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })}
        </p>
        {book.map && <img src={book.map} alt="" />}
        {book.map !== null && <Marks />}
        <table>
          <thead>
            <tr>
              <th colSpan={2}>Building</th>
              <th>Square feet</th>
              <th>Electrical service</th>
              <th>{part ? "Space" : "Floor"} its power runs</th>
              {asked.by && <th>By {spell(asked.by)}</th>}
            </tr>
          </thead>
          <tbody>
            {leaves.map(({ name, at, row }, i) => (
              <tr key={i}>
                <td>{i + 1}</td>
                <td>
                  <strong>{name}</strong>
                  <small>
                    {row.place}
                    {!at && ". It isn't on the map yet, so it has no page"}
                  </small>
                </td>
                <td>
                  {size(row)}
                  {row.listed && <small>{count(row.listed)} in the listing</small>}
                </td>
                <td>
                  {tight(ampsAt(row.service.amps, row.service.volts, asked.wants))}
                  <small>{from(row)}</small>
                </td>
                <td>
                  {percent(row.service.share)}
                  <i>
                    <b style={{ width: `${row.service.share * 100}%` }} />
                  </i>
                </td>
                {asked.by && <td>{row.day ? percent(row.day.share) : ""}</td>}
              </tr>
            ))}
          </tbody>
        </table>
        <div className="read">
          <h2>How to read this</h2>
          <p>
            The percentage is how much of the {part ? "space in the table its" : "floor a building's own"} electrical
            service could run as {plant.one}
            {n > 1 && !asked.by && ", and the easiest one comes first"}.{" "}
            {asked.wants && `All of it takes the ${asked.wants} you asked for. `}
            {asked.by &&
              `The column for ${spell(asked.by)} counts on a bigger service where there is time to get one, ${n > 1 ? "and the list goes by that column" : "as its page tells"}. `}
            {n > 1 &&
              leaves.some((l) => l.row.day?.ask) &&
              "Where there is time, its page says by when to ask for it. "}
            {guessed > 0 &&
              `For ${guessed === n ? (n === 1 ? "this building" : "all of them") : `${said(guessed).toLowerCase()} of them`} the service is a guess from the building's size, so ask for the number on the main switchgear before counting on it. `}
            {!asked.wants && robots(asked.kind)}
          </p>
          <p>
            {leaves.some((l) => l.row.listed) &&
              "Square feet are what the roof covers on the map, and the percentages go by that. "}
            {leaves.some((l) => l.at && !l.page) && `The first ${PAGES} on the map have a page of their own. `}
            {MADE} {MAP}.
          </p>
        </div>
      </section>
      {leaves.map((leaf, i) => leaf.page && <BuildingPage key={i} no={i + 1} leaf={leaf} page={leaf.page} />)}
    </div>
  );
}

// What the numbers on the map look like
export const Marks = () => (
  <p className="marks">
    <span className="yes">Runs all of it on the power it has</span>
    <span className="half">Runs half of it or more</span>
    <span className="short">Runs less than half</span>
  </p>
);

function BuildingPage({ no, leaf: { name, row }, page: { site, picture } }: { no: number; leaf: Leaf; page: Page }) {
  const service = site.service!,
    building = site.building!,
    { outside, day, listed, share_of } = row,
    short = service.short_amps > 0,
    it = building.space ? "that space" : "the floor";
  const facts = [
    ["Electrical service", `${count(service.amps)} amps at ${count(service.volts)} volts`],
    site.wants
      ? ["You ask for", askedOf(site.wants, service.need_amps, service.volts)]
      : [building.space ? "That space takes" : "The whole floor takes", `${count(service.need_amps)} amps`],
    day && !isAll(day.own) && [`Running by ${spell(day.by)}`, percent(day.share)],
    short && outside && ["More from the grid", outside.label],
    short && outside && ["Which usually takes", outside.wait],
    ["Under the roof", building.height ? `${Math.round(building.height * 3.281)} feet` : "Not mapped"],
    building.use && ["Marked on the map as", building.use],
    site.supply && ["Substation", `${miles(site.supply.mi)} ${site.supply.way}`],
    site.call.utility && [site.call.sure ? "Utility" : "Utility, most likely", site.call.utility],
  ].filter(Boolean) as [string, string][];
  const who = { utility: "The utility", landlord: "The landlord", electrician: "An electrician" };
  // How long it took others. A roof only has the middle one of them on record
  const took = ({ id, wait }: Fix) => {
    const says = wait?.months && wait.says.replace(/^About/, "about");
    if (!says) return "";
    if (id !== "roof") return ` That has taken others ${says}.`;
    const range = says.startsWith("about") ? "" : " depending on the state";
    return ` The middle project took ${says}${range}, and half took longer.`;
  };
  return (
    <section className="leaf">
      <h1>
        <span>{no}</span>
        {name}
      </h1>
      <p>
        {building.space ? `${count(building.space)} of its ${count(building.sqft)}` : count(building.sqft)} square feet
        in {row.place}
        {listed && `, going by the roof on the map. The listing says ${count(listed)}`}.{" "}
        <a href={`https://www.google.com/maps/@${site.lat},${site.lon},900m/data=!3m1!1e3`}>See it from above</a>
      </p>
      {picture && <img src={picture} alt="" />}
      <div className="two">
        <div>
          <h2>How much of {it} its power can run</h2>
          <strong>{percent(service.share)}</strong>
          <Reach service={service} />
          {day && <p>{tight(`${day.says} ${day.ask}`.trim())}</p>}
          {share_of ? (
            <p>
              This rests on an even share of the {count(share_of)} amps in the listing. The lease can promise more or
              less.
            </p>
          ) : (
            service.by !== "typed" && <p>{unsure(service)}</p>
          )}
          <p>{tight(toYou(site.answer.why))}</p>
        </div>
        <dl>
          {facts.map(([what, value]) => (
            <div key={what}>
              <dt>{what}</dt>
              <dd>{tight(value)}</dd>
            </div>
          ))}
        </dl>
      </div>
      {site.fixes!.length > 0 && (
        <div className="fixes">
          <h2>What would power the rest</h2>
          {site.fixes!.map((f) => (
            <p key={f.id}>
              <strong>
                {f.what}. Then {percent(f.share).toLowerCase()} of {it} runs.
              </strong>{" "}
              {tight(toYou(f.text))}
              {took(f)}
            </p>
          ))}
        </div>
      )}
      <div className="else">
        <h2>What else {building.space ? "that space" : "the building"} could run</h2>
        <ul>
          {site
            .others!.filter((o) => o.id !== site.kind)
            .map((o) => (
              <li key={o.id}>
                <span>{o.name}</span>
                <span>{percent(o.share)}</span>
                <i>
                  <b style={{ width: `${o.share * 100}%` }} />
                </i>
              </li>
            ))}
        </ul>
      </div>
      <div className="asks">
        <h2>What to ask</h2>
        {site.call.ask.map((g) => (
          <p key={g.who}>
            <strong>{who[g.who]}.</strong> {tight(g.ask.join(" "))}
          </p>
        ))}
      </div>
    </section>
  );
}
