"""Builds data/buildings.db: every building of 50,000 square feet or more in the lower 48 that could hold
automation, with its outline, size, height, use and street address. Reads data/raw/land/ov, which
scripts/data/fetch_land.py downloads from Overture Maps (steps `buildings`, `outlines` and `addresses`).

Usage (from the repo root):  python scripts/build_buildings.py
"""

from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet as pq
import shapely
from shapely.geometry import shape
from sqlalchemy import insert

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks import buildings as b  # noqa: E402
from poprocks.albers import project  # noqa: E402
from poprocks.around import M_PER_DEG  # noqa: E402
from poprocks.atlas import APP_DATA, Atlas  # noqa: E402

RAW = ROOT / "data" / "raw" / "land" / "ov"
SQFT = 10.7639
LEAST = 50_000
MOST = 6_500_000  # the biggest real one is about 5.9 million, so past this the outline is something else
REACH = 40  # meters from the walls an address may stand
# Uses nobody would automate a floor in. Anything unmarked stays
SKIP = {"education", "medical", "religious", "residential", "entertainment", "civic", "military", "transportation"}
SKIP_CLASS = {
    "retail",
    "supermarket",
    "office",
    "greenhouse",
    "stadium",
    "grandstand",
    "parking",
    "hotel",
    "hospital",
    "school",
    "church",
    "terminal",
    "train_station",
    "sports_centre",
    "sports_hall",
    "roof",
    "carport",
    "apartments",
    "barn",
    "cowshed",
    "stable",
    "sty",
    "farm_auxiliary",
    "farm",
    "silo",
    "prison",
    "transportation",
    "pavilion",
    "storage_tank",
    "bridge_structure",
}
SKIP_NAME = re.compile(
    r"\b(school|college|university|church|hospital|medical|apartments?|condo\w*|hotel|casino|resort|arena|stadium|"
    r"coliseum|gym\w*|elementary|academy|jail|prison|correctional|airport|terminal|parking|garage|convention|museum|"
    r"theat\w+|cinema\w*|mall|library|courthouse|city hall|dorm\w*|residence|temple|mosque|synagogue|ymca|fitness|"
    r"shopping|plaza|marketplace|supercenter|walmart|target|costco|home depot|lowe'?s|sam'?s club|kroger|safeway|"
    r"schools|high ?school|hotels|resorts|arenas|conventions|\w*dome|field ?house|expo|exposition|fairgrounds?|rink|"
    r"racetrack|raceway|sportsplex|sports (?:\w+ ){0,2}(?:center|complex|park|club|forum|dome|academy)|natatorium|"
    r"aquatic center|retirement (?:community|home|village)|senior (?:living|care|community|high)|greenhouses?|shoppes|outlets|"
    r"kohl'?s|macy'?s|jcpenney|sears|publix|meijer|menards|ikea|best buy|bloomingdale'?s|nordstrom|dillard'?s|belk|"
    r"boscov'?s|hobby lobby|bj'?s|winco|wegmans|shoprite|fred meyer|cabela'?s|bass pro|topgolf|market basket|"
    r"hilton|marriott|hyatt|sheraton|westin|radisson|holiday inn|inn|suites|galleria|westfield|towne? cent(?:er|re)|"
    r"lofts|gables|credit union|nursing|rehab\w*|assisted living|"
    r"(?:care|health|cancer|surgery) center|"
    r"detention (?:center|facility|complex|home)|penitentiary|juvenile|sheriff'?s?|barracks|concourse|"
    r"federal (?:center|building|courthouse)|(?:municipal|community|athletic|recreation|civic|events?|conference) center|"
    r"auditorium|amphitheat\w+|aquarium|zoo|skating|bowlero|ice (?:palace|world|arena|center|house|gardens)|"
    r"(?:american airlines|smoothie king|moda|wells fargo|state farm|capital one|united|honda|toyota|delta|kia) center|"
    r"self[- ]storage|public storage|extra space|cubesmart|u-?haul|storage units|"
    r"motorcars|dealership|auto mall|chevrolet|buick|cadillac|(?:toyota|honda|ford|nissan|subaru|bmw|kia|hyundai|mazda|"
    r"volkswagen|lexus|mercedes-benz|jeep) of (?!america|indiana|north america))\b|\w (?:toyota|honda|ford|nissan|subaru)$",
    re.I,
)
# Words that are a company's name as often as a kind of place ("Tower Semiconductor"), so the map's own mark decides
MAYBE = re.compile(r"\b(tower|towers|offices?|villas?|bank|clinic|healthcare|bowling|quarters|headquarters)\b", re.I)
FREIGHT = re.compile(
    r"distribution|fulfillment|logistics|warehouse|freight|depot #|plant|factory|manufactur|assembly|food bank|wind towers",
    re.I,
)
TALL, SMALL = 20, 200_000  # over 20 m and under this many square feet with no mark of industry is an office or a hotel
USES = {
    "warehouse": "Warehouse",
    "industrial": "Industrial",
    "factory": "Factory",
    "manufacture": "Factory",
    "commercial": "Commercial",
    "hangar": "Hangar",
    "service": "Service building",
}
LOWER = {"Of", "The", "And", "At"}
COUNTY = re.compile(r"\b(county|township|twp|parish|borough)$", re.I)


