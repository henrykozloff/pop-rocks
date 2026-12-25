"""Builds data/buildings.db: every building of 50,000 square feet or more in the lower 48 that could hold
automation, with its outline, size, height, use and street address. Reads data/raw/land/ov, which
scripts/data/fetch_land.py downloads from Overture Maps (steps `buildings`, `outlines` and `addresses`).

Usage (from the repo root):  python scripts/build_buildings.py
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import shapely
from scipy.spatial import cKDTree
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
NEXT_KM = 3  # how far off a building can lend its town to one without
# Uses nobody would automate a floor in. Anything unmarked stays
SKIP = {"education", "medical", "religious", "residential", "entertainment", "civic", "military", "transportation"}
SKIP_LAND = SKIP | {"park", "golf", "recreation", "cemetery"}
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
    r"\b(school(?! specialty)|college|university|church|hospital|apartments?|condo\w*|hotel|casino|resort|arena|stadium|"
    r"coliseum|gym\w*|elementary|academy|jail|prison|correctional|airport|terminal|parking|garage(?! door)|convention|museum|"
    r"theat\w+|cinema\w*|mall|library|courthouse|city hall|dorm\w*|residence|temple|mosque|synagogue|ymca|fitness|"
    r"shopping|plaza|marketplace|supercenter|walmart|target|costco|home depot|lowe'?s|sam'?s club|kroger|safeway|"
    r"schools|high ?school|hotels|resorts|arenas|conventions|\w*dome|field ?house|expo|exposition|fairgrounds?|rink|"
    r"racetrack|raceway|sportsplex|sports (?:\w+ ){0,2}(?:center|complex|park|club|forum|dome|academy)|natatorium|"
    r"aquatic center|retirement (?:community|home|village)|senior (?:living|care|community|high)|greenhouses?|shoppes|outlets|"
    r"kohl'?s|macy'?s|jcpenney|sears|publix|meijer|menards|ikea|best buy|bloomingdale'?s|nordstrom|dillard'?s|belk|"
    r"boscov'?s|hobby lobby|bj'?s|winco|wegmans|shoprite|fred meyer|cabela'?s|bass pro|topgolf|market basket|"
    r"hilton|marriott|hyatt|sheraton|westin|radisson|holiday inn|inn|suites|doubletree|ramada|best western|motel|"
    r"howard johnson|baymont|econo lodge|ritz-carlton|galleria|westfield|towne? cent(?:er|re)|"
    r"lofts|gables|credit union|nursing|rehab\w*|assisted living|"
    r"(?:care|health|cancer|surgery) center|medical (?:cent\w+|clinic|group|plaza|offices?|arts|buildings?|education|park|"
    r"campus|pavilion|schools?|mall|tower|lodge|facility|care facility|professional|research|science)|"
    r"corrections?|detention|penitentiary|juvenile|(?:justice|corrections?) (?:center|complex)|sheriff'?s?|barracks|concourse|"
    r"outlet (?:mall|center|stores?)|sports (?:campus|hub)|trampoline\w*|racquet\w*|adventure park|outer works?|"
    r"federal (?:center|building|courthouse)|(?:municipal|community|athletic|recreation|civic|events?|conference) center|"
    r"auditorium|amphitheat\w+|aquarium|zoo|skating|bowlero|ice (?:palace|world|arena|center|house|gardens)|"
    r"(?:american airlines|smoothie king|moda|wells fargo|state farm|capital one|united|honda|toyota|delta|kia) center|"
    r"self[- ]storage|public storage|extra space|cubesmart|u-?haul|storage (?:units|rentals|king|sense|star|max|place|world)|"
    r"mini[- ]?(?:price )?storage|mini[- ]?warehouses?|storquest|morningstar storage|(?:rv|boat) storage|(?:u-?|simply )?stor-(?:all|it|um)|"
    r"motorcars|dealership|auto mall|chevrolet|buick|cadillac|(?:toyota|honda|ford|nissan|subaru|bmw|kia|hyundai|mazda|"
    r"volkswagen|lexus|mercedes-benz|jeep) of (?!america|indiana|north america))\b|\w (?:toyota|honda|ford|nissan|subaru)$",
    re.I,
)
# Out whatever else the name or the map says: a "Factory Outlet Mall" makes nothing
ALWAYS = re.compile(r"\b(outlet mall|self[- ]storage|mini[- ]?storage)\b", re.I)
# Words that are a company's name as often as a kind of place ("Tower Semiconductor"), so the map's own mark decides
MAYBE = re.compile(r"\b(tower|towers|offices?|villas?|bank|clinic|healthcare|bowling|quarters|headquarters)\b", re.I)
FREIGHT = re.compile(
    r"distribution|fulfillment|logistics|warehouse|freight|depot #|plant|factory|manufactur|assembly|food bank|wind towers|"
    r"(?<!washington )\bdc(?: ?#?\d|$)|\bfc ?\d|flow center|sortation|e-commerce|costco depot",
    re.I,
)
# Square feet: past this the map's mark says more than a chain's name, since that is where a chain keeps its goods
MARK_WINS = {"warehouse": 300_000, "industrial": 400_000, "factory": 0, "manufacture": 0}
# Rooms by the month, when nothing marks the place as a warehouse. Cold stores and movers have real floors
ROOMS = re.compile(r"(?<!cold )(?<!energy )\bstorage\b(?! solutions)", re.I)
MOVERS = re.compile(
    r"moving|movers|delivery|organi[sz]ation|transfer|transport|records?|police|tobacco|depot|van lines", re.I
)
# Tanks and basins the map draws like buildings. A water "treatment plant" is no factory, so FREIGHT doesn't save these
WATER = re.compile(
    r"\breservoirs?\b|(?<!van )(?<!beaver )\bdam\b|cooling tower|clear ?well|\baeration|pump(?:ing)? station|storage tanks?|ammonia tank|"
    r"\b(?:water|waste ?water|sewer|sewage) (?:treatment|filtration|reclamation|purification|production|pollution|storage|district)|"
    r"\bwater (?:and|&) sewer|\w*filtration (?:plant|building|facility)|\b(?<!world )(?<!american )(?<!fire and )water ?works\b(?! manuf)|substation$",
    re.I,
)
# Shops with a name few others have. The big chains are learned from the map, in `chains`
SHOP_NAME = re.compile(
    r"\b((?<!metal )super ?markets?|supermercado|super (?:market|saver|stop)|grocery|food store|thrift store|camping world|"
    r"carmax|h-e-b|hy-vee|runnings|sutherland'?s|life time|main event|commissary|(?:base|post|navy) exchange|coborn'?s|"
    r"dierbergs|weis markets|whole foods|trader joe'?s)\b",
    re.I,
)
SHOPS = {"retail", "supermarket", "hotel", "sports_centre"}
WORKS = {"warehouse", "industrial", "factory", "manufacture", "hangar", "service"}
SHOP_SIZE = 100_000  # square feet: a big shop, for the ones whose usual size nobody knows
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
COUNTY = re.compile(
    r"\b(county|co|township|twp|parish|borough|indian res)$|^(?:sarpy|natrona|yazoo|wmat|elizabethport)$", re.I
)
# The post office's names for a mail center or a siding, which nobody says a building is in
MAIL_ONLY = {"North Metro, GA", "Red Oak, GA", "Nazareth, MI", "Lehigh Valley, PA", "Una, SC", "Cade, LA"}


def known(text: str | None) -> str:
    """Some counties write "<null>" where they know nothing."""
    return " ".join(re.sub(r"<null>", " ", text or "", flags=re.I).split())


def not_works(name: str, cls: str, sqft: float) -> bool:
    """Named like a school, a shop and so on."""
    if ALWAYS.search(name):
        return True
    if not SKIP_NAME.search(name) or FREIGHT.search(name):
        return False
    return "convention" in name.lower() or sqft <= MARK_WINS.get(cls, np.inf)


def chain_name(name: str) -> str:
    """ "Hy-Vee #1204" and "Hy-Vee" are one chain."""
    return b.key(re.sub(r"\s*#?\d+$", "", name))


def chains(names, classes, sizes) -> dict[str, float]:
    """The names the map puts on two or more shops or hotels and hardly ever on a warehouse or a plant, with the usual
    size of one."""
    shops, works = defaultdict(list), Counter()
    for name, cls, size in zip(names, classes, sizes):
        if name and cls in SHOPS:
            shops[chain_name(name)].append(size)
        elif name and cls in WORKS:
            works[chain_name(name)] += 1
    return {n: float(np.median(k)) for n, k in shops.items() if len(n) > 2 and len(k) > 1 and len(k) > 4 * works[n]}


def is_store(name: str, cls: str, sqft: float, usual: dict[str, float]) -> bool:
    """A chain's shop, and not the far bigger building it keeps its goods in."""
    if cls in ("warehouse", "factory", "manufacture"):
        return False
    other = SHOP_SIZE if SHOP_NAME.search(name) and not FREIGHT.search(name) else 0
    size = usual.get(chain_name(name), other)
    return size > 0 and sqft < max(1.5 * SHOP_SIZE, 3 * size)


