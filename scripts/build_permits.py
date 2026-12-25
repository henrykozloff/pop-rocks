"""Finds the city electrical permits that say how many amps a building's service has, for the buildings in the app.

A permit reads like "NEW 3000 AMP 277/480V SERVICE". Two steps:
  fetch   downloads every permit whose words name a big number of amps, one file per city, into data/raw/permits/
  match   keeps the ones at one of our buildings, by address or by standing inside its walls, in data/raw/permits/found/

What was found was then read twice, each time without seeing the other reading. data/clean/service_permits.csv has the
permits where both readings say it is the building's main service and give the same amps, count and volts. `covers` is
"building" where both say it feeds the whole building, "part" where one says a tenant or a wing, and empty where the
words don't tell. New York's table of switches never tells, since a job may leave some of a building's switches out.
scripts/build_records.py puts them in the app.

Usage (from the repo root):  python scripts/build_permits.py fetch|match
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import shapely

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
RAW = ROOT / "data" / "raw" / "permits"
FOUND = RAW / "found"
BIG = re.compile(r"(?<![\d.,#])(?:[1-9],?\d00|[68]00)\s*-?\s*a(?:mp|\b)", re.I)
# For each city: how its site is asked, and what it calls the words, the address, the spot, the day and the permit's number
CITIES = json.loads((ROOT / "scripts" / "permit_cities.json").read_text())


def get(url: str, ask: dict, post: bool = False) -> dict | list:
    asked = urllib.parse.urlencode(ask)
    where, body = (url, asked.encode()) if post else (f"{url}?{asked}", None)
    asks = urllib.request.Request(where, data=body, headers={"User-Agent": "python"})
    return json.load(urllib.request.urlopen(asks, timeout=300))


# Each site is asked only for words that hold a number ending in 00 with an A after it. The exact look is BIG, above.
def like(words: str) -> str:
    return " or ".join(f"upper({words}) like '%00{gap}A%'" for gap in ("", " ", "-"))


def pages(size: int, page) -> list[dict]:
    out: list[dict] = []
    while more := page(len(out)):
        out += more
        if len(more) < size:
            break
    return out


def socrata(c: dict) -> list[dict]:
    ask = {"$where": like(c["words"]), "$limit": 50_000, "$order": ":id"}
    return pages(50_000, lambda n: get(c["url"], {**ask, "$offset": n}))


def arcgis(c: dict) -> list[dict]:
    """These sites send as many rows as they like at a time, and say when there are more."""
    keys = {c["words"], c["day"], c["number"], c["kind"], c.get("zip"), *c["address"], *c.get("at", ())}
    fields = ",".join(k for k in keys if k and k not in ("lon", "lat"))
    ask = {"where": like(c["words"]), "outFields": fields, "outSR": 4326, "f": "json"}
    out, more = [], True
    while more:
        told = get(c["url"], {**ask, "resultOffset": len(out)}, post=True)
        if "error" in told:
            raise OSError(told["error"])
        for f in told["features"]:
            spot = f.get("geometry") or {}
            out.append({"lon": spot.get("x"), "lat": spot.get("y"), **f["attributes"]})
        more = told.get("exceededTransferLimit") and told["features"]
    return out


def carto(c: dict) -> list[dict]:
    fields = "*, st_x(the_geom) as lon, st_y(the_geom) as lat"
    return get(c["url"], {"q": f"select {fields} from {c['table']} where {like(c['words'])}"}, post=True)["rows"]


def ckan(c: dict) -> list[dict]:
    sql = f'select * from "{c["table"]}" where {like(c["words"])} order by _id limit 30000'
    return pages(30_000, lambda n: get(c["url"], {"sql": f"{sql} offset {n}"})["result"]["records"])


def cook(c: dict) -> list[dict]:
    """Cook County's assessor gathers the suburbs' permits by parcel number, and keeps where a parcel is elsewhere."""
    rows = [r for r in socrata(c) if BIG.search(r.get(c["words"], ""))]
    site = c["url"].rsplit("/", 1)[0]
    pins = sorted({r["pin"] for r in rows})
    for table, fields in (("3723-97qp", "pin,prop_address_full,year"), ("pabr-t5kh", "pin,lon,lat")):
        known: dict = {}
        for i in range(0, len(pins), 100):
            few = ",".join(f"'{p}'" for p in pins[i : i + 100])
            ask = {"$select": fields, "$where": f"pin in({few})", "$limit": 50_000}
            for r in sorted(get(f"{site}/{table}.json", ask), key=lambda r: str(r.get("year"))):
                known[r["pin"]] = {k: v for k, v in r.items() if k not in ("pin", "year")}
        rows = [{**r, **known.get(r["pin"], {})} for r in rows]
    return rows


def switches(c: dict) -> list[dict]:
    """New York counts the service switches of each job in a table of its own, by size. The filer's note beside a count
    often gives the amps, like "2 x 4000A"."""
    big = "work_description='Service Switches' and item in('601 to 1200 amps','Over 1200 amps')"
    ask = {"$where": big, "$limit": 50_000, "$order": ":id"}
    jobs: dict[str, list] = {}
    for r in pages(50_000, lambda n: get(c["switches"], {**ask, "$offset": n})):
        note = r["item_detail"].strip("' ")
        n = round(float(r["item_quantity"]))
        told = f"{n} service switch{'' if n == 1 else 'es'} of {r['item'].lower()}{f' ({note})' if note else ''}"
        jobs.setdefault(r["job_filing_number"], []).append(told)
    names, rows = sorted(jobs), []
    for i in range(0, len(names), 200):
        few = ",".join(f"'{n}'" for n in names[i : i + 200])
        rows += get(c["url"], {"$where": f"{c['number']} in({few})", "$limit": 50_000})
    return [
        {**r, c["words"]: f"{', '.join(jobs[r[c['number']]])} | {r.get(c['words'], '')}"}
        for r in rows
        if r["filing_status"] != "Cancelled"
    ]


READERS = {"switches": switches, "socrata": socrata, "arcgis": arcgis, "carto": carto, "ckan": ckan, "cook": cook}


def day(said) -> str:
    """2024-05-01, from the many ways a day is written, or nothing."""
    if isinstance(said, (int, float)):
        return time.strftime("%Y-%m-%d", time.gmtime(said / 1000))
    for form in ("%m/%d/%Y", "%d-%b-%y"):
        try:
            return time.strftime("%Y-%m-%d", time.strptime(str(said).split(" ")[0], form))
        except ValueError:
            pass
    return str(said or "")[:10]


def one(name: str) -> tuple[str, int, int]:
    c = CITIES[name]
    rows, out = READERS[c["reader"]](c), []
    town, _, state = c["place"].rpartition(", ")
    for r in rows:
        words = " ".join(str(r.get(c["words"]) or "").replace("=", ",").split())  # Baltimore writes 3=000 for 3,000
        if not BIG.search(words):
            continue
        lon, lat = (float(r.get(k) or 0) for k in c["at"]) if c.get("at") else (0, 0)
        out.append(
            {
                "address": " ".join(str(r[k]).strip() for k in c["address"] if r.get(k)).split(",")[0],
                "city": re.sub("^(City|Village|Town) Of ", "", str(r.get(c.get("town", "")) or town).title()),
                "state": state,
                "zip": str(r.get(c.get("zip", "")) or "")[:5],
                "lon": lon,
                "lat": lat,
                "day": day(r.get(c["day"])),
                "number": str(r.get(c["number"]) or ""),
                "kind": str(r.get(c["kind"]) or ""),
                "words": words,
                "source": name,
            }
        )
    (RAW / f"{name}.json").write_text(json.dumps(out))
    return name, len(rows), len(out)


def fetch(names: list[str]) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        asked = {pool.submit(one, name): name for name in names or CITIES}
        for done in as_completed(asked):
            try:
                name, rows, kept = done.result()
                print(f"{name}: {kept:,} name a big service, of {rows:,} rows", flush=True)
            except (OSError, KeyError, ValueError) as why:
                print(f"{asked[done]}: {why!r}", flush=True)


# ---------- which building ----------

STANDS = 10  # meters outside the walls the city's own spot may be


def spot(b, r: dict) -> dict | None:
    """The building the city's spot falls in, or stands right beside."""
    if not r["lon"] or not r["lat"]:
        return None
    here, close = shapely.Point(0, 0), []
    for row in b.get(b.near(r["lon"], r["lat"], 500)[:40]):
        away = b.outline(row, r["lon"], r["lat"]).distance(here)
        if away <= STANDS:
            close.append((away, row))
    return min(close, key=lambda f: f[0])[1] if close else None


