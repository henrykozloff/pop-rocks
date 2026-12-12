// Address search. Uses the free US Census Bureau geocoder.
// The Mac app looks addresses up through its own local server (./geocode), which
// avoids browser cross-site limits. The typed address is sent to the Census Bureau.

export type GeoHit = { label: string; lon: number; lat: number };

export function looksLikeAddress(q: string) {
  const t = q.trim();
  return /^\d+[a-z]?\s+[a-z0-9]/i.test(t) && /[a-z]{2,}/i.test(t) && !/^-?\d+(\.\d+)?[,\s]+-?\d+(\.\d+)?$/.test(t);
}

type CensusReply = { result?: { addressMatches?: { matchedAddress: string; coordinates: { x: number; y: number } }[] } };

const CENSUS = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress";

function parse(json: CensusReply): GeoHit[] {
  return (json.result?.addressMatches ?? []).slice(0, 5).map((m) => ({ label: m.matchedAddress, lon: m.coordinates.x, lat: m.coordinates.y }));
}

export class GeocodeUnavailable extends Error {}

export async function geocode(address: string): Promise<GeoHit[]> {
  const qs = `address=${encodeURIComponent(address.trim())}&benchmark=Public_AR_Current&format=json`;
  // 1. The desktop app's local route
  try {
    const res = await fetch(`geocode?${qs}`, { signal: AbortSignal.timeout(15000) });
    if (res.ok && (res.headers.get("content-type") ?? "").includes("json")) return parse(await res.json());
  } catch {
    // not the desktop app
  }
  // 2. Straight to the Census Bureau, which works where the browser allows it
  try {
    const res = await fetch(`${CENSUS}?${qs}`, { signal: AbortSignal.timeout(15000) });
    if (res.ok) return parse(await res.json());
  } catch {
    // blocked here
  }
  throw new GeocodeUnavailable("Address lookup did not respond. It works in the Pop Rocks Mac app with an internet connection.");
}
