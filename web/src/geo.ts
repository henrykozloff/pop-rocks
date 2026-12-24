// The flat map's projection, the same one poprocks/albers.py uses: Albers equal area for the lower 48,
// in kilometers, with the middle of the country near zero.
const A = 6378.137,
  F = 1 / 298.257222101;
const E2 = 2 * F - F * F,
  E = Math.sqrt(E2),
  RAD = Math.PI / 180;
const LAT0 = 23 * RAD,
  LAT1 = 29.5 * RAD,
  LAT2 = 45.5 * RAD,
  LON0 = -96 * RAD;
const NORTH = 1600;

const q = (p: number) => {
  const s = Math.sin(p);
  return (1 - E2) * (s / (1 - E2 * s * s) - Math.log((1 - E * s) / (1 + E * s)) / (2 * E));
};
const m = (p: number) => Math.cos(p) / Math.sqrt(1 - E2 * Math.sin(p) ** 2);
const N = (m(LAT1) ** 2 - m(LAT2) ** 2) / (q(LAT2) - q(LAT1));
const C = m(LAT1) ** 2 + N * q(LAT1);
const RHO0 = (A * Math.sqrt(C - N * q(LAT0))) / N;

export type XY = { x: number; y: number };

export function project(lon: number, lat: number): XY {
  const rho = (A * Math.sqrt(C - N * q(lat * RAD))) / N,
    theta = N * (lon * RAD - LON0);
  return { x: rho * Math.sin(theta), y: RHO0 - rho * Math.cos(theta) - NORTH };
}

export function unproject(x: number, y: number) {
  const dy = RHO0 - (y + NORTH),
    rho = Math.hypot(x, dy),
    theta = Math.atan2(x, dy);
  const k = (C - ((rho * N) / A) ** 2) / N;
  let p = Math.asin(k / 2);
  for (let i = 0; i < 4; i++) {
    const s = Math.sin(p);
    p +=
      ((1 - E2 * s * s) ** 2 / (2 * Math.cos(p))) *
      (k / (1 - E2) - s / (1 - E2 * s * s) + Math.log((1 - E * s) / (1 + E * s)) / (2 * E));
  }
  return { lon: (LON0 + theta / N) / RAD, lat: p / RAD };
}