def agree(its: str, said: str) -> bool:
    """A building with another address of its own is another building, unless it is a few numbers down the same street."""
    from poprocks.placing import NEXT_DOOR, core, halves

    (a, on), (b, street) = halves(its), halves(said)
    if not on or not street:
        return True
    digits = lambda n: int(re.sub(r"\D", "", n) or 0)
    return core(on) == core(street) and abs(digits(a) - digits(b)) <= NEXT_DOOR


def match(names: list[str]) -> None:
    """A permit belongs to a building when both have the same address, or when the city's spot is inside its walls and
    the addresses don't disagree."""
    from poprocks.buildings import Buildings
    from poprocks.places import Places
    from poprocks.placing import Placing
    from poprocks.streets import Streets

    b = Buildings()
    placing, towns = Placing(b, Streets(), Places()), {}
    FOUND.mkdir(parents=True, exist_ok=True)
    for name in names or [f.stem for f in sorted(RAW.glob("*.json"))]:
        rows, found = json.loads((RAW / f"{name}.json").read_text()), []
        for r in rows:
            said = f"{r['city']}, {r['state']}"
            if (said, r["zip"]) not in towns:
                towns[said, r["zip"]] = placing.where(f"{said} {r['zip']}") or placing.where(said) or {}
            where = towns[said, r["zip"]]
            town = next(iter(where.get("spots", ())), None)
            near = {"lon": r["lon"], "lat": r["lat"], "label": said} if r["lon"] and r["lat"] else town
            by = placing.find(r["address"], where, near, None) if where and near else None
            by = by if by and by[1] == "address" else None
            here = None if by else spot(b, r)
            if here and not agree(here["address"] or "", r["address"]):
                here = None
            if row := by[0] if by else here:
                its = {
                    "id": row["id"],
                    "its": row["address"],
                    "sqft": row["sqft"],
                    "use": row["use"],
                    "name": row["name"],
                }
                found.append({**r, **its, "how": by[1] if by else "spot"})
        (FOUND / f"{name}.json").write_text(json.dumps(found))
        print(f"{name}: {len(found):,} of {len(rows):,} at one of our buildings", flush=True)


if __name__ == "__main__":
    step, *rest = sys.argv[1:] or ["fetch"]
    {"fetch": fetch, "match": match}[step](rest)
