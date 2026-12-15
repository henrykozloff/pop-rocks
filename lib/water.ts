import { indexPolys, polysAt, type PolyIndex, type PolyRow } from "./polygons";

// Which community water system serves a site, from EPA's water system service areas (version 3),
// built by scripts/build_water.py into one file per state. A state loads the first time a site
// in it is picked.

type System = [pwsid: string, name: string, pop: number, modeled: number];
type StateFile = { state: string; source: string; asOf: string; url: string; scale: number; systems: System[]; polys: PolyRow[] };
type State = { file: StateFile; ix: PolyIndex };

export type SiteWater =
  | { status: "system"; pwsid: string; name: string; pop: number; modeled: boolean; others: string[]; source: string; url: string }
  | { status: "none"; note: string };

const states = new Map<string, Promise<State | null>>();

function ringArea(ring: number[][]) {
  let a = 0;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) a += (ring[j][0] + ring[i][0]) * (ring[j][1] - ring[i][1]);
  return Math.abs(a / 2);
}

function loadState(st: string) {
  if (!states.has(st))
    states.set(
      st,
      fetch(`data/water/${st}.json`)
        .then((r) => (r.ok ? (r.json() as Promise<StateFile>) : null))
        .then((file) => (file ? { file, ix: indexPolys(file.polys, file.scale, 0.05) } : null))
        .catch(() => null),
    );
  return states.get(st)!;
}

// state is the site's two letter state code.
export async function waterAt(lon: number, lat: number, state: string | null): Promise<SiteWater> {
  const s = state ? await loadState(state) : null;
  if (!s) return { status: "none", note: "No water system file for this state." };
  const hits = polysAt(s.ix, lon, lat);
  if (!hits.length)
    return {
      status: "none",
      note: "No community water system mapped here. The site may need its own well, or an agreement with the nearest system to extend a main.",
    };
  // Where service areas overlap (a city inside a regional wholesaler), the smallest one is the
  // system that serves this spot, as with power utilities.
  hits.sort((a, b) => ringArea(a.rings[0]) - ringArea(b.rings[0]));
  const ids = [...new Set(hits.map((h) => h.id))];
  const [pwsid, name, pop, modeled] = s.file.systems[ids[0]];
  const others = ids.slice(1, 3).map((i) => s.file.systems[i][1]);
  return { status: "system", pwsid, name, pop, modeled: modeled === 1, others, source: s.file.source, url: s.file.url };
}
