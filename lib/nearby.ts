import type { AtlasData, SubProps } from "./data";
import type { ModelResult } from "./model";
import { facts } from "./memo";
import { fmtKv, fmtMi, fmtMw, milesBetween, monthName, nearestLine, type SiteReport } from "./score";

// Everything near a site, written out as plain facts for the local model to chat about.
// All distances are straight line miles.

const DIRS = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"];
export function direction(lon1: number, lat1: number, lon2: number, lat2: number) {
  const toRad = Math.PI / 180;
  const y = Math.sin((lon2 - lon1) * toRad) * Math.cos(lat2 * toRad);
  const x = Math.cos(lat1 * toRad) * Math.sin(lat2 * toRad) - Math.sin(lat1 * toRad) * Math.cos(lat2 * toRad) * Math.cos((lon2 - lon1) * toRad);
  const deg = (Math.atan2(y, x) / toRad + 360) % 360;
  return DIRS[Math.round(deg / 45) % 8];
}

function subName(p: SubProps) {
  if (p.est) return "estimated substation, ";
  return `${p.name || "unnamed substation"}${p.op ? ` (${p.op})` : ""}, `;
}

export function nearbyContext(data: AtlasData, r: SiteReport, model: ModelResult | null) {
  const { lon, lat } = r;
  const where = (x: number, y: number, mi: number) => `${fmtMi(mi)} ${direction(lon, lat, x, y)}`;

  const subs = data.substations.features
    .filter((f) => Math.abs(f.geometry.coordinates[1] - lat) < 0.4)
    .map((f) => ({ p: f.properties, x: f.geometry.coordinates[0], y: f.geometry.coordinates[1], mi: milesBetween(lon, lat, f.geometry.coordinates[0], f.geometry.coordinates[1]) }))
    .filter((s) => s.mi <= 25);
  const closeSubs = [...subs].sort((a, b) => a.mi - b.mi).slice(0, 6);
  const strongSubs = [...subs].sort((a, b) => b.p.kv - a.p.kv || a.mi - b.mi).slice(0, 4);

  const all = data.plants.features
    .filter((f) => Math.abs(f.geometry.coordinates[1] - lat) < 0.8)
    .map((f) => ({ p: f.properties, x: f.geometry.coordinates[0], y: f.geometry.coordinates[1], mi: milesBetween(lon, lat, f.geometry.coordinates[0], f.geometry.coordinates[1]) }))
    .filter((p) => p.mi <= 50);
  const plants = all.filter((x) => x.p.plan === undefined);
  const planned = all.filter((x) => x.p.plan !== undefined).sort((a, b) => b.p.mw - a.p.mw);
  const bigPlants = [...plants].sort((a, b) => b.p.mw - a.p.mw).slice(0, 10);
  const closePlants = [...plants].sort((a, b) => a.mi - b.mi).slice(0, 4);
  const plantCount = new Set(plants.map((x) => x.p.id)).size;

  const cities = data.places
    .filter((p) => p.kind === "city" && p.pop >= 15000)
    .map((p) => ({ ...p, mi: milesBetween(lon, lat, p.lon, p.lat) }))
    .filter((p) => p.mi <= 75)
    .sort((a, b) => a.mi - b.mi)
    .slice(0, 6);

  const line115 = nearestLine(data, lon, lat, 115);
  const anyLine = nearestLine(data, lon, lat, 0);

  const storage = (x: (typeof plants)[number]) => (x.p.mwh ? ` (${Math.round(x.p.mwh).toLocaleString()} MWh)` : "");
  const plantLine = (x: (typeof plants)[number]) =>
    `${x.p.name}: ${x.p.fuel}, ${fmtMw(x.p.mw)}${storage(x)}, ${where(x.x, x.y, x.mi)}${x.p.year ? `, online since ${x.p.year}` : ""}${x.p.operator ? `, operator ${x.p.operator}` : ""}`;
  const plannedLine = (x: (typeof plants)[number]) =>
    `${x.p.name}: ${x.p.fuel}, ${fmtMw(x.p.mw)}${storage(x)}, ${where(x.x, x.y, x.mi)}, ${x.p.stage}${x.p.plan ? `, planned online ${monthName(x.p.plan)}` : ""}`;

  return [
    facts(r, model),
    "",
    "Closest substations (OpenStreetMap, or estimated from where lines end where it has none):",
    ...closeSubs.map((s) => `- ${subName(s.p)}${fmtKv(s.p.kv)}, ${where(s.x, s.y, s.mi)}`),
    "Strongest substations within 25 miles:",
    ...strongSubs.map((s) => `- ${subName(s.p)}${fmtKv(s.p.kv)}, ${where(s.x, s.y, s.mi)}`),
    `Nearest transmission line of any voltage: ${anyLine ? `${fmtKv(anyLine.kv)}, ${where(anyLine.lon, anyLine.lat, anyLine.mi)}` : "none found"}`,
    `Nearest 115 kV+ line: ${line115 ? `${fmtKv(line115.kv)}, ${where(line115.lon, line115.lat, line115.mi)}` : "none found"}`,
    `Operating power plants within 50 miles: ${plantCount}, ${fmtMw(plants.reduce((s, p) => s + p.p.mw, 0))} in total. Largest:`,
    ...bigPlants.map((p) => `- ${plantLine(p)}`),
    "Closest plants:",
    ...closePlants.map((p) => `- ${plantLine(p)}`),
    `Planned plants within 50 miles (EIA list, not yet running): ${planned.length ? fmtMw(planned.reduce((s, p) => s + p.p.mw, 0)) : "none"}`,
    ...planned.slice(0, 5).map((p) => `- ${plannedLine(p)}`),
    "Nearby cities:",
    ...cities.map((c) => `- ${c.name}, ${c.state}: ${c.pop.toLocaleString()} people, ${where(c.lon, c.lat, c.mi)}`),
    r.highway ? `Nearest interstate or freeway: ${r.highway.name || "unnamed"}, ${where(r.highway.lon, r.highway.lat, r.highway.mi)}` : "",
    r.gas ? `Nearest gas pipeline point: ${r.gas.operator}, ${where(r.gas.lon, r.gas.lat, r.gas.mi)}` : "",
    `Inside a built up area: ${r.urban ? "yes" : "no"}`,
  ]
    .filter((l) => l !== "")
    .join("\n");
}

export function chatSystemPrompt(context: string) {
  return (
    "You are the site analyst inside Pop Rocks, a tool for the real estate team at Atoms, a company that builds robots for food, " +
    "mining and transport. Atoms needs sites for factories, warehouses, fleet charging depots and heavy plants. " +
    "Answer the user's questions about the site below using only these facts from public data. Distances are straight line. " +
    "Every number in your answer must come from the facts. When you give a number, name its source in a few words the way the facts do, like (EIA-861, 2025) or (Con Edison). If the facts do not cover something (land prices, who owns the land, zoning when no district is listed, " +
    "or spare line capacity when it says not published), say the data here does not show it and say how an analyst would find out. " +
    "Keep answers short and in plain English. No em dashes, no markdown headings.\n\n" +
    `Site facts:\n${context}`
  );
}
