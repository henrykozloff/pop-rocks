import type { Road } from "./three/streets";

// Everything the app asks the Python engine for. The shapes match poprocks/report.py and friends.

export type Level = "yes" | "maybe" | "no";
// `watts` is what to ask the utility for, for each square foot of a 200,000 square foot plant. A `lighter` kind takes less
// for each one as it gets bigger.
export type Plant = {
  id: string;
  name: string;
  one: string;
  about: string; // what goes on inside, in a line
  watts: number;
  lighter: boolean;
  height_m: number;
  why: string;
};
export type Start = {
  wait: { study: string; line: string; short: string; as_of: string; url: string };
  plants: Plant[];
  default: { kind: string; sqft: number };
  min_sqft: number;
  max_sqft: number;
  sites: number;
  indoors: string; // the automation a building is tried with first
  buildings: number;
  trouble: string; // what to know when the saved list couldn't be opened, and where the old one is
};

export type Part = { id: string; name: string; value: number };
export type Pick = {
  id: number;
  name: string;
  state: string;
  county: string;
  lon: number;
  lat: number;
  acres: number;
  cents: number;
  score: number;
  parts: Part[];
  level: Level;
  label: string;
  why: string;
  basis: "utility" | "rule";
  supply_mi: number | null;
  supply_kv: number | null;
  supply_tap: boolean; // a new substation on a passing line
  people: number;
  flood: string | null;
  zoning: string | null;
};
// One digit a site, in the order of `sites`: 0 not looked at, 1 too small, 2 unlikely, 3 possibly, 4 likely yes
export type Check = { mw: number; levels: string; checked: number; room: number; powered: number; maybe: number };
export type Found = {
  kind: string;
  sqft: number;
  mw: number;
  own_mw: boolean;
  checked: number;
  room: number;
  powered: number;
  picks: Pick[];
};

export type Row = { label: string; value: string; detail: string; source: string; flag: boolean; url: string };
// One way to power the rest of the floor, and how long others have waited for it
export type Fix = { id: "lease" | "roof" | "service"; what: string; share: number; text: string; wait: Wait | null };
export type Wait = {
  months: [number, number] | null;
  says: string;
  text: string;
  from: { name: string; url: string }[];
};
// What would be running the month a client has to open. `share` is what to count on, `maybe` how far it gets if what could
// go either way is done in time too, and `ways` says which of them would be
export type Day = {
  by: string;
  months: number; // from today
  own: number;
  share: number;
  maybe: number;
  ways: Partial<Record<Fix["id"], Level>>;
  needs: Fix["id"] | ""; // the one that gets it as far as `maybe` says
  says: string;
  ask: string; // by when the utility has to hear about it
};
type Helped = "grid" | "solar" | "battery" | "both";
export type CaseName = Helped | `big ${Helped}`; // the big ones have the service that runs the whole floor
export type Case = {
  share: number; // of the floor that can run on what the building's service carries
  load: number[][];
  grid: number[][];
  battery: number[][];
  peak_mw: number;
  peak_month: string;
  bought_mwh: number;
  sold_mwh: number;
  wasted_mwh: number; // sun the building's service can't send back out
  own_share: number;
  cost: number | null;
};
// What made the power in this part of the grid over a year, the biggest first, and `says` names the top two
export type Mix = { place: string; year: number; made: { name: string; share: number }[]; says: string };

