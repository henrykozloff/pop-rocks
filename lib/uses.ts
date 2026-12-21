import type { BuildingZoning } from "./zoning";
import type { Source } from "./sources";

// What people want to power, sized the way they already think about it: homes, chargers, trucks or
// square feet. Each one turns into MW at the busiest hour, because that is what the grid has to carry.
// The per unit numbers come from public sources. Where a source gives a yearly total, the step from
// average to peak is Pop Rocks' own assumption, and `how` says so.

export type UseId = "homes" | "charging" | "warehouse" | "depot" | "factory" | "datacenter";

export type Use = {
  id: UseId;
  name: string;
  one: string; // "a truck depot", for sentences
  // How it's counted, and kW at the busiest hour for each one. Data centers are sized in MW already.
  unit: { many: string; kw: number; start: number } | null;
  startMw: number;
  how: string;
  source: Pick<Source, "short" | "url"> | null;
  model: "warehouse" | "factory" | "data center" | null; // the site model that has learned this kind of site
};

const sized = (many: string, kw: number, start: number) => ({ unit: { many, kw, start }, startMw: toMw(start, kw) });

export const USES: Use[] = [
  {
    id: "homes",
    name: "Homes",
    one: "homes",
    ...sized("homes", 4, 250),
    how: "4 kW a home at the busiest hour, from the Texas grid operator's count of 250 homes to a megawatt",
    source: { short: "ERCOT", url: "https://www.ercot.com/files/docs/2022/02/08/ERCOT_Fact_Sheet.pdf" },
    model: null,
  },
  {
    id: "charging",
    name: "EV charging",
    one: "an EV charging stop",
    ...sized("fast chargers", 150, 8),
    how: "150 kW a charger, the federal minimum for highway fast charging, with every charger in use",
    source: { short: "23 CFR 680.106", url: "https://www.law.cornell.edu/cfr/text/23/680.106" },
    model: null,
  },
  {
    id: "warehouse",
    name: "Warehouse",
    one: "a warehouse",
    ...sized("square feet", 0.002, 500_000),
    how: "2 watts a square foot: the average US warehouse uses 5.8 kWh a square foot each year, and peak is taken as three times average. Cold storage and heavy automation need several times more",
    source: { short: "EIA CBECS 2018", url: "https://www.eia.gov/consumption/commercial/data/2018/ce/pdf/c14.pdf" },
    model: "warehouse",
  },
  {
    id: "depot",
    name: "Truck depot",
    one: "a truck depot",
    ...sized("electric trucks", 100, 60),
    how: "100 kW a truck, the overnight charging rate in NREL's depot study, with every truck plugged in at once",
    source: { short: "NREL, Nature Energy 2021", url: "https://www.osti.gov/biblio/1807669" },
    model: "warehouse",
  },
  {
    id: "factory",
    name: "Factory",
    one: "a factory",
    ...sized("square feet", 0.013, 1_000_000),
    how: "13 watts a square foot: US factories used 75 kWh a square foot in 2022, and peak is taken as one and a half times average. Metals, chemicals and chips need far more",
    source: { short: "EIA MECS 2022", url: "https://www.eia.gov/consumption/manufacturing/data/2022/" },
    model: "factory",
  },
  {
    id: "datacenter",
    name: "Data center",
    one: "a data center",
    unit: null,
    startMw: 100,
    how: "Data centers are planned in MW. A big new one often asks for 100 or more",
    source: null,
    model: "data center",
  },
];

export const useOf = (id: UseId) => USES.find((u) => u.id === id)!;

// One project: what it is and how much power it needs
export type Need = { use: UseId; mw: number };
export const startNeed = (id: UseId): Need => ({ use: id, mw: useOf(id).startMw });

// Tidy MW: 0.24, 1.2, 13, 130
function toMw(count: number, kw: number) {
  const mw = (count * kw) / 1000;
  return Number(mw.toPrecision(mw >= 100 ? 3 : 2));
}
export function mwFor(use: Use, count: number) {
  return use.unit ? toMw(count, use.unit.kw) : count;
}
export function countFor(use: Use, mw: number) {
  if (!use.unit) return mw;
  const n = (mw * 1000) / use.unit.kw;
  return n >= 1000 ? Number(n.toPrecision(2)) : Math.max(1, Math.round(n));
}

export function fmtNeed(mw: number) {
  return mw < 0.1 ? `${Math.max(1, Math.round(mw * 1000))} kW` : `${mw.toLocaleString("en-US", { maximumFractionDigits: mw < 10 ? 1 : 0 })} MW`;
}

// "a truck depot (6 MW)"
export const needText = (n: Need) => `${useOf(n.use).one} (${fmtNeed(n.mw)})`;

// Which column of Pop Rocks' zoning reading fits. City codes treat homes, chargers and data centers
// in their own ways that the reading doesn't cover, so those point to the code instead.
export function zoningUse(n: Need): BuildingZoning | null {
  if (n.use === "warehouse") return "warehouse";
  if (n.use === "depot") return "fleet";
  if (n.use === "factory") return n.mw > 50 ? "heavy" : "factory";
  return null;
}