def zip_towns() -> dict[str, str]:
    """The post office's town for every ZIP code."""
    z = json.loads((APP_DATA / "zips.json").read_text())
    return {z["zip"][i * 5 : i * 5 + 5]: z["cities"][c] for i, c in enumerate(z["city"])}


# Tax districts and open country: "03", "District Four", "Unorganized Territory 2"
NO_TOWN = re.compile(r"\d|^(?:district (?:three|four|six)|rural|uninc .*)$", re.I)


@lru_cache
def known_towns() -> frozenset[str]:
    """ "Baton Rouge, LA" and every other town that the place search or the post office knows."""
    t = json.loads((APP_DATA / "towns.json").read_text())
    return frozenset(f"{name}, {t['states'][s]}" for name, s in zip(t["names"], t["st"])) | set(zip_towns().values())


def plainly(name: str) -> str:
    """ "St Petersburg" and "Saint Petersburg" read the same, and so do "Mc Lean" and "McLean"."""
    words = [
        {"saint": "st", "mount": "mt", "fort": "ft", "twp": "township"}.get(w, w)
        for w in re.findall(r"[a-z]+", name.lower())
    ]
    return "".join(words)


@lru_cache
def spellings() -> dict[tuple[str, str], str]:
    """How the place search spells each town, the biggest one where two sound the same."""
    t = json.loads((APP_DATA / "towns.json").read_text())
    return {(plainly(n), t["states"][s]): n for n, s in reversed(list(zip(t["names"], t["st"])))}