export type Energy = {
  mw: number;
  ask_mw: number;
  peak_mw: number;
  need_mw: number;
  starved: boolean; // its service is too small even for plain storage
  cap_mw: number | null; // the most its service can carry
  big_mw: number | null; // and the service that would run the whole floor, when this one falls short
  lean_amps: number | null; // the smallest one that would do with the roof and the battery
  systems: string[];
  names: Record<string, string>;
  load: number[][][];
  solar: number[][];
  air: number[][];
  solar_mwp: number;
  battery_mwh: number;
  battery_mw: number;
  used_mwh: number;
  cases: Record<CaseName, Case>;
};
export type Stage = {
  name: string;
  thing: string;
  system: string;
  x0: number;
  x1: number;
  share: number;
  size: [number, number, number];
  at: [number, number][];
  wall?: [number, number][];
  front?: number;
  clear?: number; // past every wall near this stage, for its name
  reach?: number[]; // like the plan's, for this stage's own floor
};
export type Feed = { system: string; share: number; to: string };
export type Wire = { path: [number, number, number][]; feeds: number[] }; // which feeds pass through it
export type Yard = { x: number; z: number; w: number; d: number };
export type Layout = {
  length: number;
  width: number;
  height: number;
  bay: number;
  stages: Stage[];
  feeds: Feed[];
  wires: Wire[]; // the first one is the run in from the yard
  substation: Yard & { pads?: number };
  battery: Yard & { cans?: number };
  outline?: [number, number][]; // a real building's walls
  reach?: number[]; // how far from the power room each percent of its floor is covered, from 0 to 100
  chillers: Yard | null;
  hvac: [number, number][];
  docks: { in: [number, number][]; out: [number, number][] };
  solar: { share: number };
};
export type Around = {
  half: number;
  lines: { kv: number; path: [number, number][] }[];
  subs: { at: [number, number]; kv: number; name: string }[];
  highways: [number, number][][];
  rail: [number, number][][];
  buildings?: { height: number; at: number[] }[]; // the big ones next door
  streets?: Road[];
  ground: { cells: number; size: number; cover: string; rows: number; height: number[] } | null;
};
// How to reach a utility, read on its own website. Whatever isn't confirmed there is empty
export type Contact = {
  phone: string;
  phone_for: "new service" | "business customers" | "customer service" | "main office" | "";
  phone_page: string; // where the number is printed
  page: string;
  page_about: "new business service" | "new service" | "business customers" | "contact" | "";
  site: string;
  read: string; // the month it was read
};

// Who a public parcel map says owns a building. A private person's name stays out
export type Owner = {
  id: number | null;
  who: "firm" | "person" | "several";
  name: string;
  mail: string; // where the tax bill goes
  known: string; // the landlord that address belongs to, when its names don't say
  parcel: string;
  county: string;
  source: { name: string; page: string; as_of: string };
  aside: string; // what to know about an owner of this kind
  more: number; // other buildings of the same landlord
  names: number;
};
// The same in a list. Two with the same `one` get one letter between them, at `post`, which is empty when no map has a
// whole address
export type Owned = {
  id: number;
  name: string;
  known: string;
  mail: string;
  parcel: string;
  county: string;
  one: string;
  post: string;
};
// Everything one owner has. `rows` are the easiest to power, with their numbers, and `all` is every one for the map
export type Held = {
  id: number;
  name: string;
  known: string;
  mail: string; // where most of its tax bills go
  mailed: number; // the share of them that do
  names: { name: string; count: number }[];
  count: number;
  sqft: number;
  need: number | null; // the square feet a client needs, when someone said
  wants: string | null; // and the service
  fit: number; // how many have room for that. `runs`, `rows` and `all` are only about those
  runs: number;
  states: string[];
  rows: (Omit<Compared, "ids" | "suite" | "shown"> & { id: number })[];
  all: { id: number; name: string; lon: number; lat: number; sqft: number; share: number }[];
};

