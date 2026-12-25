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

export const miles = (mi: number) =>
  mi < 0.1 ? "under 0.1\u00a0miles" : `${mi < 10 ? mi.toFixed(1) : Math.round(mi)}\u00a0miles`;

// The same for whole sentences that come from the engine
export const tight = (text: string) => text.replace(/(\d) (kW|MW|GW|kV|amps|volts|miles)\b/g, "$1\u00a0$2");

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