COUNTED = "first|second|third|fourth|fifth|sixth|seventh|eighth|ninth"
IRISH = "Bannon|Brien|Connell|Connor|Day|Donnell|Fallon|Hara|Hare|Keefe|Malley|Neal|Neil"


SHORT_NAMES = (
    r"\b(?:Afb|Csx|Dfw|Ibm|Ii|Iii|Iv|Jfk|Lbj|Mlk|Nasa|Pga|Ups|Usa|Vfw|Ymca|(?:Cth|Ih|Ky|Nc|Sc|Sh|Sth)(?= \d))\b"
)


def capitals(text: str) -> str:
    """ "Mcdowell" and "Mc Dowell" are McDowell, "O'connor" is O'Connor and "Winston-salem" is Winston-Salem."""
    small = f"and|by|de|du|in|of|on|the|to|{COUNTED}"  # "Croton-on-Hudson" and "Thirty-second Street"
    text = re.sub(rf"(?<=[A-Za-z]{{2}}-)(?!(?:{small})\b)[a-z]", lambda m: m[0].upper(), text)
    text = re.sub(rf"\bO (?=(?:{IRISH})\b)", "O'", text)
    text = re.sub(SHORT_NAMES, lambda m: m[0].upper(), text)
    return re.sub(r"\b(Mc|[OD]') ?([a-z]|(?<=Mc )[A-Z])(?=[a-zA-Z]{2})", lambda m: m[1] + m[2].upper(), text)


def spelled(city: str, state: str) -> str:
    """The town the way the place search spells it, so one town doesn't show up as two."""
    found = spellings().get((plainly(city), state), "")
    apart = min(map(len, city.split()), default=0) > 3  # Long View isn't Longview, but Mc Lean is McLean
    return found if found and not (apart and found.isalpha()) else capitals(city)


