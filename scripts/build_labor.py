"""Builds data/app/labor.json: jobs and pay by county for factory work.

Source: BLS Quarterly Census of Employment and Wages (QCEW), private employers, made by
`python3 scripts/data/fetch.py qcew`: data/clean/qcew_county_<year>q<q>.csv, plus BLS's county
names in data/raw/qcew/area_titles.csv.

For each county: jobs, average weekly wage and location quotient (how concentrated the work is
compared with the whole US, 1.0 is average) for manufacturing (NAICS 31 to 33), warehousing
(493) and trucking (484), plus jobs and average weekly wage for all private work. BLS hides an
industry in a county when it has only a few employers; those values stay null and the app says
so. The US numbers come from the same files.

Counties are keyed the way the app names them ("Name|ST" from data/app/counties.json),
matched on the name without its suffix, as scripts/build_queue.py does. Six cities share a name
with the county beside them and get their own key ("Baltimore city|MD"). Connecticut now reports by planning region, which doesn't
match the county map, so its counties have no row. Its nine regions are kept by where their middles are instead.

Usage (from the repo root):  python scripts/build_labor.py
"""

import csv, glob, json, re
from pathlib import Path

from build_queue import county_names, norm

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "qcew"
OUT = ROOT / "data" / "app" / "labor.json"

INDUSTRIES = {"manufacturing": "31_33", "warehousing": "493", "trucking": "484", "all": "10"}
FIELDS = [
    "mfg_jobs",
    "mfg_wage",
    "mfg_lq",
    "wh_jobs",
    "wh_wage",
    "wh_lq",
    "tr_jobs",
    "tr_wage",
    "tr_lq",
    "all_jobs",
    "all_wage",
]
STATES = {
    "Alabama": "AL",
    "Arizona": "AZ",
    "Arkansas": "AR",
    "California": "CA",
    "Colorado": "CO",
    "Connecticut": "CT",
    "Delaware": "DE",
    "District of Columbia": "DC",
    "Florida": "FL",
    "Georgia": "GA",
    "Idaho": "ID",
    "Illinois": "IL",
    "Indiana": "IN",
    "Iowa": "IA",
    "Kansas": "KS",
    "Kentucky": "KY",
    "Louisiana": "LA",
    "Maine": "ME",
    "Maryland": "MD",
    "Massachusetts": "MA",
    "Michigan": "MI",
    "Minnesota": "MN",
    "Mississippi": "MS",
    "Missouri": "MO",
    "Montana": "MT",
    "Nebraska": "NE",
    "Nevada": "NV",
    "New Hampshire": "NH",
    "New Jersey": "NJ",
    "New Mexico": "NM",
    "New York": "NY",
    "North Carolina": "NC",
    "North Dakota": "ND",
    "Ohio": "OH",
    "Oklahoma": "OK",
    "Oregon": "OR",
    "Pennsylvania": "PA",
    "Rhode Island": "RI",
    "South Carolina": "SC",
    "South Dakota": "SD",
    "Tennessee": "TN",
    "Texas": "TX",
    "Utah": "UT",
    "Vermont": "VT",
    "Virginia": "VA",
    "Washington": "WA",
    "West Virginia": "WV",
    "Wisconsin": "WI",
    "Wyoming": "WY",
}

# Cities that stand apart from a county of the same name, by FIPS code
CITIES = {
    "24510": "Baltimore city|MD",
    "29510": "St. Louis city|MO",
    "51760": "Richmond city|VA",
    "51620": "Franklin city|VA",
    "51770": "Roanoke city|VA",
    "51600": "Fairfax city|VA",
}

