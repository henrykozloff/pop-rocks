"""Downloads the public data Pop Rocks needs for national coverage.

Every source comes from its publisher's own site. See data/MANIFEST.md for
what each one is, how big it is and what it covers.

Usage (from the repo root):
  python3 -m pip install -r scripts/data/requirements.txt
  python3 scripts/data/fetch.py --list           # show every source
  python3 scripts/data/fetch.py all              # fetch everything
  python3 scripts/data/fetch.py eia860m lbnl     # fetch some of them

Files land in data/raw/<source>/ (ignored by git). Small cleaned CSVs that
the app can use go to data/clean/ (kept in git when under about 20 MB).
A run is safe to repeat: finished downloads are skipped unless --force.
"""

import argparse, csv, gzip, io, json, sys, time, urllib.parse, urllib.request, zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
UA = {"User-Agent": "pop-rocks-data/1.0 (open source site map)"}
FORCE = False

# Lower 48 plus DC, as two letter codes, for state by state queries.
STATES = (
    "AL AZ AR CA CO CT DE DC FL GA ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM "
    "NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY"
).split()


# ---------- helpers ----------


def get(url, dest=None, data=None, tries=4):
    """Fetches a URL into a file (or returns bytes) with simple retries."""
    if dest and dest.exists() and dest.stat().st_size > 0 and not FORCE:
        print(f"  have {dest.relative_to(ROOT)}")
        return dest
    for i in range(tries):
        try:
            # EIA turns away names it doesn't know, and answers Python's own
            req = urllib.request.Request(url, data=data, headers={} if "://www.eia.gov/" in url else UA)
            with urllib.request.urlopen(req, timeout=300) as r:
                body = r.read()
                # Some ArcGIS servers (NOAA) gzip their answers even when not asked to.
                if r.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
            # Some sites (EIA) answer a missing file with their home page instead of a 404.
            if dest and dest.suffix in (".zip", ".xlsx") and not body.startswith(b"PK"):
                raise SystemExit(f"Not a {dest.suffix} file (the site sent a web page): {url}")
            if dest:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(body)
                print(f"  got {dest.relative_to(ROOT)} ({len(body) / 1e6:.1f} MB)")
                return dest
            return body
        except Exception as e:  # network hiccups, rate limits
            if getattr(e, "code", None) == 404:
                raise SystemExit(f"Not found: {url}")
            wait = 5 * (i + 1)
            print(f"  {type(e).__name__}: {e} (try {i + 1}/{tries}, waiting {wait}s)")
            time.sleep(wait)
    raise SystemExit(f"Could not fetch {url}")


def arcgis_layer(base, dest, where="1=1", out_fields="*", page=1000, extra=None):
    """Pages through an ArcGIS FeatureServer or MapServer layer into one GeoJSON file."""
    if dest.exists() and not FORCE:
        print(f"  have {dest.relative_to(ROOT)}")
        return dest
    feats, offset = [], 0
    while True:
        q = {
            "where": where,
            "outFields": out_fields,
            "outSR": "4326",
            "f": "geojson",
            "resultOffset": offset,
            "resultRecordCount": page,
            "returnGeometry": "true",
        }
        q.update(extra or {})
        body = get(f"{base}/query?" + urllib.parse.urlencode(q))
        fc = json.loads(body)
        if "error" in fc:
            raise SystemExit(f"ArcGIS error from {base}: {fc['error']}")
        got = fc.get("features", [])
        feats += got
        print(f"  {base.split('/rest/services/')[-1]}: {len(feats)} features")
        if (
            len(got) < page
            and not fc.get("exceededTransferLimit")
            and not fc.get("properties", {}).get("exceededTransferLimit")
        ):
            break
        if not got:
            break
        offset += len(got)
        time.sleep(0.3)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    print(f"  wrote {dest.relative_to(ROOT)} ({len(feats)} features)")
    return dest


def excel_sheet_to_csv(xlsx, sheet, dest, header_hint):
    """Writes one sheet of an EIA style workbook to CSV, finding the real header row."""
    import pandas as pd

    raw = pd.read_excel(xlsx, sheet_name=sheet, header=None, dtype=str)
    hdr = next(i for i in range(min(10, len(raw))) if header_hint in raw.iloc[i].astype(str).tolist())
    df = pd.read_excel(xlsx, sheet_name=sheet, header=hdr, dtype=str)
    df = df.dropna(how="all")
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(dest, index=False)
    print(f"  wrote {dest.relative_to(ROOT)} ({len(df)} rows)")


# ---------- sources ----------


def eia860m():
    """EIA-860M: every US generator 1 MW and up, operating and planned, with lat/lon. Monthly."""
    d = RAW / "eia860m"
    # EIA posts each month about two months late. The newest file sits in xls/, older ones in
    # archive/xls/. Try the last six months, newest first.
    months = "january february march april may june july august september october november december".split()
    today = date.today()
    x = None
    for back in range(1, 7):
        y, m = divmod(today.year * 12 + today.month - 1 - back, 12)
        name = f"{months[m]}_generator{y}.xlsx"
        for folder in ("xls", "archive/xls"):
            try:
                x = get(f"https://www.eia.gov/electricity/data/eia860m/{folder}/{name}", d / name, tries=2)
                break
            except SystemExit:
                continue
        if x:
            break
    if not x:
        raise SystemExit("No EIA-860M file found. Check https://www.eia.gov/electricity/data/eia860m/")
    for sheet, out in [
        ("Operating", "eia860m_operating.csv"),
        ("Planned", "eia860m_planned.csv"),
        ("Retired", "eia860m_retired.csv"),
    ]:
        excel_sheet_to_csv(x, sheet, CLEAN / out, "Entity ID")


