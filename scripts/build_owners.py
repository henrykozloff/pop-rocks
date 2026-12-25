"""Finds who owns each building in the app, from the parcel maps that states and counties publish.

Most of them answer the same way: hand them a hundred spots, and they send back the lots those spots are in, each with
the owner, where the tax bill goes and the lot's own number. Two steps:
  fetch   asks one source, or all of them, about the buildings it covers, into data/raw/owners/
  build   keeps the companies and public bodies, joins the ones that are one landlord, and writes data/owners.db

A person's name never leaves the first step. The app only says that a person owns it and gives the lot's number.
Each source, its address, its columns and its terms are in scripts/owner_sources.json.

Usage (from the repo root):  python scripts/build_owners.py fetch [name ...]
                             python scripts/build_owners.py build
                             python scripts/build_owners.py table     the sources, for data/MANIFEST.md
"""

from __future__ import annotations

import json
import math
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import shapely
from shapely.strtree import STRtree
from sqlalchemy import func, insert, select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks.atlas import _county_keys  # noqa: E402
from poprocks.buildings import M_PER_DEG, Buildings, unpack  # noqa: E402
from poprocks.db import open_db  # noqa: E402
from poprocks.names import county  # noqa: E402
from poprocks.owners import OWNERS_DB, lots as its_lots, owners, plain, sources, tables  # noqa: E402
from poprocks.places import Places  # noqa: E402
from scripts.landlords import EVERYWHERE, LANDLORDS, known_as, landlords_of  # noqa: E402
from scripts.owner_names import (  # noqa: E402
    NOBODY,
    address,
    city_first,
    completed,
    firm_only,
    forms,
    is_firm,
    nice,
    spilled,
    squeeze,
    tidy,
)

RAW = ROOT / "data" / "raw" / "owners"
SOURCES = json.loads((ROOT / "scripts" / "owner_sources.json").read_text())
CELL = 0.1  # degrees, about seven miles
SPECK = 0.000002  # degrees, about the width of a hand
SOURCES_AT_ONCE = 6
AT_ONCE = 4  # requests side by side, so nobody's server feels it


def ask(url: str, form: dict | None = None, tries: int = 4) -> dict:
    body = form and urllib.parse.urlencode(form).encode()
    for turn in range(tries):
        try:
            asks = urllib.request.Request(url, data=body, headers={"User-Agent": "python"})
            told = json.load(urllib.request.urlopen(asks, timeout=120))
            if "error" not in told:
                return told
            why = told["error"]
        except (OSError, ValueError) as e:
            if getattr(e, "code", None) in (401, 403):  # they said no, so that's that
                raise
            why = e
        time.sleep(3 * (turn + 1))
    raise OSError(why)


def inside(b: Buildings, ids: np.ndarray) -> np.ndarray:
    """A spot within the walls of each building. The middle of an L can be in the neighbor's lot."""
    out = np.empty((len(ids), 2))
    for n in range(0, len(ids), 500):
        for k, r in enumerate(b.get(ids[n : n + 500])):
            walls = shapely.make_valid(shapely.Polygon(unpack(r["shape"])))
            spot = shapely.point_on_surface(walls)
            wide = M_PER_DEG * math.cos(math.radians(r["lat"]))
            out[n + k] = r["lon"] + spot.x / wide, r["lat"] - spot.y / M_PER_DEG
    return out


def covered(b: Buildings, s: dict) -> np.ndarray:
    """The buildings a source answers for: a state's, or the ones within a box around a county."""
    here = np.isin(b.state, s["states"])
    if box := s.get("box"):
        here &= (b.lon > box[0]) & (b.lon < box[2]) & (b.lat > box[1]) & (b.lat < box[3])
    return np.nonzero(here)[0]


def together(b: Buildings, ids: np.ndarray, few: int) -> list[np.ndarray]:
    """Batches of neighbors. A server first looks at the whole box around the spots it gets, so the box has to be small."""
    cells: dict = {}
    for i in ids:
        cells.setdefault((round(b.lon[i] / CELL), round(b.lat[i] / CELL)), []).append(i)
    return [np.array(its[n : n + few]) for its in cells.values() for n in range(0, len(its), few)]


