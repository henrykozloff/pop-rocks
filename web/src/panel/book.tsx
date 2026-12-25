import { useEffect, useId, useRef, useState } from "react";
import * as api from "../api";
import type { Asked, Compared, Fit, Site, Start } from "../api";
import { count, isAll, miles, percent, spell, tight } from "../format";
import type { Mark } from "../three/map";
import type { Stage } from "../three/stage";
import { MADE, MAP, unsure } from "./building";
import { Reach, robots } from "./parts";

// A client's own copy of a list: one PDF with a map, the ranking and a page for every building. The owners' names and
// the notes stay out of it, since those are the broker's

export const PAGES = 20; // the rest of a long list is in the ranking only

// One building of the list, and what its page shows once that is drawn
export type Leaf = {
  name: string;
  at: { lon: number; lat: number } | null; // nothing when it isn't on the map
  fit: Fit;
  row: Pick<Compared, "place" | "building" | "service" | "day"> & { outside: Compared["outside"] | null };
};
type Page = { site: Site; picture: string };
export type Book = { asked: Asked; line: string; map: string; leaves: (Leaf & { page: Page | null })[] };

// Reads and draws one building after another, and says how far it is. The map stays on the screen meanwhile. `onPage`
// throws once nobody is waiting for it any more
export async function bind(
  stage: Stage | null,
  leaves: Leaf[],
  asked: Asked,
  line: string,
  onPage: (says: string) => void,
): Promise<Book> {
  const drawn = leaves.filter((l) => l.at).slice(0, PAGES),
    done = new Map<Leaf, Page>();
  for (const [i, leaf] of drawn.entries()) {
    const site = await api.building(leaf.at!, leaf.fit);
    onPage(`Drawing page ${i + 1} of ${drawn.length}`);
    done.set(leaf, { site, picture: stage?.drawing(site, 1200, 500) ?? "" });
  }
  const marks = leaves.flatMap(({ at, row }, i): Mark[] =>
    at ? [{ ...at, no: i + 1, level: levelOf(row.service.share) }] : [],
  );
  return {
    asked,
    line,
    map: marks.length && stage ? stage.atlas(marks, 1200, 560) : "",
    leaves: leaves.map((l) => ({ ...l, page: done.get(l) ?? null })),
  };
}
const levelOf = (share: number) => (isAll(share) ? "yes" : share >= 0.5 ? "half" : "short");

// Puts it on paper: as a file in the desktop app, and through the browser's own print window anywhere else
declare global {
  interface Window {
    popRocks?: { savePdf: (name: string) => Promise<boolean> };
  }
}
export async function publish(book: HTMLElement) {
  const was = document.title;
  document.title = book.querySelector("h1")!.textContent!; // a PDF is called what its page is called
  await Promise.all([...book.querySelectorAll("img")].map((i) => i.decode().catch(() => {})));
  if (window.popRocks) await window.popRocks.savePdf("pop-rocks-client-book.pdf");
  else
    await new Promise((done) => {
      window.addEventListener("afterprint", done, { once: true });
      print();
    });
  document.title = was;
}