def eia860():
    """EIA-860 annual 2025: plant file (lat/lon, utility, balancing authority) and generator detail."""
    z = get("https://www.eia.gov/electricity/data/eia860/xls/eia8602025.zip", RAW / "eia860" / "eia8602025.zip")
    with zipfile.ZipFile(z) as zf:
        zf.extractall(RAW / "eia860" / "2025")
    plant = next((RAW / "eia860" / "2025").glob("2___Plant*.xlsx"))
    excel_sheet_to_csv(plant, 0, CLEAN / "eia860_plants_2025.csv", "Plant Code")


def eia861():
    """EIA-861 annual: sales, customers and revenue by utility and class, incl. industrial rates."""
    d = RAW / "eia861"
    # The newest final year sits in zip/. Once a newer year comes out, EIA moves the old one to archive/zip/.
    for year in (2025, 2024, 2023):
        for folder in ("zip", "archive/zip"):
            try:
                z = get(
                    f"https://www.eia.gov/electricity/data/eia861/{folder}/f861{year}.zip",
                    d / f"f861{year}.zip",
                    tries=2,
                )
                with zipfile.ZipFile(z) as zf:
                    zf.extractall(d / str(year))
                print(
                    f"  EIA-861 {year} unpacked. Sales_Ult_Cust_{year}.xlsx has industrial MWh and revenue per utility."
                )
                return
            except (SystemExit, zipfile.BadZipFile):
                continue
    raise SystemExit("No EIA-861 zip found. Check https://www.eia.gov/electricity/data/eia861/")


def lbnl():
    """LBNL 'Queued Up': every project in every US interconnection queue through 2025."""
    x = get(
        "https://eta-publications.lbl.gov/sites/default/files/2026-05/lbnl_ix_queue_data_file_thru2025.xlsx",
        RAW / "lbnl" / "lbnl_ix_queue_data_file_thru2025.xlsx",
    )
    import pandas as pd

    sheets = pd.ExcelFile(x).sheet_names
    print(f"  sheets: {sheets[:6]}{' ...' if len(sheets) > 6 else ''}")
    # The full list sits on "03. Complete Queue Data"; other sheets are summaries.
    main = next(
        (s for s in sheets if "complete queue" in s.lower()),
        next((s for s in sheets if "data" in s.lower() and "code" not in s.lower()), sheets[0]),
    )
    raw = pd.read_excel(x, sheet_name=main, header=None, dtype=str)
    hdr = next(i for i in range(min(10, len(raw))) if any("q_id" in str(v).lower() for v in raw.iloc[i]))
    df = pd.read_excel(x, sheet_name=main, header=hdr, dtype=str).dropna(how="all")
    CLEAN.mkdir(parents=True, exist_ok=True)
    df.to_csv(CLEAN / "lbnl_queue_thru2025.csv", index=False)
    print(f"  wrote data/clean/lbnl_queue_thru2025.csv ({len(df)} rows)")


def queues():
    """Live interconnection queues from each ISO's own site, via the open source gridstatus library. They stay out of git,
    since not every ISO lets anyone pass its list on."""
    import gridstatus

    for cls in ["CAISO", "Ercot", "PJM", "MISO", "SPP", "NYISO", "ISONE"]:
        out = RAW / "queues" / f"{cls.lower()}.csv"
        if out.exists() and not FORCE:
            print(f"  have {out.relative_to(ROOT)}")
            continue
        try:
            df = getattr(gridstatus, cls)().get_interconnection_queue()
            out.parent.mkdir(parents=True, exist_ok=True)
            df.to_csv(out, index=False)
            print(f"  wrote {out.relative_to(ROOT)} ({len(df)} rows)")
        except Exception as e:
            print(f"  {cls} queue failed: {type(e).__name__}: {e}")


HIFLD = "https://maps.nccs.nasa.gov/mapping/rest/services/hifld_open/energy/FeatureServer"


def hifld():
    """HIFLD Open energy layers, served by NASA since DHS retired the HIFLD Open site in 2025."""
    # NASA's server only answers over IPv6 (no IPv4 address as of December 2026), so on most
    # home and office networks it can't be reached. Service territories have their own source below.
    try:
        get(HIFLD + "?f=json", tries=1)
    except SystemExit:
        raise SystemExit("maps.nccs.nasa.gov did not answer (it is IPv6 only). Use 'territories' for service areas.")
    for layer, name in [
        (21, "transmission_lines"),
        (26, "retail_service_territories"),
        (2, "power_plants"),
        (28, "iso_regions"),
        (25, "planning_areas"),
        (23, "control_areas"),
    ]:
        arcgis_layer(f"{HIFLD}/{layer}", RAW / "hifld" / f"{name}.geojson", page=2000)


def territories():
    """Electric retail service territories (which utility serves each place), HIFLD data as hosted by PNNL."""
    arcgis_layer(
        "https://eedgis.pnnl.gov/arcgis/rest/services/Hosted/Electric_Service_Territories/FeatureServer/0",
        RAW / "territories" / "retail_service_territories.geojson",
        page=500,
        extra={"geometryPrecision": 4, "maxAllowableOffset": 0.002},
    )


