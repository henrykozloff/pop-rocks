"""Builds data/app/utilities.json: which utility serves each place, and what industry pays it.

Inputs (from `python3 scripts/data/fetch.py territories eia861`):
  data/raw/territories/retail_service_territories.geojson   HIFLD retail service territories (via PNNL)
  data/raw/eia861/<year>/Sales_Ult_Cust_<year>.xlsx          EIA-861 sales to ultimate customers
  data/raw/eia861/<year>/Service_Territory_<year>.xlsx       the counties each utility sells power in

Industrial price is industrial revenue divided by industrial MWh, in cents per kWh, for the
utility in that state. In states with retail choice (Texas, New York, Pennsylvania and others)
the wires utility only bills delivery, so its own price leaves out energy. There the price shown
is the state's average industrial price across all sellers, and the file says so.

Only utilities a building can call are kept. `sells` leaves out the ones that sell to other utilities, and
`elsewhere` the city outlines that carry another city's number. The outlines are from 2022 and spill over state lines,
so `trim` holds them against EIA's list of where each one sold power this year.

Writes data/clean/eia861_industrial_price.csv too (small, kept in git).

Usage (from the repo root):
  python3 scripts/build_utilities.py
Then run build_service_areas.py and build_serving.py, whose files point into this one by number.
"""

import csv, json
from collections import defaultdict
from pathlib import Path

import pandas as pd
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "app" / "utilities.json"
STATES = ROOT / "data" / "app" / "states.json"
CLEAN = ROOT / "data" / "clean" / "eia861_industrial_price.csv"
LOWER48 = set(
    "AL AZ AR CA CO CT DE DC FL GA ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM "
    "NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()
)
TYPES = {
    "INVESTOR OWNED": "Investor owned",
    "MUNICIPAL": "City owned",
    "COOPERATIVE": "Co-op",
    "POLITICAL SUBDIVISION": "Public power district",
    "STATE": "State owned",
    "FEDERAL": "Federal",
    "MUNICIPAL MKTG AUTHORITY": "City owned",
    "NOT AVAILABLE": "",
    "WHOLESALE POWER MARKETER": "Marketer",
    "RETAIL ENERGY MARKETER": "Marketer",
    "TRANSMISSION": "Transmission",
}
NEVER = {"FEDERAL", "WHOLESALE POWER MARKETER", "RETAIL ENERGY MARKETER", "COMMUNITY CHOICE AGGREGATOR"}
# Holes: counties where EIA-861 lists these utilities, and no outline of theirs comes near. Joplin and Benton Harbor were
# left to the co-ops around them, and Sheboygan to the next town's own utility
HOLES = [
    # Liberty, which was Empire District
    (5860, "MO", "Barry, Barton, Cedar, Christian, Dade, Dallas, Greene, Hickory, Jasper, Lawrence, McDonald"),
    (5860, "MO", "Newton, Polk, Taney"),
    (9324, "MI", "Allegan, Berrien, Cass, Kalamazoo, St. Joseph, Van Buren"),  # Indiana Michigan Power
    (20856, "WI", "Crawford, Grant, Sheboygan"),  # Alliant
]
# Outlines that a utility's own page contradicts: (utility, county, whether it is the one there)
REDRAWN = [
    # Puget Sound Energy lists both counties as "natural gas": https://www.pse.com/Customer-Service/pse-locations
    (15500, "Snohomish|WA", False),
    (15500, "Lewis|WA", False),
    # "including all of Snohomish County": https://www.economicalliancesc.org/site-selectors/infrastructure/utilities
    (17470, "Snohomish|WA", True),
    # Salem is its territory, with parts left to the city's co-op: https://portlandgeneral.com/about/info/service-area
    (15248, "Marion|OR", True),
    *((uid, f"{county}|{state}", True) for uid, state, counties in HOLES for county in counties.split(", ")),
]
MBTA = 49848  # Boston's transit agency, which powers its own trains
# The city sold its wires in December 2018:
# https://newsroom.fpl.com/2018-06-05-FPL-receives-final-approval-to-purchase-the-City-of-Vero-Beach-electric-system-and-welcome-35-000-new-customers-this-fall
VERO_BEACH = 19804


