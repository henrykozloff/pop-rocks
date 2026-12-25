"""The names people know. Data files use legal names and codes, and few people have heard of
"Virginia Electric & Power" or "CSXT".

Utilities are keyed by their EIA number and written by hand from each one's own site. Anything not
listed keeps its legal name, tidied up.
"""

from __future__ import annotations

import re

# fmt: off
STATES = {
    "AL": "Alabama", "AR": "Arkansas", "AZ": "Arizona", "CA": "California", "CO": "Colorado", "CT": "Connecticut",
    "DC": "District of Columbia", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "IA": "Iowa", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "MA": "Massachusetts",
    "MD": "Maryland", "ME": "Maine", "MI": "Michigan", "MN": "Minnesota", "MO": "Missouri", "MS": "Mississippi",
    "MT": "Montana", "NC": "North Carolina", "ND": "North Dakota", "NE": "Nebraska", "NH": "New Hampshire",
    "NJ": "New Jersey", "NM": "New Mexico", "NV": "Nevada", "NY": "New York", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VA": "Virginia", "VT": "Vermont", "WA": "Washington",
    "WI": "Wisconsin", "WV": "West Virginia", "WY": "Wyoming",
}
# fmt: on

KNOWN_AS = {
    814: "Entergy Arkansas",
    3278: "AEP Texas",
    20404: "AEP Texas",
    12647: "Minnesota Power",
    56146: "Black Hills Energy",
    19545: "Black Hills Energy",
    3461: "Black Hills Energy",
    1167: "BGE (Baltimore Gas & Electric)",
    8901: "CenterPoint Energy",
    17633: "CenterPoint Energy Indiana",
    3755: "The Illuminating Company (FirstEnergy)",
    4110: "ComEd",
    4176: "Eversource",
    15472: "Eversource",
    8571: "City of High Point",
    20455: "Eversource",
    54913: "Eversource",
    4226: "Con Edison",
    4922: "AES Ohio",
    5860: "Liberty",
    57483: "Liberty",
    26510: "Liberty",
    55936: "Entergy Louisiana",
    22500: "Evergy",
    10005: "Evergy",
    10000: "Evergy",
    12698: "Evergy",
    6374: "Unitil",
    24590: "Unitil",
    7801: "Florida Power & Light",
    9273: "AES Indiana",
    9417: "Alliant Energy",
    20856: "Alliant Energy",
    9726: "JCP&L (Jersey Central Power & Light)",
    11249: "LG&E (Louisville Gas & Electric)",
    11804: "National Grid",
    13206: "National Grid",
    13573: "National Grid",
    12390: "Met-Ed (FirstEnergy)",
    12796: "Mon Power (FirstEnergy)",
    14711: "Penelec (FirstEnergy)",
    14716: "Penn Power (FirstEnergy)",
    13407: "NV Energy",
    17166: "NV Energy",
    13511: "NYSEG (New York State Electric & Gas)",
    13756: "NIPSCO (Northern Indiana Public Service)",
    13780: "Xcel Energy",
    13781: "Xcel Energy",
    15466: "Xcel Energy",
    17718: "Xcel Energy",
    14006: "AEP Ohio",
    14063: "OG&E (Oklahoma Gas & Electric)",
    44372: "Oncor",
    14328: "PG&E (Pacific Gas & Electric)",
    14940: "PECO",
    15270: "Pepco",
    14715: "PPL Electric Utilities",
    15473: "PNM (Public Service Company of New Mexico)",
    15474: "PSO (Public Service Company of Oklahoma)",
    15477: "PSE&G (Public Service Electric & Gas)",
    16183: "RG&E (Rochester Gas & Electric)",
    16609: "SDG&E (San Diego Gas & Electric)",
    17609: "Southern California Edison",
    17698: "SWEPCO (Southwestern Electric Power)",
    40051: "TNMP (Texas-New Mexico Power)",
    13214: "Rhode Island Energy",
    15263: "Potomac Edison (FirstEnergy)",
    18997: "Toledo Edison (FirstEnergy)",
    19436: "Ameren Missouri",
    56697: "Ameren Illinois",
    20847: "We Energies",
    11171: "PSEG Long Island",
    11208: "LADWP (Los Angeles Department of Water and Power)",
    16534: "SMUD (Sacramento Municipal Utility District)",
    16868: "Seattle City Light",
    18429: "Tacoma Power",
    17470: "Snohomish County PUD",
    14624: "Grant County PUD",
    3413: "Chelan County PUD",
    5326: "Douglas County PUD",
    1579: "Benton County PUD",
    6022: "Eugene Water & Electric Board",
    16655: "Silicon Valley Power (City of Santa Clara)",
    2507: "Burbank Water and Power",
    7294: "Glendale Water & Power",
    14534: "Pasadena Water and Power",
    16088: "Riverside Public Utilities",
    590: "Anaheim Public Utilities",
    19798: "Vernon Public Utilities",
    16295: "Roseville Electric Utility",
    12293: "Memphis Light, Gas and Water",
    3408: "EPB of Chattanooga",
    9094: "Huntsville Utilities",
    9617: "JEA",
    14610: "Orlando Utilities Commission",
    10623: "Lakeland Electric",
    16604: "CPS Energy",
    6958: "Garland Power & Light",
    5063: "Denton Municipal Electric",
    2442: "Bryan Texas Utilities",
    11292: "Lubbock Power & Light",
    3989: "Colorado Springs Utilities",
    6604: "Fort Collins Utilities",
    15444: "Provo Power",
    3762: "Cleveland Public Power",
    4065: "City of Columbus Division of Power",
    10704: "Lansing Board of Water & Light",
    17828: "City Water, Light and Power (Springfield)",
    17839: "Springfield Utility Board",
    9231: "Independence Power & Light",
    9996: "Kansas City Board of Public Utilities",
    9096: "Lafayette Utilities System",
    8774: "Holyoke Gas & Electric",
    17543: "Santee Cooper",
    17267: "Sioux Valley Energy",
    19157: "MiEnergy Cooperative",
    13143: "Muscatine Power and Water",
    66073: "MPD Electric Cooperative",
    12642: "Maquoketa Valley Electric Cooperative",
    13485: "New Smyrna Beach Utilities",
    10226: "Keys Energy Services",
    19667: "UDWI REMC",
}

