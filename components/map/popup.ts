import { fmtCap } from "@/lib/capacity";
import { fmtAcres } from "@/lib/parcels";
import { fmtKv, fmtMw, monthName } from "@/lib/score";

// The small card that follows the pointer: a bold title, then a line or two about it.

const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);

// MapLibre hands missing values back as the word "null"
const has = (v: unknown) => v != null && v !== "" && v !== "null";

type Props = Record<string, unknown>;
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

const TEXT: Record<string, (p: Props) => [title: string, ...lines: string[]]> = {
  plants: (p) => {
    const size = `${fmtMw(Number(p.mw))}${has(p.mwh) ? `, ${Math.round(Number(p.mwh)).toLocaleString()} MWh stored` : ""}`;
    const planned = "plan" in p;
    return [
      String(p.name),
      planned ? `Planned ${String(p.fuel).toLowerCase()}, ${size}` : `${p.fuel} plant, ${size}${has(p.year) ? `, since ${p.year}` : ""}`,
      planned ? (has(p.plan) ? `Due ${monthName(String(p.plan))} (${p.stage})` : `No date reported (${p.stage})`) : "",
      has(p.operator) ? String(p.operator) : "",
    ];
  },
  substations: (p) => {
    const kv = `${fmtKv(Number(p.kv))}${Number(p.minKv) > 0 && p.minKv !== p.kv ? ` down to ${fmtKv(Number(p.minKv))}` : ""}`;
    if (Number(p.est)) return ["Substation (estimated)", `${kv}, placed where ${p.n} lines end`];
    return [has(p.name) ? String(p.name) : "Substation", `${kv}${has(p.op) ? `, ${p.op}` : ""}`];
  },
  capacity: (p) => [`${fmtCap(Number(p.mw))} of spare capacity`, `${p.utility} line ${p.circuit}, ${p.kv} kV`],
  "zoning-fill": (p) => [`Zoning ${p.code}`, `${cap(String(p.cls))} district`],
  "flood-fill": (p) => [`FEMA flood zone ${p.zone}`, Number(p.fw) ? "Floodway, building is very restricted" : "100 year flood zone"],
  rail: (p) => ["Freight rail", `${p.owner} ${p.kind}`],
  terminals: (p) => [String(p.name), `Rail to truck terminal, ${p.city} ${p.state}${has(p.railroad) ? `, ${p.railroad}` : ""}`],
  brownfields: (p) => [String(p.name), `EPA brownfield, ${p.city} ${p.state}`],
  parcels: (p) => [`${p.use}, ${fmtAcres(Number(p.acres))}`, `${has(p.address) ? `${p.address}, ` : ""}${p.town}`],
  gas: (p) => ["Natural gas pipeline", `${p.operator}, ${p.kind}`],
  highways: (p) => [String(p.name), Number(p.ex) ? "Interstate" : "Freeway or expressway"],
  "lines-hit": (p) => [`Power line, ${fmtKv(Number(p.kv))}`, { in: "In service", uc: "Under construction", off: "Inactive", na: "Status not reported" }[String(p.s)] ?? ""],
};

// What the pointer can land on, most specific first
export const HOVER = ["plants", "substations", "terminals", "brownfields", "parcels", "lines-hit", "capacity", "rail", "gas", "highways", "zoning-fill", "flood-fill"];

export function popupHtml(layer: string, p: Props) {
  const [title, ...lines] = TEXT[layer](p);
  return `<b>${esc(title)}</b>${lines.filter(Boolean).map((l) => `<div>${esc(l)}</div>`).join("")}`;
}