export type Site = {
  id: number | null;
  lon: number;
  lat: number;
  name: string;
  county: string;
  state: string;
  kind: string;
  kind_name: string;
  sqft: number;
  mw: number;
  own_mw: boolean;
  wants?: string | null; // the service a client asked for, only for a building
  acres: number | null;
  needs_acres: number;
  score: number;
  parts: Part[];
  answer: { level: Level; label: string; why: string; basis: "utility" | "rule"; reach_mw: number; source: string };
  closest: { id: number; name: string; mi: number; way: string; within: boolean } | null; // where it would work
  supply: { mi: number; kv: number; lon: number; lat: number; name: string; way: string; text: string } | null;
  record?: { title: string; rows: Row[] } | null; // what permits and its meter say about a building's own power
  groups: { title: string; rows: Row[] }[];
  why_mw: string;
  call: {
    utility: string | null;
    sure: boolean;
    map: boolean; // the name comes from the state's own map
    contact: Contact | null;
    others: { name: string; contact: Contact | null }[];
    desk: string;
    owner: Owner | null;
    ask: { who: "utility" | "landlord" | "electrician"; ask: string[]; letter: string }[];
  };
  gaps: { what: string; text: string }[];
  energy: Energy;
  mix: Mix;
  layout: Layout;
  around: Around;
  // Where the middle of the building sits: meters east and south of the site's own spot, and its turn in degrees
  spot: { x: number; z: number; turn: number; lon: number; lat: number; crosses: string[] };
  // Only for a building that already stands
  place?: string;
  building?: { sqft: number; space: number | null; use: string; name: string; height: number | null };
  service?: Service;
  fixes?: Fix[];
  day?: Day | null; // only when someone gave a date
  others?: { id: string; name: string; share: number; amps: number }[];
  sources: { short: string; as_of: string; name: string; url: string }[];
};
// The building's electrical service: what someone typed in, or what is usual for its size
export type Service = {
  amps: number;
  volts: number;
  known: boolean;
  by: "typed" | "noted" | "share" | "permit" | "part" | "listing" | "contract" | "least" | "meter" | "size"; // where the amps come from. A share is an even part
  // of the amps someone gave for the whole building, and the last one is a guess
  note: string; // what to do about them, under the box
  usual: number; // and what it goes back to when someone clears the number they typed
  usual_by: Exclude<Service["by"], "typed">;
  paper: string; // what the record behind those says in its own numbers, like " for 4,000 amps at 208 volts", or nothing
  noted: { amps: number; volts: number } | null; // what somebody noted for all of it, whether or not this goes by that
  main: { amps: number; known: boolean; share: number } | null; // the whole building's, when someone takes part of it
  ifs: { amps: number; share: number; says: string }[]; // the answer at half the guess, and at twice it
  need_amps: number;
  short_amps: number;
  cap_mw: number;
  share: number;
  helped: number; // with a roof of solar and a battery
  says: string;
  source: string; // where the amps come from, in words
  plant: boolean; // it was built as a factory
  like: { address: string; place: string; sqft: number; amps: number; url: string }[]; // real ones about this size
  tested: { good: number; of: number }; // how many real ones have between half the guess and twice it
  grown?: string | null; // the service that would run the whole floor, when this one falls short
};
// The country's industrial floor by the square, in million square feet, and how much of it could run
export type Skyline = {
  kind: string;
  cell_km: number;
  at: number[];
  floor: number[];
  lit: number[];
  count: number[];
  share: number;
  all: number;
};
export type Outline = {
  id: number;
  name: string;
  sqft: number;
  height: number | null;
  lon: number;
  lat: number;
  at: number[];
};
// A building nearby where the wires outside have more to give
export type Easier = {
  readier: boolean; // more power is likelier to come here, and it isn't only closer to a substation
  share: number; // of its floor, on what is usual for its size
  name: string;
  place: string;
  sqft: number;
  lon: number;
  lat: number;
  mi: number;
  way: string;
  why: string;
};
export type Place = {
  kind: string;
  label: string;
  sub: string;
  lon: number;
  lat: number;
  states?: string[];
  maybe?: true; // only on the street that was typed
  owner?: number; // when it is a company and not a place
};
export type Saved = {
  id: number;
  saved_at: string;
  name: string;
  lon: number;
  lat: number;
  site: number | null;
  kind: string;
  sqft: number;
  mw: number;
  own_mw: boolean;
  score: number;
  level: Level;
  building: boolean | null;
  amps: number | null;
  volts: number | null;
  space: number | null;
  main: number | null;
  loose: boolean | null;
  suite: string | null;
  note: string | null; // whatever they wrote down about it
};

// What a pasted listing says: its power, the words that came from, and the buildings it could mean
export type Listing = {
  amps: number | null;
  volts: number | null;
  quote: string; // the words in it that say how much power there is
  also: number[]; // the other amounts it names, like the one after an upgrade
  main: number | null; // the whole building's amps, when it is for a part of one and says how big both are
  space: number | null; // when it is for a suite, whose own amps those are
  suite: string | null; // what it calls that
  loose: boolean; // see `Fit`
  by: "address" | "maybe" | "size" | "list" | "need"; // "maybe" is close to the address, with something about it off
  buildings: Place[];
  theirs?: boolean; // whether the amps are those of a building, and not what somebody asks for
  need?: Message; // when it has no building at all, only what a client is looking for
};