def service_areas():
    """Who serves where, from the 21 states that publish their own map of it (scripts/service_areas.json says where)."""
    for state, how in json.loads((ROOT / "scripts" / "service_areas.json").read_text()).items():
        for n, url in enumerate(how["layers"]):
            arcgis_layer(
                url,
                RAW / "service_areas" / f"{state}-{n}.geojson",
                where=how.get("where", "1=1"),
                page=100,
                extra={"geometryPrecision": 6, "maxAllowableOffset": 0.0003},
            )


def substations():
    """Substations: the last HIFLD substation file (2017), as published by NOAA's Marine Cadastre."""
    # The zip answered 404 in December 2026; osm_substations is the substation source the app uses.
    try:
        z = get(
            "https://marinecadastre.gov/downloads/data/mc/ElectricPowerSubstation.zip",
            RAW / "substations" / "ElectricPowerSubstation.zip",
        )
        with zipfile.ZipFile(z) as zf:
            zf.extractall(RAW / "substations" / "noaa_2017")
        print("  Unpacked. Read with geopandas (shapefile or geodatabase inside).")
    except (SystemExit, zipfile.BadZipFile) as e:
        # Same 2017 data, served by NOAA's Ocean Reports map service.
        print(f"  zip failed ({e}), trying NOAA's map service")
        svc = "https://imagery.coast.noaa.gov/arcgis/rest/services/OceanReports/ElectricPowerSubstations/MapServer"
        arcgis_layer(arcgis_find(svc, ["substation"]), RAW / "substations" / "noaa_2017.geojson", page=1000)


OVERPASS = "https://overpass-api.de/api/interpreter"


def overpass(query, dest):
    if dest.exists() and not FORCE:
        print(f"  have {dest.relative_to(ROOT)}")
        return
    body = get(OVERPASS, data=urllib.parse.urlencode({"data": query}).encode())
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(body)
    n = len(json.loads(body).get("elements", []))
    print(f"  wrote {dest.relative_to(ROOT)} ({n} elements)")
    time.sleep(10)  # be polite: Overpass is a shared free service


def osm_substations():
    """OpenStreetMap substations and their voltages, state by state (newer than HIFLD)."""
    for st in STATES:
        q = f"""[out:json][timeout:600];
area["ISO3166-2"="US-{st}"][admin_level=4]->.a;
(nwr["power"="substation"](area.a););
out center tags;"""
        overpass(q, RAW / "osm" / "substations" / f"{st}.json")


def osm_industrial():
    """OpenStreetMap industrial land, warehouses and factories, state by state."""
    for st in STATES:
        q = f"""[out:json][timeout:900];
area["ISO3166-2"="US-{st}"][admin_level=4]->.a;
(way["landuse"="industrial"](area.a); relation["landuse"="industrial"](area.a);
 way["building"~"^(warehouse|industrial)$"](area.a););
out center tags;"""
        overpass(q, RAW / "osm" / "industrial" / f"{st}.json")


def cbp():
    """Census County Business Patterns 2023: factories, warehouses and trucking by county."""
    # The Census API now wants a key, so this reads the county flat file Census posts instead.
    z = get("https://www2.census.gov/programs-surveys/cbp/datasets/2023/cbp23co.zip", RAW / "cbp" / "cbp23co.zip")
    codes = {
        "31----": ("31-33", "manufacturing"),
        "493///": ("493", "warehousing"),
        "484///": ("484", "trucking"),
        "4931//": ("4931", "general_warehousing"),
    }
    rows = []
    with zipfile.ZipFile(z) as zf:
        name = next(n for n in zf.namelist() if n.lower().endswith(".txt") or n.lower().endswith(".csv"))
        with zf.open(name) as fh:
            for r in csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1")):
                r = {k.lower(): v for k, v in r.items()}
                hit = codes.get(r["naics"])
                if not hit:
                    continue
                rows.append(
                    {
                        "fips": r["fipstate"].zfill(2) + r["fipscty"].zfill(3),
                        "naics": hit[0],
                        "sector": hit[1],
                        "establishments": r["est"],
                        "employees": r["emp"],
                        "payroll_k": r["ap"],
                    }
                )
    out = CLEAN / "cbp2023_industry_by_county.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"  wrote {out.relative_to(ROOT)} ({len(rows)} rows)")


