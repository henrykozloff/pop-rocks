"""Builds the zoning files the site report reads: data/app/zoning/<market>.json and index.json.

Inputs: the official zoning files `python3 scripts/data/fetch.py zoning` saves in data/raw/zoning/,
and data/zoning_districts.csv, which says what each industrial district allows. Houston has no zoning,
so its file is only the city limits: save the Census Bureau's Texas places as data/raw/zoning/houston.zip,
from https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_48_place_500k.zip
A market whose raw file isn't here keeps the app file it has.

For every district under a site the app shows the district code and, for each building type
(warehouse, fleet depot, factory, heavy plant), one of:
  a  allowed          from data/zoning_districts.csv
  c  conditional      needs a special permit or review, from data/zoning_districts.csv
  n  not allowed      from data/zoning_districts.csv
  u  unlikely         not an industrial district, so industrial use usually needs a rezoning
  ?  check the code   planned developments and districts Pop Rocks can't classify
  z  no zoning        the city has none
The csv rows are Pop Rocks' reading of each district, not yet checked line by line against each
city's code (column `verified`); the app says so.

Polygons are simplified to about 3 m and stored as 1e-5 degree integers, delta encoded.

Usage (from the repo root):  python3 scripts/build_zoning.py
"""

import csv, json, re
from pathlib import Path

import pyogrio
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "zoning"
OUT = ROOT / "data" / "app" / "zoning"
TOL = 0.00003
USES = ["warehouse", "fleet", "factory", "heavy"]
LETTER = {"allowed": "a", "conditional": "c", "not allowed": "n", "check the code": "?"}

# key: display name, district table market, source and page shown in the app
MARKETS = {
    "nyc": (
        "New York City",
        "nyc",
        "NYC Department of City Planning zoning districts",
        "https://www.nyc.gov/site/planning/data-maps/open-data.page",
    ),
    "la_city": (
        "City of Los Angeles",
        "la",
        "City of Los Angeles zoning (LA open data)",
        "https://data.lacity.org/d/jjxn-vhan",
    ),
    "la_county": (
        "Unincorporated LA County",
        "la_county",
        "LA County Regional Planning zoning, last full refresh 2014 (check newer cases on GIS-NET)",
        "https://planning.lacounty.gov/maps-and-gis/gis-net-public/",
    ),
    "sf": ("San Francisco", "sf", "San Francisco zoning districts (DataSF)", "https://data.sf.gov/d/3i4a-hu95"),
    "seattle": ("Seattle", "seattle", "City of Seattle current land use zoning", "https://data.seattle.gov/"),
    "austin": ("Austin", "austin", "City of Austin zoning", "https://data.austintexas.gov/"),
    "dallas": (
        "Dallas",
        "dallas",
        "City of Dallas base zoning (Dallas OpenData)",
        "https://www.dallasopendata.com/d/f3t3-a5rd",
    ),
    # Fort Worth and Arlington publish under CC BY 4.0, which asks to be named along with the city and for changes to be
    # mentioned. Fort Worth also asks that people are told it gives no warranty.
    "fort_worth": (
        "Fort Worth",
        "fort_worth",
        "City of Fort Worth zoning (CC BY 4.0), simplified, with no warranty from the city",
        "https://data.fortworthtexas.gov/datasets/CFW::cfw-zoning/about",
    ),
    "arlington": (
        "Arlington",
        "arlington",
        "City of Arlington zoning (CC BY 4.0), simplified",
        "https://opendata.arlingtontx.gov/datasets/arlingtontx::zoning-districts/about",
    ),
    "grand_prairie": (
        "Grand Prairie",
        "grand_prairie",
        "City of Grand Prairie zoning (city open data)",
        "https://gptx.maps.arcgis.com/home/item.html?id=48204316c0ab4017b7073767d477c5de",
    ),
    "garland": (
        "Garland",
        "garland",
        "City of Garland zoning (Garland GIS Hub)",
        "https://data-garland.hub.arcgis.com/datasets/garland::city-of-garland-gdc-zoning-layer/about",
    ),
    "houston": (
        "Houston",
        "houston",
        "City of Houston, inside the city limits the Census Bureau maps",
        "https://www.houstontx.gov/planning/DevelopRegs/",
    ),
    "pittsburgh": (
        "Pittsburgh",
        "pittsburgh",
        "City of Pittsburgh zoning (WPRDC)",
        "https://data.wprdc.org/dataset/zoning",
    ),
    "indianapolis": ("Indianapolis", "indianapolis", "Indianapolis and Marion County zoning", "https://data.indy.gov/"),
    "miami_city": ("City of Miami", "miami", "City of Miami, Miami 21 zoning", "https://www.miamigov.com/"),
    "miami_dade": (
        "Miami-Dade County (unincorporated)",
        "miami",
        "Miami-Dade County zoning",
        "https://gis-mdc.opendata.arcgis.com/",
    ),
}
# Cities whose codes must match the table exactly. LA County's are cut to the zone already (M-1, M-1.5, C-M), and in
# Fort Worth I is light industrial but IP is an industrial park with rules of its own.
EXACT = {"la_county", "fort_worth", "arlington", "grand_prairie", "garland"}