// What a client wrote they need, as far as they said. The place comes first, and `also` has the others they named
export type Message = {
  kind: string | null;
  sqft: number | null;
  most: number | null; // the bigger end of "150,000 to 200,000 square feet"
  wants: string | null;
  by: string | null;
  where: Place | null;
  also: Place[];
  land: boolean; // they are after acres, not a building, and `sqft` is the plant that fits on them
};

// What a pasted listing says of its power, for the page of its building
export type Read = { quote: string; also: number[] };

// One saved building beside the others, all running the same thing. `ids` are the saved rows it stands for.
export type Compared = {
  ids: number[];
  name: string;
  shown: string; // the same for a client, without anything somebody wrote around it
  place: string;
  lon: number;
  lat: number;
  sqft: number;
  mw: number;
  wants: string | null; // the service a client asked for
  building: NonNullable<Site["building"]>;
  utility: string | null;
  owner: Owned | null;
  supply: { mi: number; way: string; text: string } | null;
  amps: number | null;
  volts: number | null;
  space: number | null;
  main: number | null;
  suite: string | null;
  loose?: boolean | null; // see `Fit`
  service: Service;
  outside: { level: Level; label: string; why: string; wait: string }; // how long more power usually takes
  day: Day | null;
};
// The saved buildings as drives. `leg` is the miles from the stop before in a straight line, and the plates are the sizes
// somebody may find on the main breaker, in amps, or on the transformer outside, in kVA
export type Plate = { size: number; share: number };
export type Stop = Compared & { note: string; leg: number | null; plates: { mains: Plate[]; transformers: Plate[] } };
export type Drive = { miles: number; link: string; stops: Stop[] };
// A saved building that a newer map no longer has
export type Gone = { ids: number[]; name: string; gone: true };

// One building of a broker's list: the address and suite the way they typed them, and what Pop Rocks made of it.
// `line` is the whole row, and `notes` what to know before trusting the answer.
// `share_of` is the amps in the list when this building or suite only gets a part of them, and `small` is one without room
// for what the client needs. `listed` is the building's size in the list, when that isn't the size of its roof
export type Ranked = { line: string; street: string; suite: string; at: number; notes: string[] } & (
  | { how: "lost" }
  | ({ how: "address" | "street" } & Answered)
  | ({ how: "town" } & Omit<Answered, "outside"> & { outside: null })
);
type Answered = Omit<Compared, "ids" | "suite"> & {
  share_of: number | null;
  listed: number | null;
  small: boolean;
};
export type Roster = { kind: string; rows: Ranked[]; aside?: string[][]; left: number; guessed?: string };

// What a client wants to run, the month it has to be running, and the service they asked for the way they said it:
// "4,000 amps", which are at 480 volts, "1,200 amps at 208 volts", "3 MW" or "2,500 kVA"
export type Client = { kind: string; by: string | null; wants: string | null };
// The same for every building of a list, in so many square feet of each
export type Asked = Client & { need: number | null };
// What someone wants to build and where. `mw` is only set when they typed their own number.
export type Ask = { kind: string; sqft: number; mw: number | null; where: Place | null };
// The automation to try in a building, and its service when someone knows it
// (`main` is the whole building's service, when they'd take only `space` square feet of it)
export type Fit = Client & {
  amps: number | null;
  volts: number | null;
  space: number | null;
  main: number | null;
  suite: string | null; // only a name, for telling two spaces in one building apart
  loose?: boolean | null; // those amps may be one suite's or a whole park's, so they say nothing certain of the building
};
// So many square feet of automation, somewhere: what a client has before there is a building
// `filed` is only the buildings with a record of their power, without the guesses
export type Need = Client & { sqft: number; where: Place | null; filed?: boolean };
export type Match = {
  id: number;
  name: string;
  place: string;
  sqft: number;
  lon: number;
  lat: number;
  runs: number; // square feet of the need it likely powers
  poor: boolean; // a low roof, a shop floor or a company's plant
  says: "runs" | "just" | "lease" | "some"; // all of it, only just, with more than an even share, or part of it
  known_as: string; // the name on the map, when the address is the title
  use: string;
  height: number | null; // meters to the roof
  factory: boolean; // built as one, so it likely has more power than a warehouse its size
  amps: number; // what the client likely gets of its service, and `main` is all of it
  main: number;
  by: Service["by"];
  paper: string;
  day: Day | null;
  level: Level;
  label: string;
  why: string;
  spare: number | null; // MW the utility publishes
  supply_mi: number | null;
  supply_kv: number | null;
  supply_tap: boolean;
  owner: Owned | null;
};
export type Matches = {
  kind: string;
  need: number;
  mw: number;
  checked: number;
  fit: number;
  known: number; // of those, how many have a record of their power
  filed: number; // of the ones that do it, how many go by a permit or a meter
  poor: number; // how many more do it with a low roof, a shop floor or a company's plant
  does: number;
  just: number; // of those, how many only just
  lease: number; // how many more would with more than an even share of the building's service
  split: { count: number; sqft: number; wants: string | null } | null;
  picks: Match[];
};
export type Spot = { id?: number | null; lon?: number; lat?: number };