# Some go by different names in different states
BY_STATE = {
    14354: {
        "UT": "Rocky Mountain Power",
        "WY": "Rocky Mountain Power",
        "ID": "Rocky Mountain Power",
        "OR": "Pacific Power",
        "WA": "Pacific Power",
        "CA": "Pacific Power",
    },
    19876: {"VA": "Dominion Energy Virginia", "NC": "Dominion Energy North Carolina"},
}

# What EIA's lists shorten, written out. The order matters: the longer ones come first
SPELLED_OUT = [
    (r"\s*(?:-\s*)?\([A-Za-z]{2}\)$|\s+-\s+[A-Z][A-Za-z]$", ""),  # which state it is in
    (r",\s*[A-Z]$|,?\s+(?:Inc\.?|LLC|Ltd\.?)$", ""),
    (r"\s+Co-(?!op$)[A-Za-z]{2}$", ""),
    (r"\bRural (?:El Member Corp|E M C|Emc)$|\bR E M C$|\bRemc$", "REMC"),
    (r"\b(?:El|Elec|Electric) Member(?:s|ship)?(?: Corp\.?| Corporation)?$|\bE M C$|\bEmc$", "EMC"),
    (r"\s+(?:Co\.?|Company|Corp\.?)$", ""),
    (r"^P[Uu][Dd] No (\d) [Oo]f (.+)", r"\2 PUD No. \1"),
    (r"\bRural E C C\b", "RECC"),
    (r"\bR E C\b|\bRec$", "REC"),
    (r"\bE C A\b", "ECA"),
    (r"\bR E A\b", "REA"),
    (r"\bP P D\b", "PPD"),
    (r"\bP ?U ?D\b|\bPud\b", "PUD"),
    (r"\bE P A\b|\bEpa\b", "Electric Power Association"),
    (r"\bE C(?: C)?$", "Electric Cooperative"),
    (r"\bCo-?[Oo]p\b", "Cooperative"),
    (r"\bElec\b|\b(?:El|E)(?= (?:Cooperative|Assn|Member|Pwr|Cons)\b)", "Electric"),
    (r"\bMember Assn\b", "Membership Association"),
    (r"\bL&P\b", "Light & Power"),
    (r"\bCpw\b", "CPW"),
    (r"\bUt D(?:t|ist)\b", "Utility District"),
    (r"\bAssn\b", "Association"),
    (r"\bComm\b", "Commission"),
    (r"\bCons\b", "Consumers"),
    (r"\bDept\b", "Department"),
    (r"\bDist\b", "District"),
    (r"\bIrr\b", "Irrigation"),
    (r"\bLgt\b", "Light"),
    (r"\bMun\b", "Municipal"),
    (r"\bPub\b", "Public"),
    (r"\bPwr\b", "Power"),
    (r"\bRrl\b", "Rural"),
    (r"\bServ\b", "Service"),
    (r"\bSys\b", "System"),
    (r"\bUtil\b", "Utility"),
    (r"\bUtils\b", "Utilities"),
    (r"\bWks\b", "Works"),
    (r"\bWtr\b", "Water"),
    (r"'S\b", "'s"),
    (r"\bMc([a-z])", lambda m: "Mc" + m[1].upper()),
    (r"\bAep\b", "AEP"),
    (r"\bDte\b", "DTE"),
    (r"\bEnergyunited\b", "EnergyUnited"),
    (r"\bMidamerican\b", "MidAmerican"),
    (r"\bNorthwestern Energy\b", "NorthWestern Energy"),
    (r" (?:Of|And|The|For)\b", lambda m: m[0].lower()),
    (r" +", " "),
]

