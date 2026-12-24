export const count = (n: number) => Math.round(n).toLocaleString("en-US");

export function mw(v: number) {
  const a = Math.abs(v);
  if (a >= 1000) return `${(v / 1000).toFixed(1)} GW`;
  return `${a >= 20 ? Math.round(v) : v.toFixed(1).replace(/\.0$/, "")} MW`;
}

export function money(d: number) {
  if (d >= 1e6) return `$${(d / 1e6).toFixed(1)} million`;
  return `$${count(Math.round(d / 1000) * 1000)}`;
}

// 0 is midnight
export function hour(h: number) {
  const t = Math.floor(h) % 24;
  return `${t % 12 || 12} ${t < 12 ? "AM" : "PM"}`;
}

export const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