def table():
    rows = {}
    with open(ROOT / "data" / "zoning_districts.csv", newline="") as f:
        for r in csv.DictReader(f):
            rows.setdefault(r["market"], []).append(r)
    for m in rows:  # longest prefix first, so "MR1" wins over "M"
        rows[m].sort(key=lambda r: -len(r["code_prefix"]))
    return rows


def squash(code):
    return re.sub(r"[^A-Z0-9&/]", "", code.upper())


def match(rows, code, exact=False):
    c = squash(code)
    for r in rows:
        if c == squash(r["code_prefix"]) if exact else c.startswith(squash(r["code_prefix"])):
            return r
    return None


# Plain classes for districts that aren't in the table, from each city's own category field
# where it has one, or the first letters of the code.
def by_prefix(code, rules):
    c = code.upper()
    for prefixes, cls in rules:
        if any(c.startswith(p) for p in prefixes):
            return cls
    return "other"


RULES = {
    "nyc": [
        (("PARK",), "open space"),
        (("BPC",), "mixed"),
        (("R",), "residential"),
        (("C",), "commercial"),
        (("M",), "industrial"),
    ],
    "la_city": [
        (("OS",), "open space"),
        (("PF",), "public"),
        (("A1", "A2"), "agricultural"),
        (("RAS", "MU", "NMU"), "mixed"),
        (("UI(", "NI(", "HJ("), "industrial"),
        (("R", "SL"), "residential"),
        (("CM",), "industrial"),
        (("C", "P"), "commercial"),
        (("M",), "industrial"),
    ],
    "la_county": [
        (("MPD", "SP"), "planned"),
        (("MXD",), "mixed"),
        (("M-",), "industrial"),
        (("R-", "RPD"), "residential"),
        (("A-",), "agricultural"),
        (("C-", "CPD"), "commercial"),
        (("O-S", "W"), "open space"),
        (("IT",), "public"),
    ],
    "austin": [
        (("PUD",), "planned"),
        (("P",), "public"),
        (("AG",), "agricultural"),
        (("TOD", "DMU", "CBD", "MU"), "mixed"),
        (("SF", "MF", "MH", "RR", "LA"), "residential"),
        (("LI", "MI", "IP", "W/LO", "R&D"), "industrial"),
        (("GR", "CS", "CR", "LR", "NO", "LO", "GO", "CH", "CW"), "commercial"),
    ],
    "dallas": [
        (("MU", "CA-"), "mixed"),
        (("A(A)",), "agricultural"),
        (("R-", "D(A)", "TH", "CH", "MF", "MH"), "residential"),
        (("CR", "RR", "NS", "NO", "LO", "MO", "GO", "MC", "P(A)"), "commercial"),
    ],
    "fort_worth": [
        (("CB-", "BU-", "MU-2", "NS-", "PI", "SY-", "TL-"), "form based"),  # some of these take light industry
        (("AG",), "agricultural"),
        (("CF",), "public"),
        (("O-",), "open space"),  # the two floodplain districts
        (("MU-1",), "mixed"),
        (("A-", "AR", "B", "C", "D", "R1", "R2", "UR", "MH"), "residential"),
        (("E", "F", "G", "H"), "commercial"),
        (("IP",), "industrial"),
    ],
    "arlington": [
        (("RS", "RE", "RM", "MH", "VG"), "residential"),
        (("DT", "CMU", "UN", "TN", "DB"), "mixed"),
        (("LO", "OC", "NC", "CC", "GC"), "commercial"),
        (("UTA",), "public"),
    ],
    "grand_prairie": [
        (("LI",), "industrial"),
        (("LAKE",), "open space"),
        (("SF", "2F", "MF"), "residential"),
        (("CA", "MU"), "mixed"),
        (("C", "GR", "NS", "O"), "commercial"),
        (("HD",), "public"),
        (("A",), "agricultural"),
    ],
    "garland": [
        (("AG",), "agricultural"),
        (("SF", "2F", "MF"), "residential"),
        (("DT", "UB", "UR"), "mixed"),
        (("NO", "CO", "NS", "CR"), "commercial"),
    ],
    "indianapolis": [
        (("DA",), "agricultural"),
        (("D",), "residential"),
        (("CBD", "MU"), "mixed"),
        (("C",), "commercial"),
        (("I",), "industrial"),
        (("PK",), "open space"),
        (("SU", "HD", "UQ"), "public"),
    ],
    "miami_city": [
        (("T3",), "residential"),
        (("T4", "T5", "T6"), "mixed"),
        (("CS",), "open space"),
        (("CI",), "public"),
        (("D1", "D2"), "industrial"),
        (("D3",), "industrial"),
    ],
    "miami_dade": [
        (("RU", "EU", "RE"), "residential"),
        (("BU",), "commercial"),
        (("IU",), "industrial"),
        (("AU",), "agricultural"),
        (("OPD", "PAD"), "planned"),
        (("GU",), "other"),
    ],
}


