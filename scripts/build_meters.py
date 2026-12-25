"""Builds three small files of real, metered electricity from what scripts/data/fetch.py meters downloads.

data/clean/metered_buildings.csv  warehouses and factories of 50,000 square feet and up in California and four cities,
                                  from the reports their owners file, one row a building. `building` is the spot
                                  its page in the app opens by, when it can be told which roof it is.
data/clean/metered_plants.csv     factories and warehouses across the country, from the visits engineers make for the
                                  Department of Energy. No names or addresses, but most say what peak they are billed for.
data/clean/metered_survey.csv     the warehouses in the Energy Information Administration's survey of buildings. No places
                                  either. 2018 is the newest, and 1986 to 1995 say what the highest peak of the year was.

A meter says what a building draws. It doesn't say how big its electrical service is.

Usage (from the repo root):  python scripts/data/fetch.py meters
                             python scripts/build_meters.py          about a minute, most of it finding the roofs
"""

from __future__ import annotations

import csv
import io
import re
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

import shapely

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks.atlas import miles_between  # noqa: E402
from poprocks.engine import Engine  # noqa: E402
from poprocks.placing import core, halves  # noqa: E402
from poprocks.records import spot  # noqa: E402

RAW, CLEAN = ROOT / "data" / "raw" / "meters", ROOT / "data" / "clean"

KBTU = 3.412142  # in a kWh
SMALLEST = 50_000  # square feet, the same as the app's list of buildings
SINCE = 2010  # plant visits before this are too old to say much about a plant today,
RECENT = 2022  # and owners' reports before this about a building
TYPES = {
    "Distribution Center": "Distribution center",
    "Non-Refrigerated Warehouse": "Warehouse",
    "Refrigerated Warehouse": "Cold storage",
    "Manufacturing/Industrial Plant": "Factory",
}
# kWh a square foot a year that can't be right. Under the first a building is empty or a meter is missing. Over the
# second somebody mixed up units: the coldest warehouse in the files that adds up uses 88, and a chip plant about 160.
EMPTY, WRONG = 0.25, {"Factory": 1000}
WRONG_STORED = 100
HOURS = 8760
SAME = 0.10  # how far the roof on the map can be from the size on the report, when nothing else backs up a match
TWICE = 2  # how far when the address is right, or when the report's coordinates are inside the roof
NEAR = 0.25  # miles from the report's coordinates that a roof told by its address may stand

COLUMNS = "building,source,source_id,address,city,state,zip,lon,lat,type,sqft,year,kwh,solar_kwh,kwh_sqft"
SURVEY_COLUMNS = "year,building,type,sqft,kwh,kwh_sqft,peak_kw"
PLANT_COLUMNS = "visit,year,state,naics,makes,sqft,hours,kwh,kwh_sqft,peak_kw"


