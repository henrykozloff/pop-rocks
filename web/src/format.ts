import type { Plant } from "./api";

export const count = (n: number) => Math.round(n).toLocaleString("en-US");

// Thousandths the way people say them: 640, 87 or "under 1". poprocks/power.py has the same steps
const small = (v: number) => {
  const n = Math.round(v * 1000);
  return n >= 100 ? count(Math.round(n / 10) * 10) : n || !v ? count(n) : "under 1";
};

// \u00a0 is a space that keeps a number and its unit on one line
export function mw(v: number) {
  const a = Math.abs(v);
  if (a >= 1000) return `${(v / 1000).toFixed(1)}\u00a0GW`;
  if (a < 0.995) return `${small(a)}\u00a0kW`;
  return `${a >= 20 ? Math.round(v) : v.toFixed(1).replace(/\.0$/, "")}\u00a0MW`;
}

export const mwh = (v: number) =>
  v < 0.995 ? `${small(v)}\u00a0kWh` : `${v < 10 ? +v.toFixed(1) : Math.round(v)}\u00a0MWh`;

export function money(d: number) {
  if (d >= 1e6) return `$${(d / 1e6).toFixed(1)}\u00a0million`;
  return `$${count(Math.round(d / 1000) * 1000)}`;
}

// 0 is midnight
export function hour(h: number) {
  const t = Math.floor(h) % 24;
  return `${t % 12 || 12} ${t < 12 ? "AM" : "PM"}`;
}

export const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

// 2027-10 as people write it, and the quarters someone could pick from: the next five years, on their first day
export const spell = (by: string) => `${MONTHS[Number(by.slice(5)) - 1]} ${by.slice(0, 4)}`;
export function quarters(by: string | null) {
  const now = new Date(),
    next = now.getFullYear() * 4 + Math.floor(now.getMonth() / 3) + 1;
  const all = Array.from({ length: 20 }, (_, i) => next + i).map(
    (q) => `${Math.floor(q / 4)}-${["01", "04", "07", "10"][q % 4]}`,
  );
  return by && !all.includes(by) ? [by, ...all].sort() : all; // a link can name any month
}

// "4,000 amps", "4000A", "120,000 sq ft" and "120k" are all just numbers
export const typed = (text: string) => {
  const bare = text.replaceAll(",", "").replace(/\s*(a|amps?|sf|sq(uare|\.)? ?(ft|feet)\.?)$/i, "");
  return Number(bare.replace(/k$/i, "") || NaN) * (/k$/i.test(bare) ? 1000 : 1);
};

// What a plate says, in amps: "1,600" on a main breaker, or "1,000 kVA" on a transformer
export const plated = (text: string, volts: number) => {
  const kva = /^\s*([\d.,]+)\s*kva\s*$/i.exec(text);
  return Math.round(kva ? (typed(kva[1]) * 1000) / (volts * Math.sqrt(3)) : typed(text));
};
// The least that makes sense is the same power at any voltage
export const leastAmps = (volts: number) => Math.ceil(Math.min(50, (50 * 480) / volts));
export const MOST_AMPS = 400_000;
export const VOLTS = [208, 240, 480, 600, 4160, 12470, 13800];

// What a service of so many amps at 480 volts carries around the clock, in MW. poprocks/service.py has the same rule
export const carries = (amps: number) => (amps * 480 * Math.sqrt(3) * 0.8 * 0.9) / 1e6;

// A client says it in their own way: "4,000 amps", "two 2000A services at 208", "3 MW" or "2,500 kVA". Of a range this
// takes the first number. poprocks/needs.py reads an email the same way, and poprocks/service.py has the same words
const TIMES: Record<string, number> = { one: 1, two: 2, three: 3, four: 4, dual: 2, twin: 2 };
const EACH = "(?:services?|feeds?|transformers?|panels?)";
const MANY = `(?:(?<![\\d.])\\(?(\\d{1,2}|one|two|three|four|dual|twin)\\)?\\s*(?:x|×|@|${EACH}(?: (?:of|at))?)?\\s*)?`;
const RANGE = (more = "") => `(?:\\s*(?:-|–|to)\\s*\\d+(?:\\.\\d+)?${more})?`;
const NUMBER = "(?<![\\d.])(\\d+(?:\\.\\d+)?)";
const MEGA = new RegExp(`${MANY}${NUMBER}${RANGE()}[\\s-]*(mw|megawatts?|kw|kilowatts?|mva|kva)\\b`);
const AMPS = new RegExp(`${MANY}${NUMBER}\\s*(k?)${RANGE("\\s*(k?)")}[\\s-]*a(?:mps?|mperes?)?\\b`);
// Right behind the amps a voltage needs no V, and after "at" it can be any
const BARE = new RegExp(
  `^(?:\\s*(?:${EACH}|each|total))*\\s*(?:(?:at|@|on|of)\\s*(?:(?:120|277)\\s*[/-]\\s*)?(\\d{3,5})|(?:[/(,-])?\\s*(?:(?:120|277)\\s*[/-]\\s*)?(208|240|480|600))(?![\\d.]|\\s*(?:sf|sq|feet|ft))`,
);
const UNITS: Record<string, string> = { mva: "MVA", kva: "kVA", m: "MW", k: "kW" };
// "4,000" and "4 000" are thousands and "2,5" is two and a half. "Between 2,000 and 3,000" is a range like any other
const plainly = (text: string) =>
  text
    .toLowerCase()
    .replace(/\b0,(?=\d)/g, "0.")
    .replace(/(\d),(?=\d{3}(?!\d))/g, "$1")
    .replace(/(\d),(?=\d{1,2}(?!\d))/g, "$1.")
    .replace(/(?<![\d.])(\d{1,3}) (?=\d{3}(?!\d))(?!.*(?:services|feeds|transformers|panels))/g, "$1")
    .replace(/between (\S+) and (?=\d)/, "$1 to ");