def la_county_base(z):
    # "M-1-DP" or "M-1.5-10000" -> "M-1" / "M-1.5". The first part is the zone, the rest is lot
    # size or a combining zone.
    m = re.match(r"[A-Z]+(-(\d+(\.\d+)?|[A-Z]+))?", (z or "").strip().upper())
    return m.group(0) if m else ""


def la_base(z):
    # "[Q]M2-1-CUGU" or "(T)(Q)C2-1VL" -> "M2" / "C2"
    z = re.sub(r"^(\[[^\]]*\]|\([^)]*\))+", "", (z or "").strip())
    z = re.sub(r"^Q(?=[A-Z])", "", z)  # a Q qualifier written without brackets: QC2-1 is C2 with conditions
    return z.split("-")[0]


def text(v):
    return v.strip() if isinstance(v, str) else ""


def from_category(words):
    t = (words or "").lower()
    if "industr" in t or "manufactur" in t or "pdr" in t or "maritime" in t:
        return "industrial"
    if "mixed" in t or "downtown" in t:
        return "mixed"
    if "resid" in t or "family" in t:
        return "residential"
    if "commerc" in t or "business" in t:
        return "commercial"
    if "park" in t or "open space" in t:
        return "open space"
    if "public" in t or "institution" in t:
        return "public"
    if "planned" in t:
        return "planned"
    return "other"


def planned(number, base):
    """A planned district goes by an ordinance of its own. The base is the district that ordinance starts from."""
    return "PD " + "/".join(x for x in (number, base) if x), "Planned Development", "planned"


def districts(key):
    """Yields (code, meaning, category or None, geometry) for one market."""
    if key == "houston":
        places = pyogrio.read_dataframe(RAW / "houston.zip")
        yield "Houston", None, "no zoning", places.geometry[places["NAME"] == "Houston"].iloc[0]
        return
    if key == "grand_prairie":  # its planned districts are a layer of their own, and win where the two overlap
        d = pyogrio.read_dataframe(RAW / "grand_prairie_pd.geojson")
        for _, r in d.iterrows():
            yield *planned(text(r["ZONE_CLASS"]).removeprefix("PD-"), text(r["SUB_ZONE"])), r.geometry
    path = RAW / f"{key}.geojson"
    d = pyogrio.read_dataframe(path)
    for _, r in d.iterrows():
        g = r.geometry
        if key == "nyc":
            z = str(r["ZONEDIST"])
            yield z, ("Mixed with housing (" + z.split("/")[1] + ")" if "/" in z else None), None, g
        elif key == "la_city":
            yield la_base(r["zone_cmplt"]), str(r["zone_cmplt"]), None, g
        elif key == "la_county":
            yield la_county_base(r["ZONE"]), str(r["Z_DESC"] or "").strip().capitalize(), None, g
        elif key == "sf":
            yield str(r["zoning_sim"]), str(r["districtna"]).title(), from_category(r["gen"]), g
        elif key == "seattle":
            z = str(r["ZONING"] or "")
            yield (
                z.split(" ")[0],
                str(r["CATEGORY_DESC"] or ""),
                from_category(f"{r['CLASS_DESC']} {r['CATEGORY_DESC']}"),
                g,
            )
        elif key == "austin":
            yield str(r["ZONING_BASE"] or ""), str(r["ZONING_ZTYPE"] or ""), None, g
        elif key == "dallas":
            z = str(r["zone_dist"])
            if z in ("PD", "CD"):
                name = "Planned Development" if z == "PD" else "Conservation District"
                yield str(r["long_zone_dist"]), name, "planned", g
            else:
                yield z, None, None, g
        elif key == "fort_worth":
            z = text(r["ZONING"])
            if z == "PD":
                yield *planned(text(r["PD"]), text(r["BASE_ZONING"])), g
            else:
                yield z, None, None, g
        elif key == "arlington":
            z, detail = text(r["DISTRICT"]), text(r["ZONINGDETAIL"])
            if z == "PD":
                yield detail, "Planned Development", "planned", g
            elif z in ("LI", "IM") and "EDO" in detail:  # an overlay can change what the district allows
                yield detail, f"{z} in the Entertainment District Overlay", "industrial", g
            else:
                yield z, None, None, g
        elif key == "grand_prairie":
            z = text(r["ZONE_CLASS"])
            if z.startswith("PD-"):
                yield *planned(z.removeprefix("PD-"), ""), g
            else:
                yield z, None, None, g
        elif key == "garland":
            z = text(r["BASE_ZONE"])  # "PD IN" is a planned district based on IN, and "MIXED" one based on several
            if z == "MIXED" or z.startswith("PD "):
                yield *planned(text(r["PD_NUM"]), z.removeprefix("PD ").replace("MIXED", "")), g
            else:
                yield z, None, None, g
        elif key == "pittsburgh":
            yield (
                str(r["zon_new"] or ""),
                str(r["full_zoning_type"] or "").title(),
                from_category(f"{r['legendtype']} {r['full_zoning_type']}"),
                g,
            )
        elif key == "indianapolis":
            yield str(r["CODE1"] or ""), None, None, g
        elif key == "miami_city":
            yield str(r["Transect"] or r["M21_ZONE"] or ""), str(r["Transect_Desc"] or ""), None, g
        elif key == "miami_dade":
            yield str(r["ZONE"] or ""), str(r["ZONE_DESC"] or ""), None, g