// What goes under the title is theirs, and stays on this computer for the next one
const LINE = "pop-rocks-book-line";
export type OnBook = (leaves: Leaf[], what: Asked, line: string, onPage: (says: string) => void) => Promise<void>;
type MakerProps = {
  count: number; // the buildings in it
  paged: number; // how many of them are on the map, so they can have a page
  aside?: string; // what is left out
  onMake: (line: string, onPage: (says: string) => void) => Promise<void>;
};
export function BookMaker({ count: all, paged, aside, onMake }: MakerProps) {
  const [line, setLine] = useState(() => localStorage.getItem(LINE) ?? "");
  const [says, setSays] = useState("");
  const [wrong, setWrong] = useState("");
  const id = useId();
  const here = useRef(true);
  useEffect(() => ((here.current = true), () => void (here.current = false)), []);
  if (!paged) return null;
  const make = async () => {
    localStorage.setItem(LINE, line);
    setWrong("");
    setSays("Reading the buildings");
    const page = (says: string) => {
      if (!here.current) throw new Error("They went to another page");
      setSays(says);
    };
    await onMake(line.trim(), page).catch((e) => setWrong((e as Error).message));
    setSays("");
  };
  return (
    <form className="maker" onSubmit={(e) => (e.preventDefault(), says || make())}>
      <h2>A book for your client</h2>
      <p>
        One PDF with a map, {all === 1 ? "the numbers" : "this ranking"} and a page for{" "}
        {paged > PAGES ? `the first ${PAGES} buildings` : all === 1 ? "the building" : "each building"} with its
        blueprint. The owners and your notes stay out of it.{aside && ` ${aside}`}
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
      <button className="line" aria-disabled={!!says}>
        {says || "Make the book"}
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
const FROM = {
  typed: "",
  share: "an even share",
  permit: "from a city permit",
  part: "from a city permit, or more",
  listing: "from its listing",
  contract: "from its power contract",
  least: "from its power deal, or more",
  meter: "from its meter",
  size: "a guess from its size",
};
const amps = (n: number) => count(Math.round(n / 10) * 10);
const size = ({ building: b }: Leaf["row"]) => (b.space ? `${count(b.space)} of ${count(b.sqft)}` : count(b.sqft));

export function BookPages({ book, facts }: { book: Book; facts: Start }) {
  const { leaves, asked } = book,
    n = leaves.length,
    plant = facts.plants.find((p) => p.id === asked.kind)!,
    guessed = leaves.filter((l) => l.row.service.by === "size").length;
  return (
    <div className="book">
      <section className="cover">
        <h1>
          {SMALL[n] ?? count(n)} {n === 1 ? "building" : "buildings"} for {plant.name.toLowerCase()}
        </h1>
        {book.line && <p className="for">{book.line}</p>}
        <p>
          {asked.need && `${count(asked.need)} square feet in each. `}
          {asked.by && `To be running by ${spell(asked.by)}. `}
          {new Date().toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" })}
        </p>
        {book.map && <img src={book.map} alt="" />}
        {book.map && (
          <p className="marks">
            <span className="yes">Runs the whole floor on the power it has</span>
            <span className="half">Runs half of it or more</span>
            <span className="short">Runs less than half</span>
          </p>
        )}
        <table>
          <thead>
            <tr>
              <th colSpan={2}>Building</th>
              <th>Square feet</th>
              <th>Electrical service</th>
              <th>Floor its power runs</th>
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
                    {!at && ". It isn't on the map yet"}
                  </small>
                </td>
                <td>{size(row)}</td>
                <td>
                  {count(row.service.amps)} amps
                  <small>{FROM[row.service.by]}</small>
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
            The percentage is how much of the floor a building's own electrical service could run with{" "}
            {plant.name.toLowerCase()}, and the easiest one comes first.{" "}
            {guessed > 0 &&
              `For ${guessed === n ? (n === 1 ? "this building" : "all of them") : `${(SMALL[guessed] ?? count(guessed)).toLowerCase()} of them`} the service is a guess from the building's size, so ask for the number on the main switchgear before counting on it. `}
            {robots(asked.kind)}
          </p>
          <p>
            {MADE} {MAP}.
          </p>
        </div>
      </section>
      {leaves.map((leaf, i) => leaf.page && <BuildingPage key={i} no={i + 1} leaf={leaf} page={leaf.page} />)}
    </div>
  );
}

function BuildingPage({ no, leaf: { name, row }, page: { site, picture } }: { no: number; leaf: Leaf; page: Page }) {
  const service = site.service!,
    building = site.building!,
    { outside, day } = row,
    short = service.short_amps > 0;
  const facts = [
    ["Electrical service", `${count(service.amps)} amps at ${count(service.volts)} volts`],
    [building.space ? "That space takes" : "The whole floor takes", `${amps(service.need_amps)} amps`],
    day && !isAll(day.own) && [`Running by ${spell(day.by)}`, percent(day.share)],
    short && outside && ["More from the grid", outside.label],
    short && outside && ["Which usually takes", outside.wait],
    ["Under the roof", building.height ? `${Math.round(building.height * 3.281)} feet` : "Not mapped"],
    building.use && ["Marked on the map as", building.use],
    site.supply && ["Substation", `${miles(site.supply.mi)} ${site.supply.way}`],
    site.call.utility && [site.call.sure ? "Utility" : "Utility, most likely", site.call.utility],
  ].filter(Boolean) as [string, string][];
  const who = { utility: "The utility", landlord: "The landlord", electrician: "An electrician" };
  return (
    <section className="leaf">
      <h1>
        <span>{no}</span>
        {name}
      </h1>
      <p>
        {building.name && building.name !== name && `${building.name}. `}
        {building.space ? `${count(building.space)} of its ${count(building.sqft)}` : count(building.sqft)} square feet
        in {row.place}.{" "}
        <a href={`https://www.google.com/maps/@${site.lat},${site.lon},900m/data=!3m1!1e3`}>See it from above</a>
      </p>
      {picture && <img src={picture} alt="" />}
      <div className="two">
        <div>
          <h2>How much of {building.space ? "that space" : "the floor"} its power can run</h2>
          <strong>{percent(service.share)}</strong>
          <Reach service={service} />
          {service.by !== "typed" && <p>{unsure(service)}</p>}
          <p>{tight(site.answer.why)}</p>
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
                {f.what}, {percent(f.share).toLowerCase()}.
              </strong>{" "}
              {tight(f.text)}
              {f.wait?.months && ` That has taken others ${f.wait.says}.`}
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