async function get<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new Error("Pop Rocks lost touch with its engine. Quit the app and open it again.");
  }
  if (!res.ok) {
    const told = (await res.json().catch(() => null))?.detail;
    throw new Error(typeof told === "string" ? told : "One of those numbers is out of range. Try another.");
  }
  return res.json();
}

export function query(o: Record<string, string | number | null | undefined>) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(o)) if (v !== null && v !== undefined) q.set(k, String(v));
  return q.toString();
}

const plantQuery = (a: Ask) => ({ kind: a.kind, sqft: a.sqft, mw: a.mw });
const whereQuery = (w: Place | null) =>
  !w ? {} : w.states ? { states: w.states.join(",") } : { lon: w.lon, lat: w.lat };

export const scoutQuery = (a: Ask) => query({ ...plantQuery(a), ...whereQuery(a.where) });
export const start = () => get<Start>("api/start");
export const sites = () => get<{ ids: number[]; at: number[] }>("api/sites");
export const check = (a: Ask) => get<Check>(`api/check?${scoutQuery(a)}`);
export const place = (lon: number, lat: number) => get<{ name: string | null }>(`api/place?${query({ lon, lat })}`);
export const scout = (a: Ask) => get<Found>(`api/scout?${scoutQuery(a)}`);
export const site = (spot: Spot, a: Ask) => get<Site>(`api/site?${query({ ...spot, ...plantQuery(a) })}`);
export const building = (at: { lon: number; lat: number }, { loose: _, ...f }: Fit) =>
  get<Site>(`api/building?${query({ lon: at.lon, lat: at.lat, ...f })}`);
export const needQuery = (n: Need) =>
  query({
    kind: n.kind,
    need: n.sqft,
    by: n.by,
    wants: n.wants,
    filed: n.filed ? "true" : null,
    ...whereQuery(n.where),
  });
export const find = (n: Need) => get<Matches>(`api/find?${needQuery(n)}`);
// Asks with everything someone typed on the building's page, so the two agree on how much of its floor runs
export const easier = (s: Site, kind: string) => {
  const typed = {
    mw: s.own_mw ? s.mw : null,
    amps: s.service?.known ? s.service.amps : null,
    volts: s.service?.volts,
    space: s.building?.space,
    main: s.service?.main?.known ? s.service.main.amps : null,
    wants: s.wants,
  };
  return get<Easier[]>(`api/easier?${query({ lon: s.lon, lat: s.lat, kind, ...typed })}`);
};
export const skyline = (kind: string) => get<Skyline>(`api/skyline?${query({ kind })}`);
export const outlines = (west: number, south: number, east: number, north: number) =>
  get<Outline[]>(`api/buildings?${query({ west, south, east, north })}`);
export const streets = (west: number, south: number, east: number, north: number) =>
  get<Road[]>(`api/streets?${query({ west, south, east, north })}`);
export const bytes = async (path: string) => {
  const res = await fetch(path);
  if (!res.ok) throw new Error("The map files didn't load. Restart Pop Rocks.");
  return res.arrayBuffer();
};
export const search = (q: string) => get<Place[]>(`api/search?${query({ q: q.slice(0, 120) })}`);
const post = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "content-type": "application/json" },
  body: JSON.stringify(body),
});
export const read = (text: string) => get<Listing>("api/read", post({ text: text.slice(0, 40_000) }));
// A broker's PDF, read the same way. `lines` is what it would be in a list of buildings
export type Flyer = Listing & { called: string; lines: string[] };
export const isFlyer = (file: File) => /\.pdf$/i.test(file.name) || file.type === "application/pdf";
export const flyer = (file: File) =>
  get<Flyer>(`api/flyer?name=${encodeURIComponent(file.name)}`, { method: "POST", body: file });
