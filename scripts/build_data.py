"""Builds the map's static data files from public sources.

Usage: python3 scripts/build_data.py <raw dir> <out dir>

Raw inputs (see README for where each comes from):
  tl_XX.geojson         HIFLD electric transmission lines, one file per state
  gppd.csv              WRI Global Power Plant Database v1.3.0
  ne_roads.geojson      Natural Earth 10m roads
  ne_urban.geojson      Natural Earth 10m urban areas
  ne_places.geojson     Natural Earth 10m populated places
  states.raw.geojson    US Census state boundaries (us-atlas)
  counties.raw.geojson  US Census county boundaries (us-atlas)
"""
import csv, json, math, sys, collections
from pathlib import Path
from shapely.geometry import shape, mapping, Point, box
from shapely.strtree import STRtree
from shapely.ops import unary_union

RAW, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

# Lower 48 states plus DC. Alaska, Hawaii and territories are left out.
COVERED = {
    "01": "AL", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE", "11": "DC", "12": "FL", "13": "GA",
    "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA",
    "26": "MI", "27": "MN", "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM",
    "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD",
    "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA", "54": "WV", "55": "WI", "56": "WY",
}
SKIP = {"02", "15", "60", "66", "69", "72", "78"}  # AK, HI and territories


def rnd(obj, nd=4):
    if isinstance(obj, float):
        return round(obj, nd)
    if isinstance(obj, (list, tuple)):
        return [rnd(x, nd) for x in obj]
    if isinstance(obj, dict):
        return {k: rnd(v, nd) for k, v in obj.items()}
    return obj


def write(name, features):
    fc = {"type": "FeatureCollection", "features": features}
    (OUT / name).write_text(json.dumps(fc, separators=(",", ":")))
    print(f"{name}: {len(features)} features, {(OUT / name).stat().st_size / 1e6:.2f} MB")


def geom_out(g, tol, nd=4):
    g = g.simplify(tol, preserve_topology=True) if tol else g
    return rnd(mapping(g), nd)


# ---------- states and counties ----------
states_raw = json.load(open(RAW / "states.raw.geojson"))["features"]
states, covered_geoms, NAME_TO_ABBR = [], {}, {}
for f in states_raw:
    fips = str(f["id"]).zfill(2)
    if fips in SKIP:
        continue
    g = shape(f["geometry"])
    if fips in COVERED:
        covered_geoms[COVERED[fips]] = g
    NAME_TO_ABBR[f["properties"]["name"]] = COVERED.get(fips, "")
    states.append({"type": "Feature", "properties": {"name": f["properties"]["name"], "abbr": COVERED.get(fips, ""), "covered": fips in COVERED},
                   "geometry": geom_out(g, 0.01, 3)})
write("states.json", states)

covered_union = unary_union(list(covered_geoms.values()))
bounds_box = box(*covered_union.bounds).buffer(1.5)

counties = []
county_centroids = []
for f in json.load(open(RAW / "counties.raw.geojson"))["features"]:
    sid = str(f["id"]).zfill(5)[:2]
    if sid not in COVERED:
        continue
    g = shape(f["geometry"])
    nm = f["properties"]["name"]
    counties.append({"type": "Feature", "properties": {"name": nm, "state": COVERED[sid]}, "geometry": geom_out(g, 0.006, 3)})
    c = g.representative_point()
    county_centroids.append({"name": f"{nm} County", "kind": "county", "state": COVERED[sid], "lon": round(c.x, 4), "lat": round(c.y, 4), "pop": 0})
write("counties.json", counties)

state_tree = STRtree(list(covered_geoms.values()))
state_keys = list(covered_geoms.keys())


def state_of(lon, lat):
    p = Point(lon, lat)
    for i in state_tree.query(p):
        if covered_geoms[state_keys[i]].contains(p):
            return state_keys[i]
    return None


