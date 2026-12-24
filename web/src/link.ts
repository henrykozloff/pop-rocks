import type { Ask, Place, Site, Spot } from "./api";

// Every screen has its own address, so a reload or a copied link opens the same one.
// ?list&kind=cells&sqft=2000000&in=Ohio&states=OH or ?site=451234&kind=cells&sqft=2000000

type Target = { view: "list" | "site"; ask: Ask; spot: Spot } | { view: "saved" };

const pair = (lon: number, lat: number) => `${lon},${lat}`;
const split = (s: string) => s.split(",").map(Number) as [number, number];

export function toLink(view: string, ask?: Ask, site?: Site) {
  const q = new URLSearchParams();
  if (ask) {
    q.set("kind", ask.kind);
    q.set("sqft", String(ask.sqft));
    if (ask.mw) q.set("mw", String(ask.mw));
    if (ask.where) {
      q.set("in", ask.where.label);
      if (ask.where.states) q.set("states", ask.where.states.join(","));
      else q.set("near", pair(ask.where.lon, ask.where.lat));
      if (ask.where.kind === "region") q.set("region", "1");
    }
  }
  if (site) q.set("at", pair(site.lon, site.lat));
  const what = site?.id ? `site=${site.id}` : view;
  return view === "start" ? "./" : `./?${what}${ask ? `&${q}` : ""}`;
}

export function fromLink(search: string): Target | null {
  const q = new URLSearchParams(search);
  if (q.has("saved")) return { view: "saved" };
  const kind = q.get("kind"),
    sqft = Number(q.get("sqft"));
  if (!kind || !sqft || !(q.has("list") || q.has("site"))) return null;
  const label = q.get("in"),
    near = q.get("near"),
    [lon, lat] = near ? split(near) : [0, 0];
  const where: Place | null = label
    ? {
        kind: near ? "town" : q.has("region") ? "region" : "state",
        label,
        sub: "",
        lon,
        lat,
        states: q.get("states")?.split(","),
      }
    : null;
  const at = q.get("at"),
    spot: Spot = { id: Number(q.get("site")) || null };
  if (at) [spot.lon, spot.lat] = split(at);
  return { view: q.has("list") ? "list" : "site", ask: { kind, sqft, mw: Number(q.get("mw")) || null, where }, spot };
}