def number(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def believable(kind: str, sqft: float, kwh: float) -> bool:
    return sqft >= SMALLEST and EMPTY <= kwh / sqft <= WRONG.get(kind, WRONG_STORED)


def true_peak(peak_kw: float, kwh: float) -> float | None:
    """A peak can't be under the average, and one over twelve times it is a typo or one meter of many."""
    return peak_kw if kwh / HOURS <= peak_kw <= 12 * kwh / HOURS else None


# ---------- the files ----------


def sheet(file, name: str | None = None, skip: int = 0):
    """A spreadsheet's rows as dicts."""
    import openpyxl

    book = openpyxl.load_workbook(file, read_only=True)
    rows = (book[name] if name else book.active).iter_rows(min_row=skip + 1, values_only=True)
    head = next(rows)
    return (dict(zip(head, r)) for r in rows)


def california():
    for year in range(RECENT, 2026):
        yield from california_in(year)


def california_in(year: int):
    kwh = lambda r, column: number(r[column]) / KBTU
    for r in sheet(RAW / f"california_{year}.xlsx", skip=2):
        # Keep a whole year read off a meter. The state doesn't check that a report has every meter in the building, so
        # some of the lowest figures here are only part of one
        full = r["Alert - Energy Meter has less than 12 full calendar months of data"] == "Ok"
        if not full or str(r["Used Estimated Energy Values"]) != "False" or not r["Address 1"]:
            continue
        bought = kwh(r, "Electricity Use - Grid Purchase (kBtu)")
        yield {
            "source_id": str(r["Portfolio Manager Property ID"]),
            "address": str(r["Address 1"]).title(),
            "city": str(r["City"]).title(),
            "state": "CA",
            "zip": r["Postal Code"],
            "lon": r["Longitude"],
            "lat": r["Latitude"],
            "type": TYPES.get(r["Primary Property Type - Portfolio Manager-Calculated"]),
            "sqft": number(r["Property GFA - Calculated (Buildings) (ft²)"]),
            "year": year,
            "bought": bought,
            "solar_kwh": kwh(r, "Electricity Use – Generated from Onsite Renewable Systems and Used Onsite (kBtu)"),
            "one": str(r["Number of Buildings"]) == "1",
        }


def others(city: str):
    """The last year each building in the city's file was something other than a warehouse or a factory."""
    for r in csv.DictReader((RAW / f"{city}_others.csv").open()):
        yield {"source_id": r["id"], "year": int(r["year"]), "type": None}


def seattle():
    yield from others("seattle")
    for r in csv.DictReader((RAW / "seattle.csv").open()):
        if r["compliancestatus"] == "Compliant" and r["demolished"] != "true":
            yield {
                "source_id": r["osebuildingid"],
                "address": r["address"].title(),
                "city": "Seattle",
                "state": "WA",
                "zip": r["zipcode"],
                "lon": r["longitude"],
                "lat": r["latitude"],
                "type": TYPES.get(r["largestpropertyusetype"]),
                "sqft": number(r["selfreportgfabuildings"]) or number(r["propertygfabuildings"]),
                "year": int(r["datayear"]),
                "bought": number(r["electricity_kwh"]),
                "one": r["numberofbuildings"] == "1",
            }


def new_york_city():
    # It has a "maximum demand" too, but the city says that's the highest of any one meter and not the building's peak
    yield from others("new_york_city")
    rows = list(csv.DictReader((RAW / "new_york_city.csv").open()))
    campuses = {(r["report_year"], r["parent_property_id"]) for r in rows}  # their buildings are listed one by one
    for r in rows:
        whole = r["metered_areas_energy"] == "Whole Property" and r["estimated_data_flag"] != "Yes"
        months = r["alert_energy_meter_has_less"] == r["alert_energy_meter_has_gaps"] == "Ok"
        if whole and months and (r["report_year"], r["property_id"]) not in campuses:
            yield {
                "source_id": r["property_id"],
                "address": " ".join(r["address_1"].split()),
                "city": r["city"].title(),
                "state": "NY",
                "zip": r["postal_code"],
                "lon": r["longitude"],
                "lat": r["latitude"],
                "type": TYPES.get(r["primary_property_type"]),
                "sqft": number(r["property_gfa_calculated_1"]),
                "year": int(r["report_year"]),
                "bought": number(r["electricity_use_grid_purchase_1"]),
                "solar_kwh": number(r["electricity_use_generated"]),
                "one": r["number_of_buildings"] == "1",
            }


def denver():
    for year in (2023, 2024, 2025):
        for r in sheet(RAW / f"denver_{year}.xlsx"):
            if r["Compliance Status"] == "in compliance" and r["Street"]:
                yield {
                    "source_id": r["Building ID"],
                    "address": r["Street"].title(),
                    "city": "Denver",
                    "state": "CO",
                    "zip": r["Zipcode"],
                    "type": TYPES.get(str(r["Master Property Type"]).title()),
                    "sqft": number(r["Master Sq Ft"]),
                    "year": year,  # its "Reporting Year" is the one after
                    "bought": number(r["Electricity Use - Grid Purchase (KWh)"]),
                    "solar_kwh": number(r["Electricity Use Onsite Renewable (kWh)"]),
                    "one": r["Address Type"] == "building",
                }


def philadelphia():
    for r in csv.DictReader((RAW / "philadelphia_2024.csv").open(encoding="utf-8-sig")):
        yield {
            "source_id": r["portfolio_manager_id"],
            "address": r["street_address"].title(),
            "city": "Philadelphia",
            "state": "PA",
            "zip": r["postal_code"],
            "lon": r["x_lon"],
            "lat": r["y_lat"],
            "type": TYPES.get(r["primary_prop_type_epa_calc"]),
            "sqft": number(r["total_floor_area_bld_pk_ft2"]),  # with its parking, the only size there is
            "year": 2024,
            "bought": number(r["electric_use_kbtu"]) / KBTU,
            "one": r["num_of_buildings"] == "1",
        }


SOURCES = {
    "California": california,
    "Seattle": seattle,
    "New York City": new_york_city,
    "Denver": denver,
    "Philadelphia": philadelphia,
}


def clean(source: str, rows) -> list[dict]:
    """The newest believable report for each building, if the building is still what that report calls it."""
    best, now = {}, {}
    for r in rows:
        if r["year"] < RECENT:
            continue
        building = r["source_id"]
        now[building] = max(now.get(building, (0, "")), (r["year"], r["type"] or ""))
        if not r["type"]:
            continue
        r["kwh"] = r["bought"] + r.get("solar_kwh", 0)
        if r["bought"] <= 0 or not believable(r["type"], r["sqft"], r["kwh"]):
            continue
        r["source"], r["kwh_sqft"] = source, r["kwh"] / r["sqft"]
        if building not in best or r["year"] > best[building]["year"]:
            best[building] = r
    return [r for building, r in best.items() if r["type"] == now[building][1]]


# ---------- which roof ----------


def door(address: str, state: str) -> tuple[str, str]:
    """The number on the door and the street. In New York "57-48 49th Place" is one door, and 57-10 is another's."""
    number, street = halves(address)
    both = re.match(r"\s*(\d+-\d+)\s", address)
    return both[1] if both and state == "NY" else number, core(street)


def across(one: str, other: str) -> bool:
    """Whether two numbers are on opposite sides of the street, one odd and one even."""
    odd = lambda number: int(re.findall(r"\d+", number)[-1]) % 2
    return bool(one and other) and odd(one) != odd(other)


def pick(size: float, there: dict | None, inside: bool, named: dict | None, how: str) -> dict | None:
    """The building a report is about. `there` stands where the report's coordinates point, maybe with the point
    `inside` its walls. `named` has its address, or only its "street" and about its size."""
    if there and named and there["id"] == named["id"]:
        return there
    # They don't agree, so the size decides. A street says less than the coordinates, and an address says more
    for b in (there, named) if how == "street" else (named, there):
        if b and abs(b["sqft"] / size - 1) <= SAME:
            return b
    # A report counts every floor and the map only the roof, so one good reason will do if nothing speaks against it
    inside = inside and size / TWICE <= there["sqft"] <= size * TWICE
    address = how == "address" and named["sqft"] <= size * TWICE
    return None if inside and address else there if inside else named if address else None


the_engine = cache(Engine)  # one in each worker, since it takes a moment to open


def roof(r: dict) -> int | None:
    engine = the_engine()
    point = (float(r["lon"]), float(r["lat"])) if number(r.get("lat")) else None
    there = engine.buildings.at(*point) if point else None
    told = door(r["address"], r["state"])
    if there and told[0] and told == door(there["address"], r["state"]):
        return there["id"]
    town = engine.placing.where(f"{r['city']}, {r['state']} {str(r['zip'])[:5]}")
    around = town["spots"][0] if town and town["spots"] else None
    named, how = engine.placing.find(r["address"], town, around, int(r["sqft"])) or (None, "")
    if named:
        its = door(named["address"], r["state"])[0]
        away = miles_between(*point, named["lon"], named["lat"]) if point else None
        if how == "address" and its != told[0]:
            how = "street"
        if how == "street" and (across(told[0], its) or point and away > NEAR):
            named, how = None, ""
        elif not point or away > NEAR:
            how = "maybe"  # nothing but the size can back it up
    inside = bool(there) and engine.buildings.outline(there, *point).contains(shapely.Point(0, 0))
    found = pick(r["sqft"], there, inside, named, how)
    return found and found["id"]


def place(rows: list[dict]):
    """Finds each report's building. When two reports want one roof it goes to neither, unless they are the same report
    under two ids, and then to the newest."""
    single, wants = [r for r in rows if r["one"]], {}
    with ProcessPoolExecutor(4) as pool:
        for r, building in zip(single, pool.map(roof, single, chunksize=100)):
            if building is not None:
                wants.setdefault(building, []).append(r)
    for building, claims in wants.items():
        sizes, doors = [r["sqft"] for r in claims], {door(r["address"], r["state"]) for r in claims}
        if len(doors) == 1 and max(sizes) <= min(sizes) * (1 + SAME):
            row = the_engine().buildings.get([building])[0]
            max(claims, key=lambda r: r["year"])["building"] = spot(row["lon"], row["lat"])


# ---------- plant visits ----------


def plants() -> list[dict]:
    visits = {}
    with zipfile.ZipFile(RAW / "itac.zip") as z:
        book = io.BytesIO(z.read(next(n for n in z.namelist() if n.endswith(".xlsx"))))
    for r in sheet(book, "ASSESS"):
        naics = str(r["NAICS"] or "").removesuffix(".0")
        sqft, kwh, year = number(r["PLANT_AREA"]), number(r["EC_plant_usage"]), int(number(r["FY"]))
        stored = naics.startswith("493")
        if year < SINCE or not (stored or naics[:2] in ("31", "32", "33")):
            continue
        if not believable("Warehouse" if stored else "Factory", sqft, kwh):
            continue
        visit = {
            "visit": r["ID"],
            "year": year,
            "state": r["STATE"],
            "naics": naics,
            "makes": " ".join(str(r["PRODUCTS"] or "").split()),
            "sqft": sqft,
            "hours": number(r["PRODHOURS"]) or "",
            "kwh": kwh,
            "kwh_sqft": kwh / sqft,
            # The bills' twelve monthly peaks added up, so this is a typical month's and not the year's highest
            "peak_kw": true_peak(number(r["ED_plant_usage"]) / 12, kwh),
        }
        # A few visits were filed twice, sometimes with the peak in only one of them
        twin = visits.get((sqft, kwh))
        if not twin or visit["peak_kw"] and not twin["peak_kw"]:
            visits[sqft, kwh] = visit
    return list(visits.values())


# ---------- the survey of buildings ----------


def survey_files():
    """The rows of each survey, under the names the newest one uses."""
    lines = lambda name: csv.DictReader((RAW / name).open(), skipinitialspace=True)
    member = lambda name, inside: io.TextIOWrapper(zipfile.ZipFile(RAW / name).open(inside), "latin-1")
    kinds = {"9": "Distribution center", "10": "Warehouse", "20": "Cold storage"}
    for r in lines("survey_2018.csv"):
        yield {
            "year": 2018,
            "building": r["PUBID"],
            "type": kinds.get(r["PBAPLUS"]),
            "sqft": r["SQFT"],
            "kwh": r["ELCNS"] if r["ZELCNS"] == "0" else 0,  # anything else was filled in by the survey
        }

    # The four older ones end their names in the survey's number, and have their own codes for a warehouse and for a
    # peak that was reported. The one from 1992 has no names, only places in a line.
    spots = {"BLDGID": (0, 5), "SQFT": (10, 19), "PBA": (26, 28), "ELCNS": (53, 65), "PEAK": (95, 101)}
    spots |= {"ZELCNS": (166, 167), "ZPEAK": (174, 175)}
    old = {
        1995: (csv.DictReader(member("survey_1995.exe", "CE95F16T.TXT")), "6", "05", "0"),
        1992: (
            ({f"{k}5": line[a:b] for k, (a, b) in spots.items()} for line in member("survey_1992.zip", "CE92F12T.TXT")),
            "5",
            "05",
            "2",
        ),
        1989: (lines("survey_1989.csv"), "4", "12", "2"),
        1986: (lines("survey_1986.csv"), "3", "12", "2"),
    }
    for year, (rows, n, plain, reported) in old.items():
        sizes = {}
        if year < 1990:
            sizes = {r[f"BLDGID{n}"].strip(): r[f"SQFT{n}"] for r in lines(f"survey_{year}_sizes.csv")}
        for r in rows:
            r = {(k or "").strip().removesuffix(n): (v or "").strip() for k, v in r.items() if isinstance(v, str)}
            if "PBA" not in r:  # the 1995 file ends in a line that only says it's over
                continue
            yield {
                "year": year,
                "building": r["BLDGID"],
                "type": {plain: "Warehouse", "11": "Cold storage"}.get(r["PBA"].zfill(2)),
                "sqft": sizes.get(r["BLDGID"]) or r.get("SQFT"),
                "kwh": r["ELCNS"] if r["ZELCNS"] == "0" else 0,
                "peak_kw": r["PEAK"] if r["ZPEAK"] == reported else 0,
            }


def survey():
    for r in survey_files():
        sqft, kwh = number(r["sqft"]), number(r["kwh"])
        if r["type"] and believable(r["type"], sqft, kwh):
            yield {
                **r,
                "sqft": sqft,
                "kwh": kwh,
                "kwh_sqft": kwh / sqft,
                "peak_kw": true_peak(number(r.get("peak_kw")), kwh),
            }


def write(path: Path, columns: str, rows: list[dict]):
    whole = {"sqft", "kwh", "solar_kwh", "peak_kw", "hours"}
    with path.open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(columns.split(","))
        for r in rows:
            cells = ((c, r.get(c)) for c in columns.split(","))
            out.writerow(
                "" if v in (None, "") else round(v) if c in whole else round(v, 2) if c == "kwh_sqft" else v
                for c, v in cells
            )
    print(f"{path.relative_to(ROOT)}: {len(rows):,} rows, {path.stat().st_size / 1e6:.1f} MB")


def main():
    rows = [r for source, read in SOURCES.items() for r in clean(source, read())]
    place(rows)
    write(CLEAN / "metered_buildings.csv", COLUMNS, rows)
    print(f"  {sum('building' in r for r in rows):,} matched to a building in the app")
    write(CLEAN / "metered_plants.csv", PLANT_COLUMNS, plants())
    write(CLEAN / "metered_survey.csv", SURVEY_COLUMNS, list(survey()))


if __name__ == "__main__":
    main()