function serviceIn(text: string): { n: number; unit: string; volts: number } {
  const said = plainly(text),
    power = said.match(MEGA),
    times = (n = "1") => TIMES[n] ?? Number(n);
  if (/^\s*[-–−]/.test(said)) return { n: NaN, unit: "amps", volts: 480 };
  if (power) return { n: times(power[1]) * Number(power[2]), unit: UNITS[power[3]] ?? UNITS[power[3][0]], volts: 480 };
  const amps = said.match(AMPS);
  if (!amps) return { n: typed(said), unit: "amps", volts: 480 };
  const [all, many, n, k, later] = amps;
  const kv = said.match(/(\d+(?:\.\d+)?)\s*kv\b/),
    v = said.match(/(\d{3,5})y?(?:\s*\/\s*(\d{3,5}))?\s*v/),
    bare = said.slice(amps.index! + all.length).match(BARE);
  const volts = kv
    ? Number(kv[1]) * 1000
    : v
      ? Math.max(Number(v[1]), Number(v[2] ?? 0))
      : bare
        ? Number(bare[1] ?? bare[2])
        : 480;
  return { n: times(many) * Number(n) * (k || later ? 1000 : 1), unit: "amps", volts };
}

// The amps at 480 volts that bring the same power. A service is sold in kVA, and 2,500 of them is one of 3,000 amps. MW is
// what the plant takes all day
export function ampsIn(text: string) {
  const { n, unit, volts } = serviceIn(text),
    mega = n / (unit[0] === "k" ? 1000 : 1);
  if (unit === "amps") return (n * volts) / 480;
  return unit.endsWith("VA") ? (mega * 1e6) / (480 * Math.sqrt(3)) : mega / carries(1);
}

// The words that stay with it everywhere, like "4,000 amps" or "1,200 amps at 208 volts", or null when it is no service
export function asService(text: string) {
  const { n, unit, volts } = serviceIn(text),
    amps = Math.round(ampsIn(text));
  if (!(amps >= 50 && amps <= 400_000 && volts >= 120 && volts <= 35_000)) return null;
  if (unit !== "amps") return `${n.toLocaleString("en-US", { maximumFractionDigits: 2 })} ${unit}`;
  return `${count(n)} amps${volts === 480 ? "" : ` at ${count(volts)} volts`}`;
}
const PLAIN = /^[\d,]+ amps$/;
export const inFull = (wants: string) => (PLAIN.test(wants) ? `${wants} at 480 volts` : wants);

// What a building has. The volts only go without saying when that, what the client asks for and the `paper` it comes
// from are all at 480
export const ampsAt = (amps: number, volts: number, wants?: string | null, paper = "") =>
  `${count(amps)} amps${volts === 480 && (!wants || PLAIN.test(wants)) && !/ at [\d,]+ volts$/.test(paper) ? "" : ` at ${count(volts)} volts`}`;

// The engine writes about a client. In that client's own book it is about them
export const toYou = (text: string) =>
  text
    .replaceAll("Your client asks", "You ask")
    .replaceAll("your client asks", "you ask")
    .replaceAll("they ask for", "you ask for")
    .replaceAll("volts they use", "volts you use");

// What the client asks for, and the amps that takes at the volts this building has
export const askedOf = (wants: string, amps: number, volts: number) =>
  asService(`${amps} amps at ${volts} volts`) === wants
    ? inFull(wants)
    : `${inFull(wants)}, which is ${count(amps)} amps at ${count(volts)} volts`;

export const miles = (mi: number) =>
  mi < 0.1 ? "under 0.1\u00a0miles" : `${mi < 10 ? mi.toFixed(1) : Math.round(mi)}\u00a0miles`;

// The same for whole sentences that come from the engine
export const tight = (text: string) => text.replace(/(\d) (kW|MW|GW|kV|kVA|MVA|amps|volts|miles)\b/g, "$1\u00a0$2");

// From here on people would call it all of the floor. poprocks/service.py has the same number
export const isAll = (share: number) => share >= 0.995;
export const percent = (share: number) =>
  isAll(share) ? "All" : share < 0.005 ? "None" : `${Math.max(1, Math.round(share * 100))}%`;

// Open land the grid can't feed stays dark. A building that stands always has some power
export const isDark = (site: { building?: unknown; answer: { level: string } }) =>
  !site.building && site.answer.level === "no";

// The power to ask the utility for, in MW, while a slider moves. poprocks/plants.py has the same rule: the watts were
// measured at 200,000 square feet, and a bigger plant takes less for each one, up to a million
export const planMw = (plant: Plant, sqft: number) => {
  const size = Math.min(Math.max(sqft, 50_000), 1_000_000) / 200_000;
  return (plant.watts * (plant.lighter ? size ** -0.37 : 1) * sqft) / 1e6;
};