def lots(s: dict, spots: np.ndarray) -> list[tuple]:
    """The lots a few spots are in, as (outline, columns)."""
    if s.get("specks"):  # Florida's server finds what a speck of land touches ten times faster than what a point does
        at = {"rings": [[[x, y], [x, y + SPECK], [x + SPECK, y + SPECK], [x, y]] for x, y in spots.round(6).tolist()]}
    else:
        at = {"points": spots.round(6).tolist()}
    columns = [*s["owner"], *s["mail"], *filter(None, (s["parcel"], s.get("year"), s.get("town")))]
    if "names" in s:
        columns = [s["names"]["lot"]]
    form = {
        "where": s.get("where", "1=1"),
        "geometry": json.dumps({**at, "spatialReference": {"wkid": 4326}}),
        "geometryType": "esriGeometryPolygon" if "rings" in at else "esriGeometryMultipoint",
        "spatialRel": "esriSpatialRelIntersects",
        "inSR": 4326,
        "outSR": 4326,
        "outFields": ",".join(dict.fromkeys(columns)),
        "returnGeometry": "true",
        "geometryPrecision": 6,
        "f": "json",
    }
    try:
        told = ask(s["url"] + "/query", form)
    except OSError:
        if len(spots) < 5:
            raise
        half = len(spots) // 2  # too much at once for this server
        return lots(s, spots[:half]) + lots(s, spots[half:])
    if told.get("exceededTransferLimit") and len(spots) > 1:
        half = len(spots) // 2
        return lots(s, spots[:half]) + lots(s, spots[half:])
    out = []
    for f in told["features"]:
        rings = (f.get("geometry") or {}).get("rings") or []
        # Holes and islands both come as rings, and what an odd number of them cover is inside
        shape = shapely.Polygon()
        for ring in rings:
            if len(ring) > 3:
                shape = shape.symmetric_difference(shapely.make_valid(shapely.Polygon(ring)))
        if not shape.is_empty:
            out.append((shape, f["attributes"]))
    return out


def named(book: dict, its: list[tuple]) -> list[tuple]:
    """Some counties draw their lots in one place and name the owners in another, by the number of the lot."""
    number = lambda lot: re.sub(r"\D", "", squeeze(lot[book["lot"]])).zfill(book["digits"])
    wanted, rows = sorted({number(lot) for _, lot in its}), {}
    for n in range(0, len(wanted), 150):
        those = ",".join(f"'{w}'" for w in wanted[n : n + 150])
        form = {"$where": f"{book['where']} and {book['number']} in({those})", "$limit": 5000}
        rows |= {r[book["number"]]: r for r in ask(f"{book['url']}?{urllib.parse.urlencode(form)}")}
    return [(shape, {**lot, **rows.get(number(lot), {})}) for shape, lot in its]


def fetch(names: list[str]) -> None:
    """Asks the sources about their buildings, a few of them at a time. Every one is on a server of its own."""
    RAW.mkdir(parents=True, exist_ok=True)
    b = Buildings()
    with ThreadPoolExecutor(SOURCES_AT_ONCE) as pool:
        list(pool.map(lambda name: fetch_one(b, name), names or SOURCES))


def fetch_one(b: Buildings, name: str) -> None:
    """One line per building, so a run that stops picks up where it was."""
    s, start, out = SOURCES[name], time.time(), RAW / f"{name}.jsonl"
    asked = {json.loads(line)["id"] for line in out.open()} if out.exists() else set()
    ids = covered(b, s)
    left = together(b, ids[~np.isin(ids, list(asked))], s.get("few", 100))
    lock, missed = threading.Lock(), []

    def one(part: np.ndarray) -> None:
        try:
            spots = inside(b, part)
            its = lots(s, spots)
            its = named(s["names"], its) if "names" in s else its
        except (OSError, ValueError) as e:
            return missed.append((len(part), str(e)[:120]))
        on: dict = {int(i): [] for i in part}
        if its:
            tree = shapely.STRtree([shape for shape, _ in its])
            for p, lot in zip(*tree.query(shapely.points(spots), "intersects")):
                on[int(part[p])].append(its[lot][1])
        with lock, out.open("a") as f:
            f.writelines(json.dumps(read(s, i, said)) + "\n" for i, said in on.items())

    with ThreadPoolExecutor(s.get("at_once", AT_ONCE)) as pool:
        list(pool.map(one, left))
    kinds = dict(Counter(json.loads(line)["who"] for line in out.open()))
    asked = sum(kinds.values())
    print(f"{name}: asked about {asked:,} of {len(ids):,} buildings, {kinds}, {time.time() - start:.0f} s", flush=True)
    if missed:
        print(f"  no answer for {sum(n for n, _ in missed)}: {missed[0][1]}", flush=True)


def read(s: dict, i: int, its: list[dict]) -> dict:
    """What the lot under a building says. Condos stack many lots on one spot, and then nobody owns all of it."""
    said: dict = {}
    for lot in its:
        if owner := squeeze(" ".join(squeeze(lot.get(k)) for k in s["owner"]) or lot.get(s.get("payer", ""))).upper():
            said.setdefault(owner, lot)
    if not said:
        return {"id": i, "who": "nothing"}
    owner, lot = next(iter(said.items()))
    owner = firm_only(owner)
    row = {
        "id": i,
        "parcel": squeeze(lot.get(s["parcel"])),
        "town": squeeze(lot.get(s.get("town", ""))),
        "year": squeeze(lot.get(s.get("year", ""))),
    }
    if len(said) > 1:
        return row | {"who": "several", "owners": len(said)}
    if not is_firm(owner):
        return row | {"who": "person"}  # and their name stays out of our files
    return row | {"who": "firm", "owner": owner, "mail": [squeeze(lot.get(k)) for k in s["mail"]]}


