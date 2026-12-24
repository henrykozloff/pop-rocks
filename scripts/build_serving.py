"""Builds data/app/serving.json: which utility most likely serves each spot, and what it charges.

The service territory map (utilities.json) overlaps badly. Many small city utilities are drawn as
their whole county, so picking the smallest territory names Garland for Irving, Texas, and the
Village of Winnetka for downtown Chicago. This file adds proof on the ground: every mapped
substation whose owner matches a territory it sits in, plus the utilities' own capacity maps. The
app and the Python features then pick the territory with the most proof close by.

The territories have holes too: around Everett, Washington, only the wrong utility was drawn. So NREL's list of the
utilities in each ZIP code gets a say, and where it doesn't know the one picked, the app says it isn't sure.

Inputs, all in the repo but the last two (python3 scripts/data/fetch.py rates):
  data/app/utilities.json                 service territories (scripts/build_utilities.py)
  data/clean/substations_osm.csv             OpenStreetMap substations with their operator
  data/app/capacity.json                  spare capacity points, one utility each
  data/clean/eia861_industrial_price.csv     industrial price per utility and state, EIA-861
  data/buildings.db                          where the buildings of each ZIP code are
  data/raw/rates/iou_zipcodes_2024.csv       the utilities in each ZIP code, NREL
  data/raw/rates/non_iou_zipcodes_2024.csv

Prices are kept per utility and state, because the territory file lists each utility under its
head office. Jersey Central is filed under Ohio, for example, and used to get Ohio's price.

Usage (from the repo root):
  python3 scripts/build_serving.py           writes the file
  python3 scripts/build_serving.py --check   also tests it: hides each substation, asks who serves
                                             that spot, and compares the answer with its owner
"""

import csv, json, re, sqlite3, sys
from collections import Counter, defaultdict
from pathlib import Path

from shapely import points
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "data" / "app"
CLEAN = ROOT / "data" / "clean"
sys.path.insert(0, str(ROOT))
from poprocks.serving import OWNED, Serving, town_of  # noqa: E402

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


# They own substations everywhere and sell to other utilities, not to a building
WHOLESALE = re.compile(r"east kentucky power|vermont electric power|transmission", re.I)


# A city's own utility rarely owns the substations around it. Its territory only counts as its city limits when it is
# no bigger than a city, about 200 square miles, and at least half of the buildings in it are filed under that city
CITY_DEG = 0.05
# These sell power to a few blocks or one business park, or are drawn far past their limits, and the big utility has
# the rest
PARTLY = {
    16612: "San Francisco",
    17265: "Sioux Falls",
    4390: "Corona",
    55787: "Moreno Valley",
    55962: "Victorville",
    56224: "Rancho Cucamonga",
    7908: "Hagerstown",
}


def city_limits(props, tree, buildings):
    """The city utilities drawn along their city limits."""
    inside, own = Counter(), Counter()
    rows = buildings.execute("select lon, lat, city, state from buildings where city != ''").fetchall()
    which, where = tree.query(points([r[:2] for r in rows]), predicate="within")
    for row, i in zip(which, where):
        p = props[i]
        if p["type"] in OWNED and p["area"] < CITY_DEG and p["id"] not in PARTLY:
            inside[int(i)] += 1
            own[int(i)] += (town_of(rows[row][2]), rows[row][3]) == (town_of(p["name"]), p["state"])
    return sorted(i for i, n in inside.items() if own[i] >= n / 2)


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
    shapes = [shape(f["geometry"]).buffer(0) for f in feats]
    tree = STRtree(shapes)

    # Substations whose owner matches a territory they sit in, or else one within 10 miles that was drawn too small
    proof, beyond, local = [], [], []
    unmatched = Counter()
    for row in csv.DictReader(open(CLEAN / "substations_osm.csv")):
        if not row["operator"]:
            continue
        lon, lat = float(row["lon"]), float(row["lat"])
        here = Point(lon, lat)
        owns = lambda i: any(matches(o, names[i], holdings[i]) for o in re.split("[;/]", row["operator"]))
        found = [int(i) for i in tree.query(here, predicate="within") if owns(i)]
        if not found:
            unmatched[row["operator"]] += 1
            close = [int(i) for i in tree.query(here.buffer(0.15)) if shapes[i].distance(here) < 0.15 and owns(i)]
            one = len({props[i]["holding"] for i in close}) == 1 and not WHOLESALE.search(row["operator"])
            if one and row["type"] in ("distribution", "unknown"):
                beyond.append((round(lon * 1000), round(lat * 1000), close[0]))
                if row["type"] == "distribution":
                    local.append((lon, lat, set(close)))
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
        u = cap["utilities"][circuit_utility[c]]["eia"]
        lon, lat = x * cap["step"], y * cap["step"]
        cells.setdefault((round(lon / 0.05), round(lat / 0.05), u), (lon, lat))
    skipped = Counter()
    for (_, _, u), (lon, lat) in cells.items():
        i = by_id.get(u)
        if i is None:
            skipped[u] += 1
        else:
            proof.append((round(lon * 1000), round(lat * 1000), i))

    in_zip = defaultdict(set)
    for kind in ("iou", "non_iou"):
        for row in csv.DictReader(open(ROOT / "data" / "raw" / "rates" / f"{kind}_zipcodes_2024.csv")):
            if (i := by_id.get(int(row["eiaid"]))) is not None:
                in_zip[row["zip"].zfill(5)].add(i)
    buildings = sqlite3.connect(ROOT / "data" / "buildings.db")
    middles = buildings.execute(
        "select substr(zip, 1, 5), avg(lon), avg(lat) from buildings where zip != '' group by 1"
    )
    zips = [(round(x * 1000), round(y * 1000), sorted(in_zip[z])) for z, x, y in middles if z in in_zip]

    prices, averages = {}, {}
    for row in csv.DictReader(open(CLEAN / "eia861_industrial_price.csv")):
        cents = float(row["industrial_cents_per_kwh"])
        if row["utility_id"]:
            prices[f"{row['utility_id']}|{row['state']}"] = cents
        else:
            averages[row["state"]] = cents

    proof = sorted(set(proof)) + sorted(set(beyond))
    out = {
        "source": "OpenStreetMap substation operators, the utilities' own capacity maps and NREL's utilities by ZIP code",
        "x": [p[0] for p in proof],
        "y": [p[1] for p in proof],
        "u": [p[2] for p in proof],
        "beyond": len(set(beyond)),  # how many at the end are outside their owner's territory
        "cities": city_limits(props, tree, buildings),
        "zips": {"x": [z[0] for z in zips], "y": [z[1] for z in zips], "u": [z[2] for z in zips]},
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
    by_sure = defaultdict(lambda: [0, 0])
    for lon, lat, owners in local:
        pick, sure, *_ = s.who_at(lon, lat, skip_mi=1)
        by_sure[sure][0] += pick in owners
        by_sure[sure][1] += 1
    right, tested = (sum(x) for x in zip(*by_sure.values()))
    print(f"{tested:,} substations: right {100 * right / tested:.1f}% of the time")
    for sure, (ok, n) in sorted(by_sure.items()):
        print(f"  {'sure' if sure else 'not sure'}: right {100 * ok / n:.1f}% of {n:,}")


if __name__ == "__main__":
    main()
