import * as api from "../api";
import type { Client, Drive, Plate, Start, Stop } from "../api";
import { ampsAt, askedOf, count, isAll, miles, percent, spell, tight } from "../format";
import type { Stage } from "../three/stage";
import { MADE, MAP } from "./building";
import { from, levelOf, Maker, Marks, said, type OnPage, type PressProps } from "./book";
import { IT, landlord } from "./parts";

// A broker's own sheet for a day of looking at buildings: the stops in driving order, what the plates on site would mean
// for each one, and room to write. It has the owners and the notes, so it isn't for a client

export type Tour = { client: Client; drives: (Drive & { map: string })[] };
export type OnTour = (client: Client, onPage: OnPage) => Promise<void>;

// Reads the drives, and draws a map of each one
export async function plan(stage: Stage | null, client: Client, onPage: OnPage): Promise<Tour> {
  const drives = await api.tour(client);
  onPage("Drawing the map");
  await new Promise((done) => setTimeout(done, 30)); // so the button can say so
  const map = ({ stops }: Drive) =>
    stage?.atlas(
      stops.map(({ lon, lat, place, service }, i) => ({ lon, lat, place, no: i + 1, level: levelOf(service.share) })),
      1200,
      560,
      true,
    ) ?? "";
  return { client, drives: drives.map((d) => ({ ...d, map: map(d) })) };
}

export function TourMaker({ count: n, busy, onMake }: { count: number } & Pick<PressProps, "busy" | "onMake">) {
  return (
    <Maker title="A sheet for the tour" button="Make the tour sheet" busy={busy} onMake={onMake}>
      <p>
        One PDF to take along, with {n === 1 ? "the building" : "the stops in driving order"}, what the plates on the
        switchgear and the transformer would mean{n > 1 && " for each building"}, and room to write. It has the owners
        and your notes in it, so it is for you and not for the client.
      </p>
    </Maker>
  );
}

export function TourPages({ tour: { client, drives }, facts }: { tour: Tour; facts: Start }) {
  const plant = facts.plants.find((p) => p.id === client.kind)!,
    many = drives.length > 1;
  return (
    <div className="book tour">
      {drives.map((d, i) => (
        <section key={i} className="drive">
          <h1>
            {many && `Drive ${i + 1} of ${drives.length}, `}
            {many ? said(d.stops.length).toLowerCase() : said(d.stops.length)}{" "}
            {d.stops.length === 1 ? "building" : "buildings"} to see for {plant.one}
          </h1>
          <p>
            {client.wants && `They ask for ${client.wants}. `}
            {client.by && `It has to run by ${spell(client.by)}. `}
            {d.stops.length > 1 && `About ${miles(d.miles)} from the first to the last in straight lines. `}
            <a href={d.link}>Open the drive in Google Maps</a>
          </p>
          {d.map && <img src={d.map} alt="" />}
          {d.map && <Marks />}
          <table>
            <thead>
              <tr>
                <th colSpan={2}>Stop</th>
                <th>Electrical service</th>
                <th>Floor it runs</th>
                <th>Time</th>
              </tr>
            </thead>
            <tbody>
              {d.stops.map((s, i) => (
                <tr key={i}>
                  <td>{i + 1}</td>
                  <td>
                    <strong>{called(s)}</strong>
                    <small>
                      {s.place}
                      {way(s)}
                    </small>
                  </td>
                  <td>
                    {tight(ampsAt(s.service.amps, s.service.volts, client.wants))}
                    <small>{from(s)}</small>
                  </td>
                  <td>{percent(s.service.share)}</td>
                  <td />
                </tr>
              ))}
            </tbody>
          </table>
          <div className="read">
            <h2>What to look for</h2>
            <p>
              The main breaker or switchgear has a plate with its amps and volts. Where several mains stand side by side
              they add up, and the panels they feed don't count. The transformer outside has its kVA on a plate or
              painted on its side, and next to it the utility's own number, which helps them find it when you call. The
              lower of the two is what the building has today.
            </p>
            <p>
              Take a picture of both plates. Leave every cover closed, and ask whoever runs the building to show you the
              electrical room. Back at your desk, type the amps on the building's page and save it again, and every list
              and letter goes by them.
            </p>
            <p>
              {MADE} {MAP}.
            </p>
          </div>
          {d.stops.map((s, i) => (
            <StopSheet key={i} no={i + 1} stop={s} wants={client.wants} />
          ))}
        </section>
      ))}
    </div>
  );
}