def town(city: str, state: str, zip_: str, towns: dict[str, str]) -> str:
    """The town as people write it. New Jersey's files give the county, and others say "Loudoun County"."""
    code = len(city) < 4 and f"{city}, {state}" not in known_towns()  # "Gol" for Goleta
    if not city or code or NO_TOWN.search(city) or state == "NJ" or COUNTY.search(city):
        name, _, where = towns.get(zip_, "").partition(", ")
        return ("Elizabeth" if name == "Elizabethport" else name) if where == state else ""
    city = re.sub(r"^(?:city|village|town) of ", "", city, flags=re.I)
    city = re.sub(r" \(.+\)$", "", city)  # "Draper City (sl Co)"
    # "Baton Rouge City" and "Leesburg Town", but not "Culver City" or "Salt Lake City"
    short, known = re.sub(r" (?:City|Town|Unincorporated)$", "", city), known_towns()
    if re.match(r"St\.? George City$", city):  # a new city in Louisiana, and an old one in Utah
        return "St. George"
    return short if f"{short}, {state}" in known and f"{city}, {state}" not in known else city


def borrowed(lon, lat, state, city) -> np.ndarray:
    """A town for every building, where `city` is blank for the ones without. The closest building that has one in the
    same state lends it, up to NEXT_KM away, and past that the post office's town for the closest ZIP code. Tried on
    20,000 buildings whose town is known, the first is right 9 times in 10 and the second 3 in 4."""
    z = json.loads((APP_DATA / "zips.json").read_text())
    offices = np.array([z["cities"][c] for c in z["city"]], object)
    spots = np.column_stack(project(*(np.array(z["xy"], float).reshape(-1, 2) / 1000).T))
    xy, out = np.column_stack(project(lon, lat)), np.array(city, object)
    for one in np.unique(state[state != ""]):
        blank, told = (np.nonzero((state == one) & on)[0] for on in (out == "", out != ""))
        post = np.nonzero([o.endswith(f", {one}") and o not in MAIL_ONLY for o in offices])[0]
        if not len(blank) or not len(post):
            continue
        out[blank] = [offices[i][:-4] for i in post[cKDTree(spots[post]).query(xy[blank])[1]]]
        if len(told):
            km, i = cKDTree(xy[told]).query(xy[blank])
            out[blank[km <= NEXT_KM]] = np.array(city, object)[told[i[km <= NEXT_KM]]]
    return out