# ---------- what the app keeps ----------

BEST = {"firm": 0, "several": 1, "person": 2, "hidden": 3}


def worth(r: dict) -> tuple:
    """Two maps can know a building. The one that names a company wins, and then the one with its address."""
    return BEST[r["who"]], not any(r.get("mail") or [])


def keepers(b: Buildings, ids: list[int]) -> list[str]:
    """The county each building is in, since its assessor is the one who knows the parcel number."""
    found = json.loads((ROOT / "data" / "app" / "counties.json").read_text(encoding="utf-8"))["features"]
    shapes = [shapely.geometry.shape(f["geometry"]) for f in found]
    keys = [county(k).rsplit(",", 1)[0] for k in _county_keys(found, shapes)]
    out = [""] * len(ids)
    for i, k in zip(*STRtree(shapes).query(shapely.points(b.lon[ids], b.lat[ids]), predicate="within")):
        out[i] = keys[k]
    return out


def build() -> None:
    """The best that any source says of each building, packed for the app."""
    b, best = Buildings(), {}
    for name in SOURCES:
        if not (told := RAW / f"{name}.jsonl").exists():
            sys.exit(f"Nobody has asked {name} yet: scripts/build_owners.py fetch {name}")
        for line in told.open():
            r = json.loads(line) | {"source": name}
            r["owner"] = firm_only(r.get("owner", ""))
            if NOBODY.fullmatch(r["owner"]):
                r["who"] = "hidden"
            elif r["who"] == "firm" and not is_firm(r["owner"]):  # the words for a company change, and the file doesn't
                r["who"] = "person"
            if r["who"] != "nothing" and (r["id"] not in best or worth(r) < worth(best[r["id"]])):
                best[r["id"]] = r
    ids = sorted(best)
    names, held, towns = {}, [], {code: label for code, (label, *_) in Places().zips.items()}
    for i, its in zip(ids, keepers(b, ids)):
        r, state, owner = best[i], str(b.state[i]), None
        # Where towns keep the parcels, it is the town
        county = nice(r.get("town") or r.get("county", ""), name=True) if "town" in SOURCES[r["source"]] else its
        if r["who"] == "firm":
            name = nice(tidy(city_first(squeeze(r["owner"]))), name=True)
            mail, at = address(r["mail"])
            name, mail = map(forms, spilled(name, mail))
            mail = completed(mail, towns)
            key = plain(name)
            who = f"{key}, {its.lower()}" if EVERYWHERE.fullmatch(key) else key, at, state
            owner = names.setdefault(who, {"id": len(names) + 1, "name": name, "mail": mail, "key": key})["id"]
        lot = re.sub(r"^(\d+)\.0$", r"\1", r["parcel"])  # some files keep the number with a decimal point
        held.append(
            {
                "building": i,
                "owner": owner,
                "who": r["who"],
                "parcel": lot,
                "county": county or its,
                "source": r["source"],
            }
        )
    has = Counter(h["owner"] for h in held)
    group = landlords_of(names, has)
    known = known_as([(group[who], o["name"], o["mail"], 1) for who, o in names.items()])
    sure = {its["at"][0]: name for name, its in LANDLORDS.items()}
    known |= sure
    OWNERS_DB.unlink(missing_ok=True)
    with open_db(OWNERS_DB, tables).begin() as conn:
        conn.execute(
            insert(owners),
            [
                {
                    **o,
                    "desk": group[who],
                    "state": who[2],
                    "known": known.get(group[who], ""),
                    "sure": int(group[who] in sure),
                }
                for who, o in names.items()
            ],
        )
        conn.execute(insert(its_lots), held)
        conn.execute(
            insert(sources), [{"id": k, **{c: s[c] for c in ("name", "page", "as_of")}} for k, s in SOURCES.items()]
        )
    kinds = dict(Counter(r["who"] for r in held))
    print(
        f"{len(held):,} of {len(b):,} buildings: {kinds}. {len(names):,} owners, {OWNERS_DB.stat().st_size / 1e6:.1f} MB"
    )


def table() -> None:
    """The sources as data/MANIFEST.md lists them."""
    with open_db(OWNERS_DB, tables).connect() as conn:
        n = dict(conn.execute(select(its_lots.c.source, func.count()).group_by(its_lots.c.source)).all())
    for k, s in sorted(SOURCES.items(), key=lambda x: (x[1]["states"], x[1]["name"])):
        where = ", ".join(s["states"])
        print(f"| {where} | [{s['name']}]({s['page']}) | {s['url']} | {n.get(k, 0):,} | {s['as_of']} | {s['terms']} |")


if __name__ == "__main__":
    step, *rest = sys.argv[1:] or ["build"]
    {"fetch": lambda: fetch(rest), "build": build, "table": table}[step]()