# Utilities that joined another one since the outlines were drawn, and the number EIA lists them under now. Pennsylvania's
# four FirstEnergy companies still go by their old names
JOINED = {
    12390: 66101,  # Met-Ed
    14711: 66101,  # Penelec
    14716: 66101,  # Penn Power
    20387: 66101,  # West Penn Power
    7801: 6452,  # Gulf Power is Florida Power & Light
    20455: 54913,  # Western Massachusetts Electric is Eversource
    55936: 11241,  # Entergy Gulf States is Entergy Louisiana
}
MPD = {11693, 14557}  # Marlboro and Pee Dee, which became one co-op
FOUR_RIVERS = {11334, 15621}  # Lyon-Coffey and Radiant, inside the outline of the co-op they became


def sells(p):
    """Whether a building can be its customer. Some co-ops and agencies sell only to other utilities, and some to one
    big plant."""
    n = lambda k: float(p.get(k) or 0)  # below zero is how the file says "not known"
    if p["type"] in NEVER or str(p["id"]) in (str(MBTA), str(VERO_BEACH)) or 0 < n("customers") <= 3:
        return False
    if p["type"] == "INVESTOR OWNED" and n("retail_mwh") < 0:
        return True  # a Texas wires company feeds the building, and somebody else bills it
    return n("customers") >= 50 or n("wsale_mwh") <= max(n("retail_mwh"), 0)


def elsewhere(p, outline, states):
    """A city's utility drawn wholly in another state has the wrong number on it. Truth or Consequences, New Mexico,
    was drawn in Springfield, Oregon."""
    return p["type"] == "MUNICIPAL" and outline.intersection(states[p["state"]]).area < 0.01 * outline.area


def redraw(features):
    """Puts the outlines in REDRAWN right."""
    found = json.loads((OUT.parent / "counties.json").read_text())["features"]
    counties = {f"{c['properties']['name']}|{c['properties']['state']}": shape(c["geometry"]).buffer(0) for c in found}
    for uid, county, there in REDRAWN:
        for f in (f for f in features if f["properties"]["id"] == uid):
            g, c = shape(f["geometry"]).buffer(0), counties[county]
            g = g.union(c) if there else g.difference(c.buffer(0.005))  # the two maps differ a little at the border
            f["geometry"] = json.loads(json.dumps(mapping(g)), parse_float=lambda x: round(float(x), 3))
            f["properties"]["area"] = round(g.area, 5)


def selling():
    """The states each utility sells power in, by its number."""
    path = max((RAW / "eia861").glob("*/Service_Territory_*.xlsx"))
    df, found = pd.read_excel(path, sheet_name=0, dtype=str), defaultdict(set)
    for uid, state in zip(df["Utility Number"], df["State"]):
        found[int(uid)].add(state)
    return found


def trim(features, states):
    """Cuts each outline off where its utility sells nothing. PSE&G was drawn into Pennsylvania and Con Edison into New
    Jersey. A city utility that EIA no longer lists is gone, like Murfreesboro's, which joined a co-op in 2020."""
    listed, near, out = selling(), {s: g.buffer(0.01) for s, g in states.items()}, []
    for f in features:
        p = f["properties"]
        if p["id"] in FOUR_RIVERS:
            continue
        if p["id"] in MPD:
            p |= {"id": 66073, "name": "MPD Electric Cooperative", "holding": "MPD Electric Cooperative"}
        there = listed.get(JOINED.get(p["id"], p["id"]))
        if not there and p["type"] == "City owned":
            print(f"left out {p['name']}, not in EIA-861 any more")
            continue
        g = shape(f["geometry"]).buffer(0)
        outside = [s for s in near if there and s not in there and near[s].intersects(g)]
        cut = g.intersection(unary_union([near[s] for s in there if s in near])) if outside else g
        if cut.is_empty:
            print(f"left out {p['name']}, drawn where it sells nothing")
            continue
        if cut.area < 0.999 * g.area:
            f["geometry"] = json.loads(json.dumps(mapping(cut)), parse_float=lambda x: round(float(x), 3))
            p["area"] = round(cut.area, 5)
        p["states"] = sorted(there or {p["state"]})
        out.append(f)
    return out


