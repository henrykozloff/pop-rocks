"""Builds public/data/plants.json from EIA-860M, the monthly US generator list.

Usage (from the repo root):
  python3 scripts/data/fetch.py eia860m     # downloads the newest month from eia.gov
  python3 scripts/build_plants.py

EIA lists every generator of 1 MW and up, one row per generator. This joins
them into one map dot per plant and fuel, so a solar farm with a battery shows
as a solar dot and a battery dot at the same spot, each with its own MW.

Operating plants come from the Operating sheet (in service, on standby, or out
of service but expected back). Planned plants come from the Planned sheet and
carry their planned online month and how far along they are.
"""
import csv, json, re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "public" / "data"

# Lower 48 plus DC, the area the map covers.
COVERED = set(
    "AL AZ AR CA CO CT DE DC FL GA ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM "
    "NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()
)

# EIA energy source codes, grouped into the fuels the app knows.
FUEL = {
    "NG": "Gas", "OG": "Gas", "BFG": "Gas", "PG": "Gas",
    "BIT": "Coal", "SUB": "Coal", "LIG": "Coal", "ANT": "Coal", "RC": "Coal", "WC": "Coal", "SC": "Coal", "SGC": "Coal",
    "DFO": "Oil", "RFO": "Oil", "JF": "Oil", "KER": "Oil", "WO": "Oil", "PC": "Oil", "SGP": "Oil",
    "NUC": "Nuclear", "WAT": "Hydro", "GEO": "Geothermal",
    "SUN": "Solar", "WND": "Wind", "MWH": "Storage",
    "AB": "Biomass", "BLQ": "Biomass", "LFG": "Biomass", "MSB": "Biomass", "MSN": "Biomass", "MSW": "Biomass",
    "OBG": "Biomass", "OBL": "Biomass", "OBS": "Biomass", "SLW": "Biomass", "TDF": "Biomass", "WDL": "Biomass",
    "WDS": "Biomass",
}

# Operating sheet statuses to keep. OS (out of service, not expected back soon) is left out.
OPERATING = ("(OP)", "(SB)", "(OA)")

# Planned sheet statuses, from furthest along to least.
STAGE = {
    "(TS)": "built, not yet running",
    "(V)": "under construction",
    "(U)": "under construction",
    "(T)": "approved",
    "(L)": "seeking approval",
    "(P)": "proposed",
    "(OT)": "proposed",
}

MONTHS = "January February March April May June July August September October November December".split()


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def status_code(s):
    m = re.match(r"\s*(\([A-Z]+\))", s or "")
    return m.group(1) if m else ""


def read(name):
    path = CLEAN / name
    if not path.exists():
        raise SystemExit(f"Missing {path.relative_to(ROOT)}. Run: python3 scripts/data/fetch.py eia860m")
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def build(rows, planned):
    """Sums generators into one record per plant and fuel."""
    groups = {}
    for r in rows:
        pid, mw = num(r["Plant ID"]), num(r["Nameplate Capacity (MW)"])
        lat, lon = num(r["Latitude"]), num(r["Longitude"])
        st = (r["Plant State"] or "").strip()
        if pid is None or not mw or mw <= 0 or lat is None or lon is None or st not in COVERED:
            continue
        code = status_code(r["Status"])
        if planned and code not in STAGE:
            continue
        if not planned and code not in OPERATING:
            continue
        fuel = FUEL.get((r["Energy Source Code"] or "").strip(), "Other")
        key = (int(pid), fuel)
        g = groups.setdefault(key, {"id": int(pid), "name": r["Plant Name"].strip(), "fuel": fuel, "mw": 0.0, "mwh": 0.0,
                                    "state": st, "operator": (r["Entity Name"] or "").strip() or None,
                                    "lon": lon, "lat": lat, "dates": [], "stages": []})
        g["mw"] += mw
        g["mwh"] += num(r.get("Nameplate Energy Capacity (MWh)") or "") or 0
        y = num(r["Planned Operation Year" if planned else "Operating Year"] or "")
        m = num(r["Planned Operation Month" if planned else "Operating Month"] or "")
        if y:
            g["dates"].append((int(y), int(m or 1)))
        if planned:
            g["stages"].append(list(STAGE).index(code))

    feats = []
    for g in groups.values():
        p = {"id": g["id"], "name": g["name"], "mw": round(g["mw"], 1), "fuel": g["fuel"], "state": g["state"],
             "operator": g["operator"]}
        first = min(g["dates"]) if g["dates"] else None
        p["year"] = first[0] if first else None
        if g["fuel"] == "Storage" and g["mwh"] > 0:
            p["mwh"] = round(g["mwh"], 1)
        if planned:
            # The first unit's online month, and the stage of the unit furthest along.
            p["plan"] = f"{first[0]}-{first[1]:02d}" if first else None
            p["stage"] = STAGE[list(STAGE)[min(g["stages"])]]
        feats.append({"type": "Feature", "properties": p,
                      "geometry": {"type": "Point", "coordinates": [round(g["lon"], 4), round(g["lat"], 4)]}})
    return feats


def as_of():
    """The data month, from the workbook name fetch.py saved (for example october_generator2026.xlsx)."""
    found = []
    for f in (ROOT / "data" / "raw" / "eia860m").glob("*_generator20*.xlsx"):
        m = re.match(r"([a-z]+)_generator(\d{4})", f.name)
        if m and m.group(1).capitalize() in MONTHS:
            found.append((int(m.group(2)), MONTHS.index(m.group(1).capitalize())))
    if not found:
        return None
    year, month = max(found)
    return f"{MONTHS[month]} {year}"


def main():
    operating = build(read("eia860m_operating.csv"), planned=False)
    planned = build(read("eia860m_planned.csv"), planned=True)
    feats = sorted(operating, key=lambda f: -f["properties"]["mw"]) + sorted(planned, key=lambda f: -f["properties"]["mw"])
    (OUT / "plants.json").write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))

    plants = len({f["properties"]["id"] for f in operating})
    gw = lambda fs, fuel=None: sum(f["properties"]["mw"] for f in fs if fuel in (None, f["properties"]["fuel"])) / 1000
    print(f"plants.json: {plants} operating plants ({len(operating)} plant and fuel dots, {gw(operating):.0f} GW), "
          f"{len(planned)} planned ({gw(planned):.0f} GW), {(OUT / 'plants.json').stat().st_size / 1e6:.2f} MB")
    for fuel in ("Solar", "Storage", "Wind", "Gas"):
        print(f"  {fuel}: {gw(operating, fuel):.1f} GW operating, {gw(planned, fuel):.1f} GW planned")

    meta_path = OUT / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {"counts": {}}
    meta["counts"]["plants"] = plants
    meta["counts"]["plannedPlants"] = len({f["properties"]["id"] for f in planned})
    meta["plantsAsOf"] = as_of()
    meta["plantsBuilt"] = date.today().isoformat()
    meta_path.write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