# Reporting marks of the railroads that own the most track. Others show their mark.
RAILROADS = {
    "UP": "Union Pacific",
    "BNSF": "BNSF",
    "CSXT": "CSX",
    "NS": "Norfolk Southern",
    "CN": "Canadian National",
    "CPKC": "CPKC",
    "AMTK": "Amtrak",
}

# Virginia's cities stand apart from its counties, and so do these three
CITIES = {
    "MD": {"Baltimore city"},
    "MO": {"St. Louis city"},
    "NV": {"Carson City"},
    "VA": {
        "Richmond city",
        "Franklin city",
        "Roanoke city",
        "Fairfax city",
        "Alexandria",
        "Bristol",
        "Buena Vista",
        "Charlottesville",
        "Chesapeake",
        "Colonial Heights",
        "Covington",
        "Danville",
        "Emporia",
        "Falls Church",
        "Fredericksburg",
        "Galax",
        "Hampton",
        "Harrisonburg",
        "Hopewell",
        "Lexington",
        "Lynchburg",
        "Manassas",
        "Manassas Park",
        "Martinsville",
        "Newport News",
        "Norfolk",
        "Norton",
        "Petersburg",
        "Poquoson",
        "Portsmouth",
        "Radford",
        "Salem",
        "Staunton",
        "Suffolk",
        "Virginia Beach",
        "Waynesboro",
        "Williamsburg",
        "Winchester",
    },
}


def county(key: str | None) -> str | None:
    """ "Dallas|TX" to "Dallas County, TX"."""
    if not key:
        return None
    name, state = key.split("|")
    if state == "DC":
        return "Washington, DC"
    kind = "" if name in CITIES.get(state, ()) else " Parish" if state == "LA" else " County"
    return f"{name}{kind}, {state}"


def tidy(name: str) -> str:
    """ "City Of Garland - (Tx)" to "City of Garland"."""
    for pattern, to in SPELLED_OUT:
        name = re.sub(pattern, to, name)
    return name.strip(" ,")


def utility(eia_id: int | None, legal: str, state: str | None) -> str:
    return BY_STATE.get(eia_id, {}).get(state or "") or KNOWN_AS.get(eia_id) or tidy(legal)


def railroad(mark: str) -> str:
    return RAILROADS.get(mark, mark) if mark else "owner not listed"
