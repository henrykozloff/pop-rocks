"""Builds data/app/serving.json: which utility most likely serves each spot, and what it charges.

The service territory map (utilities.json) overlaps badly. Many small city utilities are drawn as
their whole county, so picking the smallest territory names Garland for Irving, Texas, and the
Village of Winnetka for downtown Chicago. This file adds proof on the ground: every mapped
substation whose owner matches a territory it sits in, plus the utilities' own capacity maps. The
app and the Python features then pick the territory with the most proof close by.

Inputs, all in the repo:
  data/app/utilities.json                 service territories (scripts/build_utilities.py)
  data/clean/substations_osm.csv             OpenStreetMap substations with their operator
  data/app/capacity.json                  spare capacity points, one utility each
  data/clean/eia861_industrial_price.csv     industrial price per utility and state, EIA-861

Prices are kept per utility and state, because the territory file lists each utility under its
head office. Jersey Central is filed under Ohio, for example, and used to get Ohio's price.

Usage (from the repo root):
  python3 scripts/build_serving.py           writes the file
  python3 scripts/build_serving.py --check   also tests it: hides each substation, asks who serves
                                             that spot, and compares the answer with its owner
"""

import csv, json, math, re, sys
from collections import Counter, defaultdict
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "data" / "app"
CLEAN = ROOT / "data" / "clean"
sys.path.insert(0, str(ROOT))
from poprocks.serving import WHOLESALE, Serving  # noqa: E402

# Words that say nothing about which utility it is
GENERIC = set(
    "electric electrical power company co corp corporation inc incorporated llc lp energy light lighting "
    "cooperative coop city town village borough of the and association assn services service systems system "
    "utilities utility utils util department dept division board municipal commission authority public delivery "
    "distribution transmission holdings holding group resources district dist rural member membership emc rec a "
    "an trust plant works supply &".split()
)
# Operators mapped under a brand name the territory file doesn't use
BRANDS = {
    "aep ohio": "ohio",
    "aes indiana": "indianapolis",
    "aes ohio": "dayton",
    "alliant energy": "alliant interstate",
    "ameren missouri": "union",
    "aps": "arizona",
    "bge": "baltimore",
    "comed": "commonwealth",
    "coned": "consolidated",
    "cps energy": "antonio",
    "dte energy": "dte",
    "eversource": "eversource nstar",
    "fpl": "florida",
    "illuminating company": "cleveland",
    "jacksonville electric authority": "jea jacksonville",
    "jcp&l": "jersey",
    "jea": "jea jacksonville",
    "kub": "knoxville",
    "ladwp": "angeles",
    "lipa": "long",
    "met-ed": "metropolitan",
    "montana-dakota utilities": "mdu",
    "national grid": "niagara massachusetts narragansett grid",
    "nipsco": "northern",
    "nv energy": "nevada sierra",
    "nyseg": "york",
    "pacific power": "pacificorp",
    "penelec": "pennsylvania",
    "pepco": "potomac",
    "pg&e": "pacific",
    "pge": "portland",
    "pse&g": "service",
    "pseg long island": "long",
    "rg&e": "rochester",
    "rhode island energy": "narragansett rhode",
    "rocky mountain power": "pacificorp",
    "smud": "sacramento",
    "srp": "salt",
    "teco": "tampa",
    "xcel energy": "xcel",
}
# Capacity map utilities by their EIA number
CAPACITY_IDS = {
    "SCE": 17609,
    "Con Edison": 4226,
    "National Grid": 13573,
    "National Grid MA": 11804,
    "Rhode Island Energy": 13214,
}


def words(name):
    name = re.sub(r"\s+-\s+\([a-z]{2}\)$", "", name.lower().replace("'", ""))
    return {w for w in re.findall(r"[a-z0-9&]+", name) if w not in GENERIC}


def matches(operator, name, holding):
    brand = BRANDS.get(operator.lower().strip())
    if brand:
        return bool(set(brand.split()) & (name | holding))
    op = words(operator)
    return bool(op and name) and (op <= name or op <= holding or name <= op)


