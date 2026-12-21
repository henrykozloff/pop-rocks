import { parseCoords } from "@/lib/places";
import { USES, type Need, type UseId } from "@/lib/uses";

// The picked site and project live after the # in the address, like #at=39.0437,-77.4875&for=datacenter&mw=100,
// so a reload or a bookmark comes back to the same answer.

type Place = { lon: number; lat: number; name: string | null };

export function writePlace(site: Place, need: Need) {
  const q = new URLSearchParams({ at: `${site.lat.toFixed(5)},${site.lon.toFixed(5)}`, for: need.use, mw: String(need.mw) });
  if (site.name) q.set("name", site.name);
  history.replaceState(null, "", `#${q}`);
}

export function readPlace(): { site: Place; need: Need | null } | null {
  const q = new URLSearchParams(location.hash.slice(1));
  const at = parseCoords(q.get("at") ?? "");
  if (!at) return null;
  const use = USES.find((u) => u.id === q.get("for"))?.id as UseId | undefined;
  const mw = Number(q.get("mw"));
  return { site: { ...at, name: q.get("name") }, need: use ? { use, mw: mw > 0 ? mw : USES.find((u) => u.id === use)!.startMw } : null };
}

export function forgetPlace() {
  history.replaceState(null, "", location.pathname + location.search);
}