def frs():
    """EPA Facility Registry: every regulated facility with NAICS and lat/lon (filter to factories)."""
    z = get("https://ordsext.epa.gov/FLA/www3/state_files/national_single.zip", RAW / "frs" / "national_single.zip")
    with zipfile.ZipFile(z) as zf:
        name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
        out = CLEAN / "frs_industrial_facilities.csv"
        kept = 0
        with zf.open(name) as fh, open(out, "w", newline="") as fo:
            r = csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1"))
            cols = [
                c
                for c in r.fieldnames
                if c.upper()
                in {
                    "REGISTRY_ID",
                    "PRIMARY_NAME",
                    "LOCATION_ADDRESS",
                    "CITY_NAME",
                    "STATE_CODE",
                    "POSTAL_CODE",
                    "LATITUDE83",
                    "LONGITUDE83",
                    "NAICS_CODES",
                    "NAICS_CODE_DESCRIPTIONS",
                    "SIC_CODES",
                }
            ]
            w = csv.DictWriter(fo, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            naics_col = next((c for c in r.fieldnames if c.upper() == "NAICS_CODES"), None)
            for row in r:
                codes = (row.get(naics_col) or "") if naics_col else ""
                if any(
                    c.strip()[:2] in {"31", "32", "33"} or c.strip()[:3] in {"493", "484"} for c in codes.split(",")
                ):
                    w.writerow(row)
                    kept += 1
    print(f"  wrote {out.relative_to(ROOT)} ({kept} manufacturing, warehouse and trucking sites)")


# Utility load capacity maps whose data is open through ArcGIS. Each value is the MW of new
# load a stretch of line can take, or enough to work it out (rating minus peak).
UTILITY_LAYERS = {
    "coned_nyc": (
        "https://services.arcgis.com/ciPnsNFi1JLWVjva/ArcGIS/rest/services/CECONY_EV_Storage_Prod/FeatureServer/0",
        "Con Edison (NYC, Westchester). Charging Capacity for 3 phase feeders. SC_SECTION is MW of new load.",
    ),
}


def utilities():
    """Utility load capacity maps that are open to download (see MANIFEST for the ones that are not)."""
    for key, (url, note) in UTILITY_LAYERS.items():
        print(f"  {key}: {note}")
        # Pop Rocks only needs the lines to within about 50 m, so ask for simplified ones
        arcgis_layer(
            url,
            RAW / "utilities" / f"{key}.geojson",
            page=2000,
            extra={"maxAllowableOffset": 0.0005, "geometryPrecision": 5},
        )


def ornl_catalog():
    """Lists every hosting and load capacity dataset in ORNL's Open Energy Hub (a DOE lab index)."""
    url = "https://openenergyhub.ornl.gov/api/explore/v2.1/catalog/datasets?" + urllib.parse.urlencode(
        {"where": 'search("capacity")', "limit": 100}
    )
    data = json.loads(get(url))
    out = CLEAN / "ornl_capacity_datasets.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["dataset_id", "title", "publisher", "modified", "page"])
        for d in data.get("results", []):
            m = (d.get("metas") or {}).get("default", {})
            w.writerow(
                [
                    d["dataset_id"],
                    m.get("title"),
                    m.get("publisher"),
                    m.get("modified"),
                    f"https://openenergyhub.ornl.gov/explore/dataset/{d['dataset_id']}/",
                ]
            )
    print(
        f"  wrote {out.relative_to(ROOT)} ({len(data.get('results', []))} datasets). Each page links to the utility's own map."
    )


# ---------- freight, water, brownfields, flood ----------
BTS = "https://services.arcgis.com/xOi1kZaI0eWDREZv/ArcGIS/rest/services"
EPA_AGOL = "https://services.arcgis.com/cJ9YHowT8TU7DUyn/ArcGIS/rest/services"


def market_boxes():
    """The ten markets with zoning and flood detail, as (id, [west, south, east, north])."""
    return [(m["id"], m["bounds"]) for m in json.loads((ROOT / "data" / "markets.json").read_text())]


def rail():
    """Every US rail line with its owner and trackage rights (BTS/FRA North American Rail Network, Oct 2026)."""
    arcgis_layer(
        f"{BTS}/NTAD_North_American_Rail_Network_Lines/FeatureServer/0", RAW / "rail" / "rail_lines.geojson", page=1000
    )  # US, Canada and Mexico, about 250,000 segments


def intermodal():
    """Rail to truck container and trailer terminals (BTS Intermodal Freight Facilities, TOFC/COFC)."""
    arcgis_layer(
        f"{BTS}/NTAD_Intermodal_Freight_Facilities_Rail_TOFC_COFC/FeatureServer/0",
        RAW / "rail" / "intermodal_terminals.geojson",
        page=1000,
    )


def water():
    """EPA community water system service areas, version 3 (Mar 2026), 44,000+ systems."""
    d = RAW / "water"
    try:
        z = get(
            "https://github.com/USEPA/ORD_SAB_Model/raw/refs/heads/main/Version_History/PWS_Boundaries_Latest.zip",
            d / "PWS_Boundaries_Latest.zip",
        )
        with zipfile.ZipFile(z) as zf:
            zf.extractall(d / "pws_boundaries")
        print("  Unpacked. One polygon per water system, with its PWSID and population served.")
    except (SystemExit, zipfile.BadZipFile) as e:
        print(f"  zip failed ({e}), paging EPA's service instead")
        arcgis_layer(
            arcgis_find(f"{EPA_AGOL}/Water_System_Boundaries/FeatureServer", ["boundar"]),
            d / "pws_boundaries.geojson",
            page=1000,
        )


def brownfields():
    """EPA brownfields: properties assessed or cleaned up with EPA grants (FRS ACRES, ~34,000 points)."""
    arcgis_layer(
        f"{EPA_AGOL}/FRS_INTERESTS_ACRES/FeatureServer/0",
        RAW / "brownfields" / "acres.geojson",
        page=2000,
        extra={"returnGeometry": "false"},
    )
    print("  LATITUDE83 and LONGITUDE83 hold the location.")


def flood():
    """FEMA 100 year flood zones (NFHL, SFHA only) clipped to each preset market box."""
    # FEMA's own NFHL service first (the publisher). NASA's HIFLD copy is IPv6 only, so it is
    # only a fallback for networks that can reach it.
    urls = [
        "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28",
        "https://maps.nccs.nasa.gov/mapping/rest/services/hifld_open/national_flood_hazard/FeatureServer/5",
    ]
    failed = []
    for key, (w, s_, e, n) in market_boxes():
        for url in urls:
            try:
                arcgis_layer(
                    url,
                    RAW / "flood" / f"{key}.geojson",
                    where="SFHA_TF='T'",
                    out_fields="FLD_ZONE,ZONE_SUBTY,STATIC_BFE,DFIRM_ID",
                    page=1000,
                    extra={
                        "geometry": f"{w},{s_},{e},{n}",
                        "geometryType": "esriGeometryEnvelope",
                        "inSR": "4326",
                        "spatialRel": "esriSpatialRelIntersects",
                        "maxAllowableOffset": "0.0002",
                    },
                )
                break
            except (SystemExit, Exception) as ex:
                print(f"  {key}: {url.split('/')[2]} failed ({ex})")
        else:
            failed.append(key)
    if failed:
        raise SystemExit(f"No flood zones for {', '.join(failed)}")


def gas():
    """Natural gas: interstate and intrastate pipelines (EIA via USDOT), gas utility territories, hubs, compressors."""
    d = RAW / "gas"
    arcgis_layer(
        "https://geo.dot.gov/server/rest/services/hosted/Natural_Gas_Pipelines_US_EIA/FeatureServer/0",
        d / "pipelines.geojson",
        page=2000,
    )
    for words, name in [
        (["gas", "service", "territor"], "gas_utility_territories"),
        (["gas", "compressor"], "compressor_stations"),
        (["gas", "market", "hub"], "market_hubs"),
    ]:
        arcgis_layer(arcgis_find(HIFLD, words), d / f"{name}.geojson", page=2000)


def ports():
    """Top 150 US ports by tonnage (USACE) and the Interstates and freeways of the National Highway System (FHWA via BTS)."""
    failed = []
    # NOAA's copy of the ports layer is gone (404, December 2026); USACE publishes it itself.
    try:
        arcgis_layer(
            "https://services7.arcgis.com/n1YM8pTrFmm7L4hs/ArcGIS/rest/services/Principal_Ports/FeatureServer/0",
            RAW / "ports" / "principal_ports.geojson",
            page=2000,
        )
    except SystemExit as e:
        failed.append(f"ports: {e}")
    # Only Interstates (FCLASS 1) and other freeways and expressways (2): the roads a truck
    # depot or warehouse wants to be near. The full NHS is about 492,000 segments.
    try:
        arcgis_layer(
            f"{BTS}/NTAD_National_Highway_System/FeatureServer/0",
            RAW / "highways" / "nhs_freeways.geojson",
            where="FCLASS IN (1,2)",
            out_fields="ROUTEID,SIGN1,SIGNT1,SIGNN1,LNAME,FCLASS,STFIPS,AADT,AADT_COM,AADT_SINGL",
            page=2000,
            extra={"maxAllowableOffset": "0.0003"},
        )
    except SystemExit as e:
        failed.append(f"highways: {e}")
    if failed:
        raise SystemExit("; ".join(failed))


def egrid():
    """What every US power plant made its electricity from in 2023, added up by region, and the regions' borders (EPA)."""
    d, site = RAW / "egrid", "https://www.epa.gov/system/files"
    get(f"{site}/documents/2025-06/egrid2023_data_rev2.xlsx", d / "egrid2023.xlsx")
    get(f"{site}/other-files/2025-01/egrid2023_subregions.zip", d / "subregions.zip")


def gazetteer():
    """Where the middle of every city, town and township is, and the outlines of the townships (US Census Bureau, 2024)."""
    site = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer"
    for kind in ("place", "cousubs"):
        name, d = f"2024_Gaz_{kind}_national", RAW / "towns"
        get(f"{site}/{name}.zip", d / f"{name}.zip")
        zipfile.ZipFile(d / f"{name}.zip").extractall(d)
    name = "cb_2024_us_cousub_500k"
    get(f"https://www2.census.gov/geo/tiger/GENZ2024/shp/{name}.zip", d / f"{name}.zip")


def rates():
    """Average residential, commercial and industrial power price per utility, with the zip codes each serves (NREL, 2024)."""
    for kind in ("iou", "non_iou"):
        get(f"https://data.openei.org/files/8563/{kind}_zipcodes_2024.csv", RAW / "rates" / f"{kind}_zipcodes_2024.csv")
    print("  ind_rate is the average industrial price in $/kWh for that utility (from EIA-861).")


def qcew():
    """BLS QCEW: jobs and average weekly wage by county for factories, warehouses, trucking and all private work."""
    industries = {"31_33": "manufacturing", "493": "warehousing", "484": "trucking", "10": "all"}
    year, q = date.today().year, None
    # Newest quarter first. BLS publishes about five months after a quarter ends.
    tries = [(y, qq) for y in (year, year - 1) for qq in (4, 3, 2, 1)]
    for y, qq in tries:
        try:
            get(
                f"https://data.bls.gov/cew/data/api/{y}/{qq}/industry/10.csv",
                RAW / "qcew" / f"{y}q{qq}_10.csv",
                tries=1,
            )
            year, q = y, qq
            break
        except SystemExit:
            continue
    if q is None:
        raise SystemExit(
            "No QCEW quarter found. Check https://www.bls.gov/cew/additional-resources/open-data/csv-data-slices.htm"
        )
    out = CLEAN / f"qcew_county_{year}q{q}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["county_fips", "industry", "jobs", "avg_weekly_wage", "location_quotient"])
        for code, name in industries.items():
            src = get(
                f"https://data.bls.gov/cew/data/api/{year}/{q}/industry/{code}.csv",
                RAW / "qcew" / f"{year}q{q}_{code}.csv",
            )
            for r in csv.DictReader(open(src, newline="")):
                # Private ownership, county level rows only (agglvl 7x).
                if r["own_code"] == "5" and r["agglvl_code"].startswith("7") and not r["area_fips"].endswith("999"):
                    # BLS hides counties with too few employers (disclosure code N): leave those blank, not 0.
                    hidden = r["disclosure_code"] == "N"
                    w.writerow(
                        [r["area_fips"], name]
                        + (["", "", ""] if hidden else [r["month3_emplvl"], r["avg_wkly_wage"], r["lq_month3_emplvl"]])
                    )
    # County names for the FIPS codes, from the same BLS site.
    get("https://data.bls.gov/cew/doc/titles/area/area_titles.csv", RAW / "qcew" / "area_titles.csv")
    print(f"  wrote {out.relative_to(ROOT)} for {year} Q{q}")


def parcels():
    """Industrial parcels: every New Jersey parcel in tax class 4B (industrial) and every Allegheny County parcel."""
    failed = []
    # Statewide class 4B is only about 16,000 parcels, and this layer times out when a box filter
    # and paging are combined, so take the whole state.
    try:
        arcgis_layer(
            "https://services2.arcgis.com/XVOqAjTOJ5P6ngMu/arcgis/rest/services/Parcels_Composite_NJ_WM/FeatureServer/0",
            RAW / "parcels" / "nj_industrial.geojson",
            where="PROP_CLASS='4B'",
            out_fields="PAMS_PIN,PROP_CLASS,COUNTY,MUN_NAME,PROP_LOC,CALC_ACRE,LAND_VAL,IMPRVT_VAL,BLDG_DESC,YR_CONSTR",
            page=2000,
        )
    except SystemExit as e:
        failed.append(f"New Jersey: {e}")
    # Allegheny County publishes on WPRDC. The assessments have no location, so WPRDC's parcel
    # centroids (one point per PIN) place them. The old datastore dump link was retired in 2023.
    wprdc = "https://data.wprdc.org/dataset"
    try:
        get(
            f"{wprdc}/2b3df818-601e-4f06-b150-643557229491/resource/9a1c60bd-f9f7-4aba-aeb7-af8c3aaa44e5/download/assessments.csv",
            RAW / "parcels" / "allegheny_assessments.csv",
        )
        get(
            f"{wprdc}/2536e5e2-253b-4c58-969d-687828bb94c6/resource/3fab7152-3f11-4788-8372-4c33f86ea813/download/parcel_centroids_2025_march.csv",
            RAW / "parcels" / "allegheny_parcel_centroids.csv",
        )
        print("  Allegheny: CLASSDESC INDUSTRIAL marks industrial parcels; PARID joins the centroids.")
    except SystemExit as e:
        failed.append(f"Allegheny: {e}")
    print("  Houston (HCAD) and other Texas counties (TxGIO) are manual downloads: see MANIFEST.")
    if failed:
        raise SystemExit("; ".join(failed))


def meters():
    """Metered electricity of real warehouses and factories: California, four cities, DOE plant visits, EIA's survey."""
    d = RAW / "meters"
    # California, buildings of 50,000 square feet and up. The state posts a new file each year, and an owner who skipped
    # the newest one is often in an older one
    for year, posted in {2022: "2024-03", 2023: "2025-10", 2024: "2025-10", 2025: "2026-09"}.items():
        get(
            f"https://www.energy.ca.gov/sites/default/files/{posted}/{year}_Download_ADA.xlsx",
            d / f"california_{year}.xlsx",
        )
    # Industrial Training and Assessment Centers: what engineers found on visits to small and middle sized plants
    get("https://itac.university/storage/ITAC_Database.zip", d / "itac.zip")
    kinds = "','".join(
        (
            "Distribution Center",
            "Non-Refrigerated Warehouse",
            "Refrigerated Warehouse",
            "Manufacturing/Industrial Plant",
        )
    )
    for name, url, column, building, year in (
        (
            "seattle",
            "https://cos-data.seattle.gov/resource/teqw-tu6e.csv",
            "largestpropertyusetype",
            "osebuildingid",
            "datayear",
        ),
        (
            "new_york_city",
            "https://data.cityofnewyork.us/resource/5zyy-y8am.csv",
            "primary_property_type",
            "property_id",
            "report_year",
        ),
    ):
        # A fixed order, or two pages could share a row
        q = {"$where": f"{column} in('{kinds}')", "$order": ":id", "$limit": 500_000}
        get(f"{url}?{urllib.parse.urlencode(q)}", d / f"{name}.csv")
        # The last year each building was called something else, to leave out the warehouses that became offices
        q = {
            "$select": f"{building} as id,max({year}) as year",
            "$where": f"{column} not in('{kinds}')",
            "$group": building,
            "$order": building,
            "$limit": 500_000,
        }
        get(f"{url}?{urllib.parse.urlencode(q)}", d / f"{name}_others.csv")
    # Denver's file for a year lists what was used in it. Most factories stopped reporting after 2023
    denver = {
        2023: "2da57c7e046b4daa97daf0052d7e7825",
        2024: "f323917ade9149b3a346b8acf110f8e6",
        2025: "169272beebc54212ac08f3f607bef272",
    }
    for year, item in denver.items():
        get(f"https://www.arcgis.com/sharing/rest/content/items/{item}/data", d / f"denver_{year}.xlsx")
    get(
        "https://hub.arcgis.com/api/v3/datasets/236455b7f9e94603a1e2466d4e5b82e3_0/downloads/data"
        "?format=csv&spatialRefId=3857&where=1%3D1",
        d / "philadelphia_2024.csv",
    )
    # EIA's survey of commercial buildings (CBECS). The newest says what warehouses use. Only the ones from 1986 to 1995
    # say what the highest peak of the year was, and two of those keep a building's size in a file of its own.
    eia = "https://www.eia.gov/consumption/commercial/data"
    for name, url in {
        "survey_2018.csv": f"{eia}/2018/xls/cbecs2018_final_public.csv",
        "survey_1995.exe": f"{eia}/archive/pdf/c951621t.exe",  # a zip that opens itself on Windows
        "survey_1992.zip": f"{eia}/1992/xls/c921115t.zip",
        "survey_1989.csv": f"{eia}/previous/1989/data-files/FILE8.csv",
        "survey_1989_sizes.csv": f"{eia}/previous/1989/data-files/FILE1.csv",
        "survey_1986.csv": f"{eia}/previous/1986/data-files/cb86f08.csv",
        "survey_1986_sizes.csv": f"{eia}/previous/1986/data-files/cb86f01.csv",
    }.items():
        get(url, d / name)


# ---------- zoning ----------
# There is no free national zoning map. These are the official files for the markets
# Pop Rocks has zoning and flood maps for.
# Each lands in data/raw/zoning/<key>.geojson with the city's own district codes.
# data/zoning_districts.csv maps those codes to what each building type is allowed.


def solar():
    """The big solar arrays on roofs: New Jersey's own drawing of each, and the national survey from aerial photos."""
    d = RAW / "solar"
    arcgis_layer(
        "https://mapsdep.nj.gov/arcgis/rest/services/Features/Utilities/MapServer/22", d / "new_jersey.geojson"
    )
    get("https://energy.usgs.gov/uspvdb/assets/data/uspvdbGeoJSON.zip", d / "survey.zip")


def arcgis_find(service, words):
    """Returns the URL of the first layer in a Map/FeatureServer whose name has all the words."""
    info = json.loads(get(service + "?f=json"))
    if "error" in info:  # NOAA's substation service now answers "Token Required"
        raise SystemExit(f"{service} answered: {info['error'].get('message')}")
    layers = info.get("layers", [])
    # An exact name wins, so "Zoning" is picked over "Rezoning".
    layers = sorted(layers, key=lambda l: l.get("name", "").lower() != " ".join(words))
    for lyr in layers:
        name = lyr.get("name", "").lower()
        if all(w in name for w in words):
            print(f"  using layer {lyr['id']} '{lyr['name']}'")
            return f"{service}/{lyr['id']}"
    raise SystemExit(f"No layer named like {words} in {service}")


ZONING = {
    # key: (how, url or service, note)
    "nyc": (
        "arcgis",
        "https://services5.arcgis.com/GfwWNkhOj9bNBqoJ/ArcGIS/rest/services/nyzd/FeatureServer/0",
        "NYC Dept of City Planning zoning districts (ZONEDIST: M1-1, M2-1, M3-1 ...)",
    ),
    "la_city": (
        "file",
        "https://data.lacity.org/api/v3/views/jjxn-vhan/query.geojson?accessType=DOWNLOAD",
        "City of Los Angeles zoning (ZONE_CMPLT, e.g. [Q]M2-1-CUGU)",
    ),
    "sf": (
        "file",
        "https://data.sf.gov/api/v3/views/3i4a-hu95/query.geojson?accessType=DOWNLOAD",
        "San Francisco zoning districts (PDR-1-G, M-1, M-2 ...)",
    ),
    # The city's own server (gisdata.seattle.gov, MapServer/5) was down in December 2026; this is
    # the same layer the city publishes on ArcGIS Online, as listed on data.gov.
    "seattle": (
        "arcgis",
        "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/Current_Land_Use_Zoning_Detail_2/FeatureServer/0",
        "Seattle zoning, detailed (IG1, IG2, IB, IC ...)",
    ),
    "austin": (
        "arcgis",
        "https://services.arcgis.com/0L95CJ0VTaxqcmED/ArcGIS/rest/services/PLANNINGCADASTRE_zoning_small_map_scale/FeatureServer/0",
        "Austin and nearby counties (ZONING_BASE: LI, MI, IP ...)",
    ),
    "dallas": (
        "file",
        "https://www.dallasopendata.com/api/v3/views/f3t3-a5rd/query.geojson?accessType=DOWNLOAD",
        "City of Dallas base zoning (ZONE_DIST: IR, IM, LI, CS ...)",
    ),
    "fort_worth": (
        "arcgis",
        "https://mapit.fortworthtexas.gov/ags/rest/services/CIVIC/OpenData_Boundaries/MapServer/54",
        "City of Fort Worth zoning (ZONING: I, J, K ...)",
    ),
    "arlington": (
        "arcgis",
        "https://gis2.arlingtontx.gov/agsext2/rest/services/OpenData/OD_Property/MapServer/3",
        "City of Arlington zoning (DISTRICT: LI, IM ...)",
    ),
    "grand_prairie": (
        "arcgis",
        "https://gis.gptx.org/srv105/rest/services/Maps/Information/MapServer/55",
        "City of Grand Prairie zoning (LI, HI ...)",
    ),
    "grand_prairie_pd": (
        "arcgis",
        "https://gis.gptx.org/srv105/rest/services/Maps/Information/MapServer/29",
        "City of Grand Prairie planned development districts, a layer of their own",
    ),
    "garland": (
        "arcgis",
        "https://maps2.garlandtx.gov/server1/rest/services/PLANNING/ZONING/MapServer/0",
        "City of Garland zoning (IN ...)",
    ),
    "pittsburgh": (
        "file",
        "https://data.wprdc.org/dataset/01773197-baba-4f5e-aa77-ae87a04afafc/resource/6127f35e-f36b-4a53-80b3-f4409609e9df/download/zoning.geojson",
        "City of Pittsburgh zoning (GI, UI ...)",
    ),
    "indianapolis": (
        "find",
        "https://gis.indy.gov/server/rest/services/OpenData/OpenData_PlanningZoning/MapServer",
        "Indianapolis and Marion County zoning (I-1 to I-4 ...)",
    ),
    "miami_city": (
        "arcgis",
        "https://gis.miami.gov/gis/rest/services/Zoning/ZoningMiami21/MapServer/5",
        "City of Miami, Miami 21 primary zoning (D1, D2 work place and industrial ...)",
    ),
    "la_county": (
        "arcgis",
        "https://arcgis.gis.lacounty.gov/arcgis/rest/services/DRP/Open_Data/MapServer/3",
        "LA County unincorporated areas (M-1, M-2, M-1.5 ...). Last full refresh 2014, check new cases on GIS-NET",
    ),
    "miami_dade": (
        "arcgis",
        "https://gisms.miamidade.gov/arcgis/rest/services/BusinessSiteSelection/MapServer/22",
        "Miami-Dade County, unincorporated areas (IU-1, IU-2, IU-3, IU-C ...)",
    ),
}


def zoning():
    """Official zoning districts for the preset markets (NYC, LA city and county, SF, Seattle, Austin, five Dallas Fort Worth cities, Pittsburgh, Indy, Miami)."""
    d = RAW / "zoning"
    failed = []
    for key, (how, url, note) in ZONING.items():
        print(f"  {key}: {note}")
        try:
            if how == "arcgis":
                arcgis_layer(url, d / f"{key}.geojson", page=1000)
            elif how == "find":
                arcgis_layer(arcgis_find(url, ["zoning"]), d / f"{key}.geojson", page=1000)
            elif how == "file":
                get(url, d / f"{key}.geojson")
        except (SystemExit, Exception) as e:
            print(f"  {key} FAILED: {type(e).__name__}: {e}")
            failed.append(key)
    print("  Houston has no zoning (deed restrictions instead). California outside LA and SF: see MANIFEST.")
    if failed:
        raise SystemExit(f"zoning sources failed: {', '.join(failed)}")


def census():
    """The Census Bureau's county outlines (the last ones with Connecticut's counties) and Texas city limits."""
    d = RAW / "census"
    for year, name in ((2021, "cb_2021_us_county_500k"), (2024, "cb_2024_48_place_500k")):
        get(f"https://www2.census.gov/geo/tiger/GENZ{year}/shp/{name}.zip", d / f"{name}.zip")


SOURCES = {
    "eia860m": eia860m,
    "eia860": eia860,
    "eia861": eia861,
    "lbnl": lbnl,
    "queues": queues,
    "hifld": hifld,
    "territories": territories,
    "service_areas": service_areas,
    "substations": substations,
    "osm_substations": osm_substations,
    "osm_industrial": osm_industrial,
    "cbp": cbp,
    "frs": frs,
    "utilities": utilities,
    "ornl_catalog": ornl_catalog,
    "zoning": zoning,
    "rail": rail,
    "intermodal": intermodal,
    "water": water,
    "brownfields": brownfields,
    "flood": flood,
    "gas": gas,
    "ports": ports,
    "egrid": egrid,
    "gazetteer": gazetteer,
    "rates": rates,
    "qcew": qcew,
    "parcels": parcels,
    "census": census,
    "meters": meters,
    "solar": solar,
}
# 'all' skips the slow OpenStreetMap industrial pull; ask for it by name. OSM substations are in
# 'all' because they replaced the NOAA file that went offline.
DEFAULT = [k for k in SOURCES if k != "osm_industrial"]


def main():
    global FORCE
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("sources", nargs="*", help="source names, or 'all'")
    p.add_argument("--list", action="store_true")
    p.add_argument("--force", action="store_true", help="download again even if the file exists")
    a = p.parse_args()
    FORCE = a.force
    if a.list or not a.sources:
        for k, fn in SOURCES.items():
            print(f"{k:16} {fn.__doc__.strip()}")
        return
    names = DEFAULT if a.sources == ["all"] else a.sources
    failed = []
    for n in names:
        if n not in SOURCES:
            sys.exit(f"Unknown source {n}. Use --list.")
        print(f"\n== {n}")
        try:
            SOURCES[n]()
        except (SystemExit, Exception) as e:
            print(f"  FAILED: {type(e).__name__}: {e}")
            failed.append(n)
    print("\nDone." + (f" Failed: {', '.join(failed)}" if failed else " Everything downloaded."))


if __name__ == "__main__":
    main()