def street(number: str, name: str) -> str:
    """The address as people write it. "(14741) Ave" and "Hwy 11 N Highway 11 North" aren't one."""
    text = " ".join(f"{number} {name}".split())
    text = re.sub(r"^[NSEW] (\d+ .+? (\w+)) \2$", r"\1", text, flags=re.I)  # "N 1120 N. Florida Ave Ave"
    text = re.sub(r"^(\d+\S*) 0+ ", r"\1 ", text)  # "750 0 Industrial Ave"
    text = re.sub(r"^(\d+-0)-(\d )", r"\1\2", text)  # "17-0-1 Pollitt Drive" is number 17-01
    if not re.match(r"[NSEW]?\d", text, re.I):
        return ""
    words = [w if re.search(r"\d", w) and not w[0].isalpha() else w.capitalize() for w in text.split()]
    keep = {"Ne", "Nw", "Se", "Sw", "Us", "Cr", "Fm", "Sr"}
    text = " ".join(w.upper() if w in keep else w for w in words)
    return capitals(re.sub(r"(\d)(st|nd|rd|th)\b", lambda m: m[0].lower(), text, flags=re.I))  # "209th", not "209TH"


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
    del geo, parts, area, owner, order  # all of it at once wouldn't fit on a small computer
    text = lambda name: np.array([known(v).replace("’", "'") for v in t[name].to_pylist()], object)
    subtype, cls, name = text("subtype"), text("class"), text("name")
    tall = t["height"].to_numpy(zero_copy_only=False).astype(float)
    ok = (
        (sqft >= LEAST)
        & (sqft <= MOST)
        & ~np.isin(subtype, list(SKIP))
        & ~np.isin(cls, list(SKIP_CLASS))
        & ~np.array([bool(n) and not_works(n, k, s) for n, k, s in zip(name, cls, sqft)])
        & ~np.array([bool(n and WATER.search(n)) for n in name])
    )
    stores = chains(name, cls, sqft)
    ok &= ~np.array([bool(n) and is_store(n, k, s, stores) for n, k, s in zip(name, cls, sqft)])
    print(
        f"{(sqft >= LEAST).sum():,} are {LEAST:,} square feet or more, {ok.sum():,} once the schools and such are out"
    )

    # Land the map marks as a school, a park, homes and so on says the same about a building with no label of its own
    ids, wrong, in_works = np.nonzero(ok)[0], np.zeros(len(ok), bool), np.zeros(len(ok), bool)
    for part in pq.ParquetFile(RAW / "use.parquet").iter_batches(20_000, columns=["subtype", "geometry"]):
        other = np.isin([v or "" for v in part["subtype"].to_pylist()], list(SKIP_LAND))
        zone = shapely.STRtree(shapely.from_wkb(part["geometry"].to_numpy(zero_copy_only=False)))
        at, land = zone.query(c[ids], predicate="within")
        wrong[ids[at[other[land]]]] = True
        in_works[ids[at[~other[land]]]] = True
    ok &= ~(wrong & (cls == ""))
    marked = in_works | (subtype == "industrial") | (np.isin(cls, list(USES)) & (cls != "commercial"))
    ok &= marked | ~np.array([bool(n and MAYBE.search(n) and not FREIGHT.search(n)) for n in name])
    ok &= marked | ~np.array(
        [bool(n and ROOMS.search(n) and not MOVERS.search(n) and not FREIGHT.search(n)) for n in name]
    )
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
    # The map draws a few of them twice, one on top of the other
    spots = np.column_stack([lon[keep], lat[keep]]).round(5)
    keep = keep[np.sort(np.unique(spots, axis=0, return_index=True)[1])]
    del t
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
    where = lambda i: shapely.transform(ring[i], lambda p: np.column_stack(project(p[:, 0], p[:, 1])))
    with ThreadPoolExecutor(4) as pool:
        placed = np.array(list(pool.map(where, keep, chunksize=2000)), object)
    tree, found, rows_at = shapely.STRtree(placed), [], []

    def look(xy):
        points = shapely.points(xy)
        p, j = tree.query(points, "dwithin", REACH / 1000)
        return p, j, shapely.distance(points[p], placed[j]) * 1000

    for a in pq.ParquetFile(RAW / "addresses.parquet").iter_batches(100_000):
        p, j, away = look(np.column_stack(project(a["x"].to_numpy(), a["y"].to_numpy())))
        found.append((j, away))
        rows_at.append(a.select(["number", "street", "postcode", "levels"]).take(pa.array(p)))
    here, far = (np.concatenate(v) for v in zip(*found))
    print(f"{len(here):,} address points stand at them")
    # A mall can hold hundreds. The closest thirty settle it
    order = np.lexsort((far, here))
    owner = here[order]
    rank = np.arange(len(owner)) - np.searchsorted(owner, owner)
    order = order[rank < 30]
    here, far = here[order], far[order]
    number, road, post, levels = (v.to_pylist() for v in pa.Table.from_batches(rows_at).take(pa.array(order)).columns)
    # The state comes from the county map. An address in another one belongs to a neighbor over the line
    atlas = Atlas()
    state = np.array([(atlas.county(lon[i], lat[i], close=True) or "")[-2:] for i in keep], object)
    best: dict[int, dict] = {}
    number, road = [known(v) for v in number], [known(v) for v in road]
    for k in range(len(far)):
        home = known((levels[k][0] or {}).get("value")) if levels[k] else ""
        if not number[k] or not road[k] or (len(home) == 2 and home != state[here[k]]):
            continue
        mine = best.setdefault(int(here[k]), {})
        line = street(number[k], road[k])
        spot = mine.setdefault(line, [0, k])
        spot[0] += 3 if far[k] == 0 else 1
    rows = []
    for j, i in enumerate(keep):
        line, city, zip_ = "", "", ""
        if j in best:
            line, (_, k) = max(best[j].items(), key=lambda v: v[1][0])
            lv = [known((v or {}).get("value")) for v in levels[k] or []]
            city = " ".join(w.capitalize() for w in (lv[-1] if len(lv) > 1 else "").split(",")[0].split())
            zip_ = known(post[k])[:5]
        label = "" if name[i].lower() in ("warehouse", "building", "yes") else name[i]
        use_ = USES.get(cls[i]) or (
            "Industrial" if subtype[i] == "industrial" or in_works[i] else USES.get(subtype[i], "")
        )
        rows.append([i, line, city, zip_, label, use_])
    post_towns = zip_towns()
    given = [town(city, state[j], zip_, post_towns) for j, (_, _, city, zip_, _, _) in enumerate(rows)]
    cities, out = borrowed(lon[keep], lat[keep], state, given), []
    for j, (i, line, _, zip_, label, use_) in enumerate(rows):
        city = spelled(str(cities[j]), state[j])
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
