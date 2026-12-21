// Jobs and pay in a site's county, from public/data/labor.json (built by scripts/build_labor.py
// from BLS QCEW, private employers). Tells a site team how deep the local labor pool is for
// factory, warehouse and trucking work, and what it costs.

import { countyText } from "./places";

export type LaborFile = {
  source: string;
  url: string;
  asOf: string;
  fields: string[];
  us: Record<"manufacturing" | "warehousing" | "trucking" | "all", { jobs: number; wage: number }>;
  counties: Record<string, (number | null)[]>;
};

export type LaborRow = {
  id: "manufacturing" | "warehousing" | "trucking" | "all";
  name: string;
  jobs: number | null; // null when BLS hides it (too few employers)
  wage: number | null; // average weekly wage, dollars
  lq: number | null; // share of the county's jobs vs the US share, 1.0 is average
  usWage: number;
};
export type SiteLabor = { county: string; asOf: string; source: string; url: string; rows: LaborRow[] };

const ROWS = [
  { id: "manufacturing", name: "Manufacturing", jobs: "mfg_jobs", wage: "mfg_wage", lq: "mfg_lq" },
  { id: "warehousing", name: "Warehousing", jobs: "wh_jobs", wage: "wh_wage", lq: "wh_lq" },
  { id: "trucking", name: "Trucking", jobs: "tr_jobs", wage: "tr_wage", lq: "tr_lq" },
  { id: "all", name: "All private work", jobs: "all_jobs", wage: "all_wage", lq: null },
] as const;

// county is the app's "Name County, ST".
export function laborAt(labor: LaborFile | undefined, county: string | null): SiteLabor | null {
  if (!labor || !county) return null;
  const m = county.match(/^(.*) County, ([A-Z]{2})$/);
  const row = m ? labor.counties[`${m[1]}|${m[2]}`] : undefined;
  if (!row) return null;
  const get = (f: string | null) => (f ? (row[labor.fields.indexOf(f)] ?? null) : null);
  return {
    county,
    asOf: labor.asOf,
    source: labor.source,
    url: labor.url,
    rows: ROWS.map((r) => ({ id: r.id, name: r.name, jobs: get(r.jobs), wage: get(r.wage), lq: get(r.lq), usWage: labor.us[r.id].wage })),
  };
}

export const fmtJobs = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 10000 ? `${Math.round(n / 1000)}k` : n.toLocaleString("en-US"));
export const fmtWage = (w: number) => `$${w.toLocaleString("en-US")} a week`;

// "12% above the US average" or "about the US average".
export function vsUs(wage: number, us: number) {
  const pct = Math.round((wage / us - 1) * 100);
  if (Math.abs(pct) < 3) return "about the US average";
  return `${Math.abs(pct)}% ${pct > 0 ? "above" : "below"} the US average`;
}

// "1.4 times the US share of jobs" for the location quotient.
export function lqText(lq: number) {
  if (lq >= 0.9 && lq <= 1.1) return "about the US share of jobs";
  if (lq < 0.05) return "far below the US share of jobs";
  return `${lq.toFixed(1)} times the US share of jobs`;
}

// One fact line for the memo and chat: only numbers from the file.
export function laborLine(l: SiteLabor | null) {
  if (!l) return "";
  const parts = l.rows.map((r) =>
    r.jobs == null || r.wage == null
      ? `${r.name.toLowerCase()}: not disclosed by BLS`
      : `${r.name.toLowerCase()} ${fmtJobs(r.jobs)} jobs at ${fmtWage(r.wage)} on average (${vsUs(r.wage, r.usWage)}${r.lq != null ? `, ${lqText(r.lq)}` : ""})`,
  );
  return `Jobs and pay in ${countyText(l.county)} (BLS QCEW, ${l.asOf}, private employers): ${parts.join("; ")}`;
}