const called = (s: Stop) => [s.name, s.suite].filter(Boolean).join(", ");
const way = ({ leg }: Stop) =>
  leg === null ? "" : leg < 0.01 ? ". The same building again" : `. ${miles(leg)} from the stop before`;

function StopSheet({ no, stop: s, wants }: { no: number; stop: Stop; wants: string | null }) {
  const { building: b, service, owner, supply, plates } = s,
    runs = b.space ? "Space it runs" : "Floor it runs";
  const facts = [
    [
      service.main && !service.known ? IT.share : IT[service.by],
      `${count(service.amps)} amps at ${count(service.volts)} volts`,
    ],
    wants
      ? ["They ask for", askedOf(wants, service.need_amps, service.volts)]
      : [b.space ? "That space takes" : "The whole floor takes", `${count(service.need_amps)} amps`],
    ["Under the roof", b.height ? `${Math.round(b.height * 3.281)} feet on the map` : "Not mapped"],
    owner && ["Owner", landlord(owner)],
    s.utility && ["Utility, most likely", s.utility],
    supply && ["Substation", `${miles(supply.mi)} ${supply.way}`],
  ].filter(Boolean) as [string, string][];
  return (
    <section className="stop">
      <h1>
        <span>{no}</span>
        {called(s)}
      </h1>
      <p>
        {b.space ? `${count(b.space)} of its ${count(b.sqft)}` : count(b.sqft)} square feet in {s.place}.{" "}
        <a href={`https://www.google.com/maps/@${s.lat},${s.lon},900m/data=!3m1!1e3`}>See it from above</a>
      </p>
      <div className="two">
        <div>
          <dl>
            {facts.map(([what, value]) => (
              <div key={what}>
                <dt>{what}</dt>
                <dd>{tight(value)}</dd>
              </div>
            ))}
          </dl>
          {s.note && <p>Your note: {s.note}</p>}
        </div>
        <div className="plates">
          {plates.mains.length > 0 && <Sizes says="Main breaker" unit="amps" sizes={plates.mains} runs={runs} />}
          <Sizes says="Transformer" unit="kVA" sizes={plates.transformers} runs={runs} />
          {plates.mains.length > 0 && service.volts === 480 && (
            <p>Those amps are at 480 volts. At 208 volts the same amps bring less than half of the power.</p>
          )}
          {b.space && <p>Both are for the whole building, with an even share of it for that space.</p>}
        </div>
      </div>
      <dl className="blanks">
        {BLANKS.map(([what, ...units]) => (
          <div key={what} className={what === "Notes" || !what ? "whole" : ""}>
            <dt>{what}</dt>
            {units.map((unit) => (
              <dd key={unit}>{unit}</dd>
            ))}
          </div>
        ))}
      </dl>
    </section>
  );
}
// What to write down, and the words after each blank
const BLANKS = [
  ["Main breaker", "amps", "volts"],
  ["Transformer", "kVA", "its number"],
  ["Room for more switchgear", ""],
  ["Clear height", "feet"],
  ["Between columns", "by", "feet"],
  ["Doors", "docks", "drive in"],
  ["Who showed it", ""],
  ["Phone", ""],
  ["Notes", ""],
  ["", ""],
];

function Sizes({ says, unit, sizes, runs }: { says: string; unit: string; sizes: Plate[]; runs: string }) {
  return (
    <table>
      <thead>
        <tr>
          <th>{says}</th>
          <th>{runs}</th>
        </tr>
      </thead>
      <tbody>
        {sizes.map(({ size, share }) => (
          <tr key={size}>
            <td>
              {count(size)} {unit}
            </td>
            <td>{isAll(share) ? "All" : percent(share)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