# ---------- urban areas and highways ----------
urban = []
for f in json.load(open(RAW / "ne_urban.geojson"))["features"]:
    g = shape(f["geometry"])
    if g.intersects(bounds_box) and f["properties"]["area_sqkm"] >= 15:
        urban.append({"type": "Feature", "properties": {}, "geometry": geom_out(g, 0.002, 3)})
write("urban.json", urban)

roads = []
for f in json.load(open(RAW / "ne_roads.geojson"))["features"]:
    p = f["properties"]
    if p.get("sov_a3") != "USA" or p["type"] not in ("Major Highway", "Beltway", "Bypass"):
        continue
    g = shape(f["geometry"])
    if not g.intersects(bounds_box):
        continue
    label = p.get("label") or p.get("name") or ""
    roads.append({"type": "Feature", "properties": {"name": label, "ex": int(p.get("expressway") or 0)}, "geometry": geom_out(g, 0.001, 4)})
write("highways.json", roads)

# ---------- transmission lines ----------
lines, seen = [], set()
for path in sorted(RAW.glob("tl_*.geojson")):
    for f in json.load(open(path))["features"]:
        p = f["properties"]
        if p["id"] in seen:
            continue
        seen.add(p["id"])
        coords = f["geometry"]["coordinates"]
        if len(coords) < 2:
            continue
        kv = p["kv"]
        status = {"IN SERVICE": "in", "UNDER CONSTRUCTION": "uc", "INACTIVE": "off"}.get(p["status"], "na")
        # Keep both ends exact (they mark substations) and thin the bends a little.
        g = shape(f["geometry"]).simplify(0.0004, preserve_topology=False)
        pts = list(g.coords) if g.geom_type == "LineString" and len(g.coords) >= 2 else coords
        pts = [list(pt[:2]) for pt in pts]
        pts[0], pts[-1] = list(coords[0][:2]), list(coords[-1][:2])
        lines.append({"type": "Feature", "properties": {"id": int(p["id"]), "kv": kv if kv is not None else -1, "s": status},
                      "geometry": {"type": "LineString", "coordinates": rnd(pts, 4)}})


def compact_lines(feats):
    """Lines as parallel arrays; coordinates are 1e-4 degree integers, delta encoded."""
    kv, st, cs = [], [], []
    for f in feats:
        kv.append(f["properties"]["kv"])
        st.append(f["properties"]["s"][0])
        flat, px, py = [], 0, 0
        for x, y in f["geometry"]["coordinates"]:
            ix, iy = round(x * 1e4), round(y * 1e4)
            flat += [ix - px, iy - py]
            px, py = ix, iy
        cs.append(flat)
    return {"kv": kv, "s": "".join(st), "c": cs}


(OUT / "lines.json").write_text(json.dumps(compact_lines(lines), separators=(",", ":")))
print(f"lines.json: {len(lines)} lines, {(OUT / 'lines.json').stat().st_size / 1e6:.2f} MB")

# ---------- substations, estimated from line endpoints ----------
# HIFLD lines run from one substation (or tap) to another, so line ends that
# meet within ~400 m mark a substation. Each cluster keeps the highest and
# lowest voltage of the lines that meet there, like HIFLD's MAX_VOLT/MIN_VOLT.
R = 0.004
ends = []
for f in lines:
    c = f["geometry"]["coordinates"]
    kv = f["properties"]["kv"]
    if f["properties"]["s"] == "off":
        continue
    ends.append((c[0][0], c[0][1], kv))
    ends.append((c[-1][0], c[-1][1], kv))
parent = list(range(len(ends)))