def main():
    feats = json.loads((APP / "utilities.json").read_text())["features"]
    props = [f["properties"] for f in feats]
    names = [words(p["name"]) for p in props]
    holdings = [words(p["holding"] or "") for p in props]
    tree = STRtree([shape(f["geometry"]).buffer(0) for f in feats])

    # Substations whose owner matches a territory they sit in
    proof, local = [], []
    unmatched = Counter()
    for row in csv.DictReader(open(CLEAN / "substations_osm.csv")):
        if not row["operator"]:
            continue
        lon, lat = float(row["lon"]), float(row["lat"])
        found = [
            int(i)
            for i in tree.query(Point(lon, lat), predicate="within")
            if props[i]["type"] not in WHOLESALE
            and any(matches(o, names[i], holdings[i]) for o in re.split("[;/]", row["operator"]))
        ]
        if not found:
            unmatched[row["operator"]] += 1
        for i in found:
            proof.append((round(lon * 1000), round(lat * 1000), i))
        if found and row["type"] == "distribution":
            local.append((lon, lat, set(found)))

    # Where a utility publishes line capacity, it serves that street. One point per 0.05 degree cell.
    cap = json.loads((APP / "capacity.json").read_text())
    by_id = {p["id"]: i for i, p in enumerate(props)}
    circuit_utility = [c[4] if len(c) > 4 else 0 for c in cap["circuits"]]
    cells = {}
    for x, y, c in zip(cap["x"], cap["y"], cap["c"]):
        u = cap["utilities"][circuit_utility[c]]["id"]
        lon, lat = x * cap["step"], y * cap["step"]
        cells.setdefault((round(lon / 0.05), round(lat / 0.05), u), (lon, lat))
    skipped = Counter()
    for (_, _, u), (lon, lat) in cells.items():
        i = by_id.get(CAPACITY_IDS.get(u))
        if i is None:
            skipped[u] += 1
        else:
            proof.append((round(lon * 1000), round(lat * 1000), i))

    prices, averages = {}, {}
    for row in csv.DictReader(open(CLEAN / "eia861_industrial_price.csv")):
        cents = float(row["industrial_cents_per_kwh"])
        if row["utility_id"]:
            prices[f"{row['utility_id']}|{row['state']}"] = cents
        else:
            averages[row["state"]] = cents

    proof = sorted(set(proof))
    out = {
        "source": "OpenStreetMap substation operators and the utilities' own capacity maps",
        "x": [p[0] for p in proof],
        "y": [p[1] for p in proof],
        "u": [p[2] for p in proof],
        "prices": prices,
        "averages": averages,
    }
    (APP / "serving.json").write_text(json.dumps(out, separators=(",", ":")))
    print(
        f"serving.json: {len(proof)} points for {len({p[2] for p in proof})} utilities, "
        f"{(APP / 'serving.json').stat().st_size / 1e6:.2f} MB"
    )
    if skipped:
        print("capacity utilities with no territory:", dict(skipped))
    if "--check" in sys.argv:
        check(local)


def check(local):
    """Hide everything within a mile of each local substation, then ask who serves that spot."""
    s = Serving(APP)
    right = old = tested = 0
    by_sure = defaultdict(lambda: [0, 0])
    for lon, lat, owners in local:
        here = s.territories(lon, lat)
        if len(here) < 2:
            continue
        tested += 1
        pick, sure, _ = s.pick(lon, lat, here, skip_mi=1)
        right += pick in owners
        old += min(here, key=lambda i: s.props[i]["area"]) in owners
        by_sure[sure][0] += pick in owners
        by_sure[sure][1] += 1
    print(
        f"{tested} substations in overlapping territories: right {100 * right / tested:.1f}% of the time, "
        f"smallest territory was right {100 * old / tested:.1f}%"
    )
    for sure, (ok, n) in sorted(by_sure.items()):
        print(f"  {'sure' if sure else 'not sure'}: right {100 * ok / n:.1f}% of {n}")


if __name__ == "__main__":
    main()