def zip_towns() -> dict[str, str]:
    """The post office's town for every ZIP code."""
    z = json.loads((APP_DATA / "zips.json").read_text())
    return {z["zip"][i * 5 : i * 5 + 5]: z["cities"][c] for i, c in enumerate(z["city"])}


def town(city: str, state: str, zip_: str, towns: dict[str, str]) -> str:
    """The town as people write it. New Jersey's files give the county, and others say "Loudoun County"."""
    if state == "NJ" or COUNTY.search(city):
        name, _, where = towns.get(zip_, "").partition(", ")
        return name if where == state else ""
    if state == "VA":
        city = re.sub(r" City$", "", city)
    return re.sub(r"^(?:city|village|town) of ", "", city, flags=re.I)


def street(number: str, name: str) -> str:
    text = " ".join(f"{number} {name.replace('<null>', '')}".split())
    words = [w if re.search(r"\d", w) and not w[0].isalpha() else w.capitalize() for w in text.split()]
    keep = {"Ne", "Nw", "Se", "Sw", "Us", "Cr", "Fm", "Sr"}
    return " ".join(w.upper() if w in keep else w for w in words)


def main():
    t = pq.read_table(RAW / "outlines.parquet")
    print(f"{t.num_rows:,} outlines read")
    geo = shapely.from_wkb(t["geometry"].to_numpy(zero_copy_only=False))
    # The biggest piece, without its courtyards
    parts, owner = shapely.get_parts(geo, return_index=True)
    area = shapely.area(parts)
    order = np.lexsort((-area, owner))
    first = order[np.r_[True, np.diff(owner[order]) > 0]]
    ring = shapely.polygons(shapely.get_exterior_ring(parts[first]))
    c = shapely.centroid(ring)
    lon, lat = shapely.get_x(c), shapely.get_y(c)
    kx = np.cos(np.radians(lat))
    sqft = shapely.area(ring) * M_PER_DEG**2 * kx * SQFT
    text = lambda name: np.array([v or "" for v in t[name].to_pylist()], object)
    subtype, cls, name = text("subtype"), text("class"), text("name")
    tall = t["height"].to_numpy(zero_copy_only=False).astype(float)
    ok = (
        (sqft >= LEAST)
        & (sqft <= MOST)
        & ~np.isin(subtype, list(SKIP))
        & ~np.isin(cls, list(SKIP_CLASS))
        & ~np.array([bool(n and SKIP_NAME.search(n) and not FREIGHT.search(n)) for n in name])
    )
    print(
        f"{(sqft >= LEAST).sum():,} are {LEAST:,} square feet or more, {ok.sum():,} once the schools and such are out"
    )

    # Land the map marks as a school, a park, homes and so on says the same about a building with no label of its own
    use = pq.read_table(RAW / "use.parquet")
    kinds, zone = (
        np.array([v or "" for v in use["subtype"].to_pylist()], object),
        shapely.from_wkb(use["geometry"].to_numpy(zero_copy_only=False)),
    )
    wrong = shapely.STRtree(zone[np.isin(kinds, [*SKIP, "park", "golf", "recreation", "cemetery"])])
    ids = np.nonzero(ok & (cls == ""))[0]
    ok[ids[np.unique(wrong.query(c[ids], predicate="within")[0])]] = False
    works = shapely.STRtree(zone[~np.isin(kinds, [*SKIP, "park", "golf", "recreation", "cemetery"])])
    in_works = np.zeros(len(ok), bool)
    in_works[np.unique(works.query(c, predicate="within")[0])] = True
    marked = in_works | (subtype == "industrial") | (np.isin(cls, list(USES)) & (cls != "commercial"))
    ok &= marked | ~np.array([bool(n and MAYBE.search(n) and not FREIGHT.search(n)) for n in name])
    ok &= ~((tall > TALL) & (sqft < SMALL) & ~marked)
    # The county files leave out Washington, DC, so the app can't answer there and its buildings stay off the map
    states = shapely.union_all(
        [
            shape(f["geometry"]).buffer(0)
            for f in json.loads((APP_DATA / "states.json").read_text())["features"]
            if f["properties"]["abbr"] != "DC"
        ]
    )
    shapely.prepare(states)
    ok &= shapely.contains_xy(states, lon, lat)
    keep = np.nonzero(ok)[0]
    del t, geo, parts, area, owner, order, zone, use
    # South to north in strips, so buildings near each other sit together in the file
    keep = keep[np.lexsort((lon[keep], np.floor(lat[keep] * 4)))]
    print(f"{len(keep):,} kept")

    def corners(i):
        p = shapely.get_coordinates(ring[i]) - (lon[i], lat[i])
        flat = shapely.Polygon(np.column_stack([p[:, 0] * M_PER_DEG * kx[i], -p[:, 1] * M_PER_DEG]))
        slim = shapely.simplify(flat, 1)
        return slim if slim.geom_type == "Polygon" and slim.is_valid and slim.area > 0.9 * flat.area else flat

    flat = [corners(i) for i in keep]

    # The address most of the points at the building share, the closest one if they all differ
    a = pq.read_table(RAW / "addresses.parquet")
    flat_xy = np.column_stack(project(a["x"].to_numpy(), a["y"].to_numpy()))
    where = lambda i: shapely.transform(ring[i], lambda p: np.column_stack(project(p[:, 0], p[:, 1])))
    with ThreadPoolExecutor(4) as pool:
        placed = np.array(list(pool.map(where, keep, chunksize=2000)), object)
    tree = shapely.STRtree(placed)

    def look(cut):
        points = shapely.points(flat_xy[cut])
        p, j = tree.query(points, "dwithin", REACH / 1000)
        return cut[p], j, shapely.distance(points[p], placed[j]) * 1000

    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(look, np.array_split(np.arange(len(flat_xy)), 128)))
    pairs, far = (
        np.stack([np.concatenate([f[i] for f in found]) for i in (0, 1)]),
        np.concatenate([f[2] for f in found]),
    )
    print(f"{pairs.shape[1]:,} address points stand at them")
    # A mall can hold hundreds. The closest thirty settle it
    order = np.lexsort((far, pairs[1]))
    owner = pairs[1][order]
    rank = np.arange(len(owner)) - np.searchsorted(owner, owner)
    order = order[rank < 30]
    pairs, far = pairs[:, order], far[order]
    number, road, post, levels = (a[k].take(pairs[0]).to_pylist() for k in ("number", "street", "postcode", "levels"))
    best: dict[int, dict] = {}
    for k in range(len(far)):
        if not number[k] or not road[k]:
            continue
        mine = best.setdefault(int(pairs[1][k]), {})
        line = street(number[k], road[k])
        spot = mine.setdefault(line, [0, k])
        spot[0] += 3 if far[k] == 0 else 1
    atlas, rows = Atlas(), []
    for j, i in enumerate(keep):
        line, city, zip_ = "", "", ""
        if j in best:
            line, (_, k) = max(best[j].items(), key=lambda v: v[1][0])
            lv = [(v or {}).get("value") or "" for v in levels[k] or []]
            city = " ".join(w.capitalize() for w in (lv[-1] if len(lv) > 1 else "").split(",")[0].split())
            zip_ = (post[k] or "")[:5]
        label = "" if name[i].lower() in ("warehouse", "building", "yes") else name[i]
        use_ = USES.get(cls[i]) or (
            "Industrial" if subtype[i] == "industrial" or in_works[i] else USES.get(subtype[i], "")
        )
        rows.append([i, line, city, zip_, label, use_])
    # A state from the county map, and a town where the address has none
    fips = {
        f["properties"]["abbr"]: shape(f["geometry"]).buffer(0)
        for f in json.loads((APP_DATA / "states.json").read_text())["features"]
    }
    abbr = list(fips)
    hit = shapely.STRtree(list(fips.values())).query(c[keep], "intersects")
    state = np.full(len(keep), "", object)
    state[hit[0]] = np.array(abbr, object)[hit[1]]
    from scipy.spatial import cKDTree

    towns = atlas.towns
    closest = cKDTree(np.column_stack(project(towns["xy"][:, 0], towns["xy"][:, 1]))).query(
        np.column_stack(project(lon[keep], lat[keep]))
    )[1]
    out, post_towns = [], zip_towns()
    for j, (i, line, city, zip_, label, use_) in enumerate(rows):
        city = town(city, state[j], zip_, post_towns) or str(towns["name"][closest[j]])
        out.append(
            {
                "id": j,
                "lon": round(float(lon[i]), 5),
                "lat": round(float(lat[i]), 5),
                "sqft": int(round(sqft[i], -2)),
                "use": use_,
                "name": label,
                "address": line,
                "city": city,
                "state": state[j],
                "zip": zip_,
                "height": round(float(tall[i]), 1) if 3 < tall[i] < 80 else None,
                "shape": b.pack(shapely.get_coordinates(flat[j])[:-1]),
                "number": b.key(line).split()[0] if b.key(line) else None,
                "name_key": b.key(f"{label} {city} {state[j]}") if label else None,
            }
        )
    b.BUILDINGS_DB.unlink(missing_ok=True)
    engine = b.open_db(b.BUILDINGS_DB, b.tables)
    with engine.begin() as conn:
        for at in range(0, len(out), 20_000):
            conn.execute(insert(b.buildings), out[at : at + 20_000])
    with engine.connect() as conn:
        conn.exec_driver_sql("VACUUM")
    share = lambda k: 100 * sum(bool(r[k]) for r in out) / len(out)
    print(
        f"{len(out):,} buildings, {sum(r['sqft'] for r in out) / 1e9:.1f} billion square feet, {b.BUILDINGS_DB.stat().st_size / 1e6:.0f} MB. "
        f"Address {share('address'):.0f}%, name {share('name'):.0f}%, use {share('use'):.0f}%, height {share('height'):.0f}%"
    )


if __name__ == "__main__":
    main()