GENERIC = {
    "industrial": "????",
    "residential": "uuuu",
    "commercial": "uuuu",
    "mixed": "uuuu",
    "open space": "uuuu",
    "public": "uuuu",
    "agricultural": "uuuu",
    "planned": "????",
    "form based": "????",
    "other": "????",
    "no zoning": "zzzz",
}


def encode_ring(coords):
    out, px, py = [], 0, 0
    for x, y in coords:
        ix, iy = round(x * 1e5), round(y * 1e5)
        out += [ix - px, iy - py]
        px, py = ix, iy
    return out


def build(key, rows):
    name, market, source, url = MARKETS[key]
    codes, index, polys = [], {}, []
    minx = miny = 1e9
    maxx = maxy = -1e9
    for code, meaning, cat, geom in districts(key):
        if geom is None or not code or code == "None":
            continue
        g = shape(geom.__geo_interface__) if hasattr(geom, "__geo_interface__") else geom
        g = g.simplify(TOL, preserve_topology=True)
        if g.is_empty:
            continue
        if code not in index:
            r = match(rows.get(market, []), code, exact=key in EXACT)
            if r:
                cls, verdict, verified = r["class"], "".join(LETTER[r[u]] for u in USES), r["verified"] == "yes"
                label = r["meaning"] + (f", {meaning[0].lower()}{meaning[1:]}" if key == "nyc" and meaning else "")
            else:
                cls = cat or by_prefix(code, RULES.get(key, []))
                verdict = GENERIC.get(cls, "????")
                label, verified = meaning or "", False
            index[code] = len(codes)
            codes.append([code, label[:80], cls, verdict, verified])
        ci = index[code]
        for part in getattr(g, "geoms", [g]):
            if part.geom_type != "Polygon":
                continue
            rings = [encode_ring(part.exterior.coords)] + [encode_ring(h.coords) for h in part.interiors]
            polys.append([ci] + rings)
            b = part.bounds
            minx, miny, maxx, maxy = min(minx, b[0]), min(miny, b[1]), max(maxx, b[2]), max(maxy, b[3])
    out = {"key": key, "name": name, "source": source, "url": url, "codes": codes, "polys": polys}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{key}.json").write_text(json.dumps(out, separators=(",", ":")))
    size = (OUT / f"{key}.json").stat().st_size / 1e6
    ind = sum(1 for c in codes if c[2] == "industrial")
    print(f"{key}: {len(polys)} polygons, {len(codes)} districts ({ind} industrial), {size:.1f} MB")
    return {
        "key": key,
        "name": name,
        "source": source,
        "url": url,
        "bbox": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
    }


def main():
    rows, path = table(), OUT / "index.json"
    had = {m["key"]: m for m in json.loads(path.read_text())["markets"]} if path.exists() else {}
    index = []
    for key in MARKETS:
        if (RAW / f"{key}.geojson").exists() or (RAW / f"{key}.zip").exists():
            index.append(build(key, rows))
        else:
            print(f"{key}: no raw file, {'keeping the one the app has' if key in had else 'skipped'}")
            index += [had[key]] if key in had else []
    path.write_text(json.dumps({"markets": index}, indent=1))
    print(f"index.json: {len(index)} markets")


if __name__ == "__main__":
    main()