# The middles of Connecticut's planning regions, from the Census Bureau's 2024 gazetteer of counties
REGIONS = {
    "09110": ("Capitol", -72.575886, 41.81697),
    "09120": ("Greater Bridgeport", -73.209401, 41.184558),
    "09130": ("Lower Connecticut River Valley", -72.493525, 41.420307),
    "09140": ("Naugatuck Valley", -73.087906, 41.518931),
    "09150": ("Northeastern Connecticut", -71.972655, 41.842375),
    "09160": ("Northwest Hills", -73.221494, 41.854809),
    "09170": ("South Central Connecticut", -72.837024, 41.290167),
    "09180": ("Southeastern Connecticut", -72.101666, 41.484769),
    "09190": ("Western Connecticut", -73.44655, 41.279055),
}


def regions(by_fips: dict) -> list[list]:
    """[name, lon, lat, factory jobs, their weekly pay] for each, with nothing where BLS hides it."""
    factory = lambda fips, f: num(by_fips.get(fips, {}).get("manufacturing", {}).get(f), int)
    return [[*spot, factory(fips, "jobs"), factory(fips, "avg_weekly_wage")] for fips, spot in REGIONS.items()]


def num(v, kind=float):
    return kind(float(v)) if v not in ("", None) else None


def main():
    clean = sorted(glob.glob(str(ROOT / "data" / "clean" / "qcew_county_*.csv")))[-1]
    year, q = re.search(r"(\d{4})q(\d)", clean).groups()
    titles = {r["area_fips"]: r["area_title"] for r in csv.DictReader(open(RAW / "area_titles.csv", newline=""))}
    names = county_names()

    by_fips = {}
    for r in csv.DictReader(open(clean, newline="")):
        by_fips.setdefault(r["county_fips"], {})[r["industry"]] = r

    # US private totals from the raw files, to compare each county with.
    us = {}
    for ind, code in INDUSTRIES.items():
        for r in csv.DictReader(open(RAW / f"{year}q{q}_{code}.csv", newline="")):
            if r["area_fips"] == "US000" and r["own_code"] == "5":
                us[ind] = {"jobs": int(r["month3_emplvl"]), "wage": int(r["avg_wkly_wage"])}

    counties, unmatched = {}, []
    for fips, rows in by_fips.items():
        m = re.match(r"^(.*), ([A-Za-z .]+)$", titles.get(fips, ""))
        if not m or m.group(2) not in STATES:
            continue  # Alaska, Hawaii, Puerto Rico and statewide rows
        st = STATES[m.group(2)]
        key = CITIES.get(fips) or names.get(f"{norm(m.group(1))}|{st}")
        if not key:
            unmatched.append(titles[fips])
            continue

        def get(ind, f, kind=float):
            return num(rows.get(ind, {}).get(f), kind)

        row = [
            get("manufacturing", "jobs", int),
            get("manufacturing", "avg_weekly_wage", int),
            get("manufacturing", "location_quotient"),
            get("warehousing", "jobs", int),
            get("warehousing", "avg_weekly_wage", int),
            get("warehousing", "location_quotient"),
            get("trucking", "jobs", int),
            get("trucking", "avg_weekly_wage", int),
            get("trucking", "location_quotient"),
            get("all", "jobs", int),
            get("all", "avg_weekly_wage", int),
        ]
        counties[key] = row

    out = {
        "source": "BLS Quarterly Census of Employment and Wages, private employers",
        "url": "https://www.bls.gov/cew/",
        "asOf": f"{year} Q{q}",
        "fields": FIELDS,
        "us": us,
        "counties": dict(sorted(counties.items())),
        "regions": regions(by_fips),
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    hidden = sum(1 for r in counties.values() if r[0] is None)
    print(
        f"wrote {OUT.relative_to(ROOT)}: {len(counties):,} counties for {year} Q{q}, {OUT.stat().st_size / 1e3:.0f} KB; "
        f"manufacturing hidden by BLS in {hidden:,}"
    )
    print(
        f"not matched to the county map ({len(unmatched)}):",
        ", ".join(sorted(unmatched)[:12]),
        "..." if len(unmatched) > 12 else "",
    )
    print("US private:", us)


if __name__ == "__main__":
    main()
