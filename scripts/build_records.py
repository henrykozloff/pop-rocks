"""Builds data/app/records.json: what is on record about a building's own electricity.

  permits   the city permits that name a building's main service, from data/clean/service_permits.csv
  meters    the electricity its owner reported for a year, from data/clean/metered_buildings.csv
  listings  the service a broker's page says it has, from the rows of data/truth/services.csv that name a building
  contracts the power a utility or New York State promised someone there, from data/truth/contracts.csv
  solar     the panels already on its roof, from data/clean/roof_solar.csv

All are kept by the spot of the building's middle, the way a link to its page says it.

Usage (from the repo root):  python scripts/build_records.py
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks import comps  # noqa: E402
from poprocks.buildings import Buildings  # noqa: E402

CLEAN, OUT = ROOT / "data" / "clean", ROOT / "data" / "app" / "records.json"
# A few buildings on the map turn out to be homes or hotels once a permit is read, and those services aren't a shop's
HOMES = re.compile(r"\bapts?\b|apartment|resident|hotel|dwelling|condo", re.I)
CITIES = json.loads((ROOT / "scripts" / "permit_cities.json").read_text())
# Whose rule each report was filed under, and where to read more
REPORTS = {
    "California": (
        "the California Energy Commission",
        "https://www.energy.ca.gov/programs-and-topics/programs/building-energy-benchmarking-program",
    ),
    "Seattle": ("the City of Seattle", "https://cos-data.seattle.gov/d/teqw-tu6e"),
    "New York City": ("New York City", "https://data.cityofnewyork.us/d/5zyy-y8am"),
    "Denver": ("the City of Denver", "https://denvergov.org/energizedenver"),
    "Philadelphia": (
        "the City of Philadelphia",
        "https://opendataphilly.org/datasets/large-building-energy-benchmarking-data/",
    ),
}
DEALS = {
    "KY": {
        "name": "Kentucky Public Service Commission, special contracts between utilities and big customers",
        "short": "Kentucky contracts",
        "as_of": "Dec 2026",
    },
    "NY": {
        "name": "New York Power Authority, power set aside for businesses",
        "short": "New York Power Authority",
        "as_of": "Dec 2026",
    },
}
SOLAR = {
    "New Jersey": {
        "name": "New Jersey Department of Environmental Protection, solar behind the meter",
        "short": "New Jersey DEP",
        "as_of": "Dec 2026",
        "url": "https://mapsdep.nj.gov/arcgis/rest/services/Features/Utilities/MapServer/22",
    },
    "survey": {
        "name": "US Geological Survey and Berkeley Lab, Large-Scale Solar Photovoltaic Database",
        "short": "USGS solar survey",
        "as_of": "Apr 2026",
        "url": "https://energy.usgs.gov/uspvdb/",
    },
}
# Meters that were made public some other way. These say so in their own words
OTHERS = {
    "Massachusetts": "Reported by the owner to the State of Massachusetts",
    "City of Tallahassee": "The city's own bond report, from what its utility billed",
    "Snohomish County PUD": "The Daily Herald, from the utility's records",
}


def page(c: dict) -> str:
    """Where a person can look a city's permits up."""
    if "page" in c:
        return c["page"]
    if "/resource/" in c["url"]:
        return c["url"].replace("/resource/", "/d/").removesuffix(".json")
    return c["url"].removesuffix("/query")


def year(day: str) -> int | None:
    """Out of 2023-04-10, or 04/10/23 the way Dallas writes it. Tucson leaves some of them empty."""
    if long := re.match(r"\d{4}", day):
        return int(long[0])
    short = re.search(r"/(\d\d)$", day)
    return 2000 + int(short[1]) if short else None


def read(name: str) -> list[dict]:
    with (CLEAN / f"{name}.csv").open(encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["building"]]


def main():
    known = Buildings().middles
    here = lambda r: tuple(map(float, r["building"].split(","))) in known
    permits: dict[str, list] = defaultdict(list)
    # The words on the page have to show the amps, which a permit for a change to earlier plans doesn't always do
    shows = lambda r: r["amps"] in re.sub(r"[ ,]", "", r["words"])
    found = [r for r in read("service_permits") if here(r) and shows(r)]
    homes = {r["building"] for r in found if HOMES.search(r["words"])}
    for r in (r for r in found if r["building"] not in homes):
        permits[r["building"]].append(
            {
                "city": CITIES[r["source"]]["name"],
                "url": page(CITIES[r["source"]]),
                "number": r["number"],
                "year": year(r["day"]),
                "amps": int(r["amps"]),
                "count": int(r["count"]),
                "volts": int(r["volts"] or 0),
                "covers": r["covers"],
                "words": r["words"],
            }
        )
    for spot, its in permits.items():
        # One job is often on file more than once: under its number twice, or as a building and an electrical permit
        for same in (lambda p: (p["city"], p["number"], p["amps"]), lambda p: (p["city"], p["words"])):
            its = {same(p): p for p in sorted(its, key=lambda p: p["year"] or 0)}.values()  # the last one stays
        permits[spot] = sorted(its, key=lambda p: -(p["year"] or 0))
    meters = {
        r["building"]: {"kwh": int(r["kwh"]), "sqft": int(r["sqft"]), "year": int(r["year"]), "source": r["source"]}
        for r in filter(here, read("metered_buildings"))
    }
    reports = {k: {"name": name, "url": url} for k, (name, url) in REPORTS.items()}
    # The robot warehouses whose meters are known from somewhere else. Their roof is what the map has, floors and all
    with (ROOT / "data" / "truth" / "robot_warehouses.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["building"] and r["building"] not in meters:
                meters[r["building"]] = {k: int(r[k]) for k in ("kwh", "sqft", "year")} | {"source": r["source"]}
                if r["source"] in OTHERS:
                    reports[r["source"]] = {"name": r["source"], "url": r["meter_url"], "said": OTHERS[r["source"]]}
    listings = {
        r["building"]: {"amps": round(r["amps"]), "words": r["quote"], "url": r["url"], "list": r["list"]}
        for r in comps.listings()
        if r["building"] and here(r)
    }
    contracts = {}
    with (ROOT / "data" / "truth" / "contracts.csv").open(encoding="utf-8") as f:
        for r in filter(here, csv.DictReader(f)):
            told = {k: r[k] for k in ("who", "unit", "is", "url")}
            contracts[r["building"]] = told | {"power": int(r["power"]), "year": int(r["year"]), "source": r["state"]}
    solar = {
        r["building"]: {"kw": int(r["kw"]), "year": int(r["year"] or 0), "feeds": r["feeds"], "source": r["source"]}
        for r in filter(here, read("roof_solar"))
    }
    told = {"permits": permits, "contracts": contracts, "meters": meters, "listings": listings, "solar": solar}
    told["reports"] = reports | DEALS | SOLAR
    OUT.write_text(json.dumps(told, separators=(",", ":")))
    whole = sum(any(p["covers"] == "building" for p in its) for its in permits.values())
    print(f"{len(permits):,} buildings with a permit, {whole:,} of them for the whole building's service")
    print(f"{len(listings):,} buildings whose listing says what they have")
    print(f"{len(contracts):,} buildings with a power contract")
    print(f"{len(meters):,} buildings with a metered year")
    print(f"{len(solar):,} buildings with solar on the roof")
    print(
        f"{len({*permits, *contracts, *meters, *listings, *solar}):,} buildings with any of these. {OUT.stat().st_size / 1e6:.1f} MB"
    )


if __name__ == "__main__":
    main()