def find(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


grid = collections.defaultdict(list)
for i, (x, y, _) in enumerate(ends):
    grid[(int(x // R), int(y // R))].append(i)
for i, (x, y, _) in enumerate(ends):
    gx, gy = int(x // R), int(y // R)
    kx = math.cos(math.radians(y))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for j in grid.get((gx + dx, gy + dy), ()):
                if j > i and math.hypot((ends[j][0] - x) * kx, ends[j][1] - y) <= R:
                    parent[find(i)] = find(j)
clusters = collections.defaultdict(list)
for i in range(len(ends)):
    clusters[find(i)].append(ends[i])
subs = []
for n, members in enumerate(clusters.values()):
    x = sum(m[0] for m in members) / len(members)
    y = sum(m[1] for m in members) / len(members)
    st = state_of(x, y)
    if not st:
        continue
    kvs = [m[2] for m in members if m[2] and m[2] > 0]
    subs.append({"type": "Feature", "properties": {"id": n, "kv": max(kvs) if kvs else -1, "minKv": min(kvs) if kvs else -1,
                                                   "n": len(members), "state": st},
                 "geometry": {"type": "Point", "coordinates": [round(x, 4), round(y, 4)]}})
states_list = sorted(set(COVERED.values()))
compact = {"states": states_list, "xy": [], "kv": [], "minKv": [], "n": [], "st": []}
for f in subs:
    x, y = f["geometry"]["coordinates"]
    compact["xy"] += [round(x * 1e4), round(y * 1e4)]
    for k in ("kv", "minKv", "n"):
        compact[k].append(f["properties"][k])
    compact["st"].append(states_list.index(f["properties"]["state"]))
(OUT / "substations.json").write_text(json.dumps(compact, separators=(",", ":")))
print(f"substations.json: {len(subs)} points, {(OUT / 'substations.json').stat().st_size / 1e6:.2f} MB")

# ---------- power plants ----------
plants = []
FUEL = {"Gas": "Gas", "Solar": "Solar", "Wind": "Wind", "Hydro": "Hydro", "Nuclear": "Nuclear", "Coal": "Coal",
        "Oil": "Oil", "Storage": "Storage", "Biomass": "Biomass", "Waste": "Biomass", "Geothermal": "Geothermal"}
for r in csv.DictReader(open(RAW / "gppd.csv", encoding="utf-8")):
    if r["country"] != "USA":
        continue
    lon, lat = float(r["longitude"]), float(r["latitude"])
    st = state_of(lon, lat)
    if not st:
        continue
    gen = r.get("generation_gwh_2019") or r.get("generation_gwh_2018") or ""
    plants.append({"type": "Feature", "properties": {
        "name": r["name"], "mw": round(float(r["capacity_mw"]), 1), "fuel": FUEL.get(r["primary_fuel"], "Other"),
        "year": int(float(r["commissioning_year"])) if r["commissioning_year"] else None,
        "owner": r["owner"] or None, "gen": round(float(gen)) if gen else None, "state": st},
        "geometry": {"type": "Point", "coordinates": [round(lon, 4), round(lat, 4)]}})
plants.sort(key=lambda f: -f["properties"]["mw"])
write("plants.json", plants)

# ---------- search list ----------
places = []
for f in json.load(open(RAW / "ne_places.geojson"))["features"]:
    p = f["properties"]
    if p["adm0_a3"] != "USA" or not NAME_TO_ABBR.get(p["adm1name"]):
        continue
    places.append({"name": p["name"], "kind": "city", "state": NAME_TO_ABBR[p["adm1name"]], "lon": round(p["longitude"], 4),
                   "lat": round(p["latitude"], 4), "pop": int(p["pop_max"] or 0)})
places.sort(key=lambda x: -x["pop"])
places += sorted(county_centroids, key=lambda x: (x["state"], x["name"]))
(OUT / "places.json").write_text(json.dumps(places, separators=(",", ":")))
print("places.json:", len(places))

meta = {"built": __import__("datetime").date.today().isoformat(), "states": sorted(COVERED.values()),
        "counts": {"lines": len(lines), "substations": len(subs), "plants": len(plants)}}
(OUT / "meta.json").write_text(json.dumps(meta, indent=1))
print(meta)