export const rank = (text: string, a: Asked) => get<Roster>("api/list", post({ text, ...a }));
// The same list as a spreadsheet, or as letters to its owners
export const rankFile = async (file: "list.csv" | "list.kml" | "list/letters.docx", text: string, a: Asked) => {
  const r = await fetch(`api/${file}`, post({ text, ...a })).catch(() => null);
  if (!r?.ok) throw new Error("The file couldn't be made. Try again in a moment.");
  return r.blob();
};
export const exampleList = () => get<{ text: string }>("api/list/example");
// What a file says. Most are UTF-8, but Excel on Windows still saves a CSV the old way, and its text files as UTF-16
const wordsOf = (bytes: Uint8Array<ArrayBuffer>) => {
  if (bytes[0] === 0xff && bytes[1] === 0xfe) return new TextDecoder("utf-16le").decode(bytes);
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder("windows-1252").decode(bytes);
  }
};
// Rows out of a file. A flyer and Excel's own format need the engine to open them, and Excel's says which sheet it read
export const rowsOf = async (file: File) => {
  if (isFlyer(file)) {
    const { lines } = await flyer(file);
    if (!lines.length)
      throw new Error("Pop Rocks found no address in that flyer. Type it here, and the amps if it says them.");
    return { text: lines.join("\n"), sheet: "" };
  }
  if (/\.xls[xm]$/i.test(file.name))
    return get<{ text: string; sheet: string }>("api/sheet", { method: "POST", body: file });
  const text = wordsOf(new Uint8Array(await file.arrayBuffer()));
  // An old workbook or a picture has empty bytes in it, which no typed list has
  if (text.includes("\0"))
    throw new Error("Pop Rocks can't read that kind of file. Save it as .xlsx, .csv or .pdf, or paste the rows.");
  return { text, sheet: "" };
};
export const saved = () => get<Saved[]>("api/saved");
export const holds = (owner: number, a: Asked) => get<Held>(`api/owner/${owner}?${query(a)}`);
export const holdsFile = (owner: number, file: "list.csv" | "list.kml", a: Asked) =>
  `api/owner/${owner}/${file}?${query(a)}`;
// `also` is the building someone came from, which the letter is about too
export const holdsLetter = (owner: number, a: Asked, also: number | null) =>
  `api/owner/${owner}/letter.docx?${query({ ...a, also })}`;
export const savedFile = (file: "compare.csv" | "compare.kml" | "compare/letters.docx", c: Client) =>
  `api/${file}?${query(c)}`;
export const compare = (c: Client) => get<(Compared | Gone)[]>(`api/compare?${query(c)}`);
export const tour = (c: Client) => get<Drive[]>(`api/tour?${query(c)}`);
export const save = (s: Omit<Saved, "id" | "saved_at">) => get<Saved[]>("api/saved", post(s));
// It still goes out when the page is just being closed
export const note = (ids: number[], words: string) =>
  get<Saved[]>("api/saved/note", { ...post({ ids, note: words }), keepalive: true });
// What a plate in it says. All of them empty goes back to what Pop Rocks makes of it
export type Plated = { amps: number | null; volts: number | null; main: number | null };
export const power = (ids: number[], said: Plated) => get<Saved[]>("api/saved/power", post({ ids, ...said }));
export const forget = (id: number) => get<Saved[]>(`api/saved/${id}`, { method: "DELETE" });
// The amps they know a building has, which every search goes by from then on. `source` says if they came off its listing or a list
export type Known = { lon: number; lat: number; amps: number; volts: number | null; source?: "listing" | "list" };
export type Noted = Omit<Known, "source"> & { name: string; city: string; state: string; sqft: number; day: string };
export const noted = () => get<Noted[]>("api/noted");
export const jot = (rows: Known[]) => get<Noted[]>("api/noted", post({ rows }));
export const strike = ({ lon, lat }: { lon: number; lat: number }) =>
  get<Noted[]>(`api/noted?${query({ lon, lat })}`, { method: "DELETE" });
