"""Where every number comes from and how fresh it is. Dates match data/MANIFEST.md."""


def _s(short, as_of, name, url):
    return {"short": short, "as_of": as_of, "name": name, "url": url}


SOURCES = {
    "mecs": _s(
        "EIA MECS",
        "2022",
        "EIA Manufacturing Energy Consumption Survey, tables 5.3 and 9.1",
        "https://www.eia.gov/consumption/manufacturing/data/2022/",
    ),
    "visits": _s(
        "DOE plant visits",
        "2010 to 2026",
        "Department of Energy, Industrial Training and Assessment Centers database",
        "https://itac.university/#database",
    ),
    "robots": _s(
        "Metered robot warehouses",
        "2022 to 2025",
        "Public meter reports of real robot warehouses, each one listed in data/truth/robot_warehouses.csv",
        "https://github.com/henrykozloff/pop-rocks/blob/main/data/truth/robot_warehouses.csv",
    ),
    "cbecs": _s(
        "EIA CBECS",
        "2018",
        "EIA Commercial Buildings Energy Consumption Survey, tables C22 and E6",
        "https://www.eia.gov/consumption/commercial/data/2018/index.php?view=consumption",
    ),
    "substations": _s(
        "OpenStreetMap",
        "Dec 2026",
        "OpenStreetMap substations, with estimates from where HIFLD lines end",
        "https://www.openstreetmap.org/copyright",
    ),
    "lines": _s(
        "HIFLD",
        "undated copy",
        "HIFLD electric transmission lines, US Department of Homeland Security",
        "https://hifld-geoplatform.hub.arcgis.com/",
    ),
    "plants": _s(
        "EIA-860M", "Oct 2026", "EIA-860M monthly generator inventory", "https://www.eia.gov/electricity/data/eia860m/"
    ),
    "mix": _s(
        "EPA eGRID",
        "2023",
        "EPA eGRID2023, revision 2, generation by fuel in each eGRID subregion",
        "https://www.epa.gov/egrid/detailed-data",
    ),
    "utility": _s(
        "HIFLD via PNNL",
        "last release",
        "Electric retail service territories, held against EIA's list of who sells where and NREL's utilities by ZIP code",
        "https://eedgis.pnnl.gov/arcgis/rest/services/Hosted/Electric_Service_Territories/FeatureServer/0",
    ),
    "price": _s(
        "EIA-861", "2025", "EIA-861 sales to industrial customers", "https://www.eia.gov/electricity/data/eia861/"
    ),
    "queue": _s(
        "Berkeley Lab", "end of 2025", "Berkeley Lab, Queued Up interconnection data", "https://emp.lbl.gov/queues"
    ),
    "land": _s("ESA WorldCover", "2021", "ESA WorldCover 10 m land cover, version 200", "https://esa-worldcover.org/"),
    "height": _s(
        "Terrain Tiles",
        "USGS 3DEP",
        "Terrain Tiles on AWS, from the USGS 3D Elevation Program",
        "https://registry.opendata.aws/terrain-tiles/",
    ),
    "use": _s("Overture Maps", "Dec 2026", "Overture Maps land use and airports", "https://overturemaps.org/"),
    "sun": _s("NASA POWER", "2001 to 2020 averages", "NASA POWER hourly climatology", "https://power.larc.nasa.gov/"),
    "highways": _s(
        "FHWA",
        "Aug 2025",
        "FHWA National Highway System, interstates and freeways",
        "https://geodata.bts.gov/datasets/usdot::national-highway-system-nhs/about",
    ),
    "rail": _s("BTS/FRA", "Oct 2026", "BTS/FRA North American Rail Network", "https://geodata.bts.gov/"),
    "gas": _s("EIA", "2020", "EIA natural gas pipelines, hosted by USDOT", "https://www.eia.gov/naturalgas/data.php"),
    "labor": _s("BLS QCEW", "2026 Q2", "BLS Quarterly Census of Employment and Wages", "https://www.bls.gov/cew/"),
    "clock": _s(
        "OpenStreetMap",
        "2026",
        "OpenStreetMap time zone borders, through timezonefinder",
        "https://github.com/jannikmi/timezonefinder",
    ),
    "buildings": _s("Overture Maps", "Dec 2026", "Overture Maps buildings", "https://overturemaps.org/"),
    "addresses": _s(
        "Overture Maps",
        "Dec 2026",
        "Overture Maps addresses, from OpenAddresses and the National Address Database",
        "https://overturemaps.org/",
    ),
    "service": _s(
        "Hines",
        "2026",
        "Hines on what electrical service US warehouses were built with",
        "https://www.hines.com/the-point/product-types/do-industrial-tenants-need-more-power",
    ),
    "cells": _s(
        "Battery plants",
        "2023",
        "Kentucky PSC order for BlueOval SK, 260 MW, and Evergy testimony on Panasonic, 200 to 250 MW",
        "https://psc.ky.gov/PSCSCF/2023%20cases/2023-00123/20231218_PSC_ORDER.pdf",
    ),
    "cell_split": _s(
        "Yuan and others",
        "2017",
        "Energy by step in a battery cell line measured at Johnson Controls, as tabled by Liu and others, 2021",
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC8050716",
    ),
    "cities": _s(
        "Natural Earth",
        "populated places",
        "Natural Earth populated places, the ones of 100,000 people and up",
        "https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-populated-places/",
    ),
    "towns": _s("GeoNames", "2020 copy", "GeoNames towns of 1,000 people or more", "https://www.geonames.org/"),
    "flood": _s(
        "FEMA", "Dec 2026", "FEMA National Flood Hazard Layer, 100 year zones", "https://msc.fema.gov/portal/search"
    ),
}

# The problem the whole app is about. The numbers are one grid company's, as Berkeley Lab quotes them
WAIT = {
    "study": "6 to 18 months",
    "line": "18 to 60",
    **_s(
        "Berkeley Lab",
        "June 2026",
        "Berkeley Lab, Speed to Power, page 5, note 9, citing American Transmission Company",
        "https://eta-publications.lbl.gov/sites/default/files/2026-06/lbnl_large_loads_speed_to_power_final_1.pdf",
    ),
}


def served_by(util: dict) -> dict:
    """Where the utility's name comes from: the state's own map, or the national one."""
    if not util["map"]:
        return SOURCES["utility"]
    by, as_of, page = (util["map"][k] for k in ("by", "as_of", "page"))
    return _s(by, as_of, f"{by}, map of who serves where", page)


def tag(key: str) -> str:
    return f"{SOURCES[key]['short']}, {SOURCES[key]['as_of']}"
