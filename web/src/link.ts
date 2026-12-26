import { asService } from "./format";
import type { Ask, Asked, Client, Fit, Need, Place, Site, Spot } from "./api";

// Every screen has its own address, so a reload or a copied link opens the same one.
// ?list&kind=cells&sqft=2000000&in=Ohio&states=OH&as=state or ?site=451234&kind=cells&sqft=2000000
// or ?find&kind=robotics&sqft=200000&in=Ontario, CA&near=-117.65,34.06&as=town
// or ?ranked&kind=robotics&need=150000, for the list this computer remembers, and ?saved&kind=robotics for the saved ones
// or ?building=-117.61808,33.88447&kind=robotics&amps=3000
// or ?owner=1204&kind=robotics&need=200000, for everything one owner has with room for that
// where &filed=true leaves out the ones whose power is only a guess
// Any of those last ones can have a month it must be running by and the service a client asked for, as &by=2027-10&wants=4,000+amps

type Target =
  | { view: "list" | "site"; ask: Ask; spot: Spot }
  | { view: "find"; need: Need }
  | { view: "building"; fit: Fit; at: { lon: number; lat: number } }
  | ({ view: "ranked" } & Asked)
  | ({ view: "saved" } & Client)
  | ({ view: "owner"; owner: number } & Asked)
  | { view: "land" };

const pair = (lon: number, lat: number) => `${lon},${lat}`;
const split = (s: string) => s.split(",").map(Number) as [number, number];

export function toBuilding({ lon, lat }: { lon: number; lat: number }, { kind, ...rest }: Fit) {
  const set = Object.entries(rest).filter(([, v]) => v);
  return `./?building=${pair(lon, lat)}&kind=${kind}&${new URLSearchParams(set.map(([k, v]) => [k, String(v)]))}`
    .replaceAll("%2C", ",")
    .replace(/&$/, "");
}

export function toLink(view: string, ask?: Ask | Need, site?: Site) {
  const q = new URLSearchParams();
  if (ask) {
    q.set("kind", ask.kind);
    q.set("sqft", String(ask.sqft));
    if ("mw" in ask && ask.mw) q.set("mw", String(ask.mw));
    if ("by" in ask && ask.by) q.set("by", ask.by);
    if ("wants" in ask && ask.wants) q.set("wants", ask.wants);
    if ("filed" in ask && ask.filed) q.set("filed", "true");
    if (ask.where) {
      q.set("in", ask.where.label);
      if (ask.where.states) q.set("states", ask.where.states.join(","));
      else q.set("near", pair(ask.where.lon, ask.where.lat));
      q.set("as", ask.where.kind);
    }
  }
  if (site) q.set("at", pair(site.lon, site.lat));
  const what = site?.id ? `site=${site.id}` : view;
  return view === "start" ? "./" : `./?${what}${ask ? `&${q}`.replaceAll("%2C", ",") : ""}`;
}

export function fromLink(search: string): Target | null {
  const q = new URLSearchParams(search);
  if (q.has("land")) return { view: "land" };
  const by = q.get("by")?.match(/^20\d\d-(0[1-9]|1[0-2])$/)?.[0] ?? null;
  const client = { kind: q.get("kind") ?? "robotics", by, wants: asService(q.get("wants") ?? "") };
  const runs = { ...client, need: Number(q.get("need")) || null };
  if (q.has("saved")) return { view: "saved", ...client };
  if (q.has("ranked")) return { view: "ranked", ...runs };
  if (Number(q.get("owner"))) return { view: "owner", owner: Number(q.get("owner")), ...runs };
  const kind = q.get("kind"),
    building = q.get("building"),
    sqft = Number(q.get("sqft"));
  if (building && kind) {
    const [lon, lat] = split(building);
    return {
      view: "building",
      at: { lon, lat },
      fit: {
        ...client,
        amps: Number(q.get("amps")) || null,
        volts: Number(q.get("volts")) || null,
        space: Number(q.get("space")) || null,
        main: Number(q.get("main")) || null,
        suite: q.get("suite"),
        whose: (["suite", "other"] as const).find((w) => w === q.get("whose")) ?? null,
      },
    };
  }
  if (!kind || !sqft || !(q.has("list") || q.has("site") || q.has("find"))) return null;
  const label = q.get("in"),
    near = q.get("near"),
    [lon, lat] = near ? split(near) : [0, 0];
  const where: Place | null = label
    ? {
        kind: q.get("as") ?? "town",
        label,
        sub: "",
        lon,
        lat,
        states: q.get("states")?.split(","),
      }
    : null;
  if (q.has("find")) return { view: "find", need: { ...client, sqft, where, filed: q.has("filed") } };
  const at = q.get("at"),
    spot: Spot = { id: Number(q.get("site")) || null };
  if (at) [spot.lon, spot.lat] = split(at);
  return { view: q.has("list") ? "list" : "site", ask: { kind, sqft, mw: Number(q.get("mw")) || null, where }, spot };
}