def eia861():
    years = sorted(f for f in (RAW / "eia861").glob("*/Sales_Ult_Cust_*.xlsx") if "_CS_" not in f.name)
    if not years:
        raise SystemExit("Missing EIA-861. Run: python3 scripts/data/fetch.py eia861")
    path = years[-1]
    year = path.parent.name
    df = pd.read_excel(path, sheet_name="States", header=2, dtype=str)
    # Columns repeat (Revenues, Sales, Customers per class); the industrial block is the third.
    cols = list(df.columns)
    ind = [i for i, c in enumerate(cols) if str(c).startswith("Thousand Dollars")][2]
    df = df.rename(
        columns={
            cols[1]: "uid",
            cols[2]: "name",
            cols[4]: "service",
            cols[6]: "state",
            cols[ind]: "ind_rev",
            cols[ind + 1]: "ind_mwh",
        }
    )
    df = df[df["uid"].str.fullmatch(r"\d+", na=False)]
    for c in ("ind_rev", "ind_mwh"):
        df[c] = pd.to_numeric(df[c].str.replace(",", ""), errors="coerce").fillna(0)
    # State averages: revenue from everyone who bills industry (bundled, energy only and delivery
    # only), over MWh counted once (delivery companies report the same MWh as the energy seller).
    rev = df.groupby("state")["ind_rev"].sum()
    mwh = df[df.service != "Delivery"].groupby("state")["ind_mwh"].sum()
    state_price = (rev * 100 / mwh.where(mwh > 0)).round(2).dropna().to_dict()
    bundled = df[df.service == "Bundled"].groupby(["uid", "state"])[["ind_rev", "ind_mwh"]].sum()
    price = {}
    for (uid, st), r in bundled.iterrows():
        if r.ind_mwh >= 1000:  # a few MWh of industrial sales is too thin to price
            price[(int(uid), st)] = round(r.ind_rev * 100 / r.ind_mwh, 2)
    delivery_only = set()
    for (uid, st), g in df.groupby(["uid", "state"]):
        if set(g.service) <= {"Delivery"}:
            delivery_only.add((int(uid), st))
    with open(CLEAN, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["utility_id", "state", "industrial_cents_per_kwh", "basis", "year"])
        for (uid, st), p in sorted(price.items()):
            w.writerow([uid, st, p, "utility bundled", year])
        for st, p in sorted(state_price.items()):
            w.writerow(["", st, p, "state average", year])
    print(f"EIA-861 {year}: {len(price)} utility prices, {len(state_price)} state averages")
    return year, price, state_price, delivery_only


def main():
    year, price, state_price, delivery_only = eia861()
    src = RAW / "territories" / "retail_service_territories.geojson"
    if not src.exists():
        raise SystemExit("Missing territories. Run: python3 scripts/data/fetch.py territories")
    feats = json.loads(src.read_text())["features"]
    shapes = [(s["properties"]["abbr"], s["geometry"]) for s in json.loads(STATES.read_text())["features"]]
    states = {abbr: shape(g).buffer(0) for abbr, g in shapes}
    out, basis_count = [], defaultdict(int)
    for f in feats:
        p = {k.lower(): v for k, v in f["properties"].items()}
        st = (p.get("state") or "").strip()
        if st not in LOWER48 or not f.get("geometry"):
            continue
        g = shape(f["geometry"])
        if g.is_empty or not sells(p):
            continue
        if elsewhere(p, g.buffer(0), states):
            print(f"left out {p['name']}, drawn outside {st}")
            continue
        g = g.simplify(0.003, preserve_topology=True)
        uid = int(p["id"]) if str(p.get("id") or "").isdigit() else None
        cents, basis = None, None
        if uid is not None and (uid, st) in price and (uid, st) not in delivery_only:
            cents, basis = price[(uid, st)], "u"
        elif st in state_price:
            cents, basis = state_price[st], "s"
        basis_count[basis] += 1
        props = {
            "id": uid,
            "name": (p.get("name") or "").strip().title().replace("Llc", "LLC").replace(" Co ", " Co. "),
            "type": TYPES.get((p.get("type") or "").strip().upper(), (p.get("type") or "").title()),
            "state": st,
            "holding": (p.get("holding_co") or "").strip().title() or None,
            "cents": cents,
            "basis": basis,
            "area": round(g.area, 5),
        }
        geom = json.loads(json.dumps(mapping(g)), parse_float=lambda x: round(float(x), 3))
        out.append({"type": "Feature", "properties": props, "geometry": geom})
    redraw(out)
    out = trim(out, states)
    meta = {"source": f"HIFLD retail service territories (via PNNL) and EIA-861 {year}", "priceYear": year}
    OUT.write_text(json.dumps({"type": "FeatureCollection", "meta": meta, "features": out}, separators=(",", ":")))
    print(f"utilities.json: {len(out)} territories, {OUT.stat().st_size / 1e6:.1f} MB, price basis {dict(basis_count)}")


if __name__ == "__main__":
    main()
