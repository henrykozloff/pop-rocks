"""How long more power takes to arrive, from what utilities, national labs and builders have published.

Every number is somebody else's, given in months. No building's own wait is public, so the app shows the range and
sends people to the utility for the date."""

from __future__ import annotations

import math

from poprocks import service

LBNL = "https://eta-publications.lbl.gov/sites/default/files/2026-09/der_interconnection_timelines_and_costs_2026_final_main_report.pdf"
EPRI = "https://restservice.epri.com/publicdownload/000000003002030647/0/Product"
PPL = "https://pplelectric.com/site/More/For-Construction/Building-or-renovating/Timeline-for-Service-Requests"
GRID = (
    "https://www.nationalgridus.com/media/pdfs/your-account/cm10810-ma-electric-connections-project-durations-chart.pdf"
)
PGE = "https://docs.cpuc.ca.gov/PublishedDocs/Efile/G000/M562/K082/562082274.PDF"
NLR = "https://docs.nlr.gov/docs/fy26osti/96783.pdf"

WAITS = {
    "service": {
        "months": (12, 24),
        "text": "PPL Electric wants 12 to 18 months of notice for a new three phase service, and EPRI says utilities usually "
        "quote 18 to 24 months or longer for one of a megawatt or more.",
        "from": (("PPL Electric", PPL), ("EPRI", EPRI)),
    },
    "feed": {
        "months": (36, 60),
        "text": "PG&E took a little over three years on average to finish a new or upgraded circuit, and EPRI says three to five "
        "years is not uncommon once lines or substations have to grow.",
        "from": (("PG&E", PGE), ("EPRI", EPRI)),
    },
    "substation": {
        "months": (18, 60),
        "text": "National Grid gives large loads that need a substation or big lines a year and a half to three and a half years, "
        "and the national lab in Colorado says a new substation can take three to five.",
        "from": (("National Grid", GRID), ("National Laboratory of the Rockies", NLR)),
    },
}


# Months from asking the utility to switching on, for the middle project finished from 2020 to 2024: the lab's five states
# with enough of them. Building it is part of that. (50 kW to 1 MW, more than 1 MW)
ROOF = {
    "Washington": (6, None),
    "Arizona": (9.4, 10.2),
    "New York": (16, 45.3),
    "Rhode Island": (16.8, None),
    "Massachusetts": (18.1, 31.5),
}


def path(need_mw: float, volts: float, level: str) -> str:
    """What has to be built to bring a floor's worst hour, given how the grid outside looks."""
    if level == "no":
        return "substation"
    big = volts > 600 or service.order(service.amps_for(need_mw))[0] > service.MANY
    return "feed" if big else "service"


def says(months: tuple[int, int]) -> str:
    """12 and 24 months as people say it: 1 to 2 years."""
    low, high = months
    if low < 12:
        return f"{low} to {high} months"
    return f"{low / 12:g} to {high / 12:g} years"


def wait(name: str) -> dict:
    w = WAITS[name]
    return {
        "months": list(w["months"]),
        "says": says(w["months"]),
        "text": w["text"],
        "from": [{"name": n, "url": u} for n, u in w["from"]],
    }


def roof(mw: float, state: str) -> dict:
    """The same for panels and a battery that together can push out `mw`."""
    big = mw > 1
    known = {name: both[big] for name, both in ROOF.items() if both[big]}
    low, high = min(known, key=known.get), max(known, key=known.get)
    size = "more than a megawatt" if big else "50 kW to 1 MW"
    middle = f"{known[low]:.0f} months in {low} and {known[high]:.0f} in {high}"
    if state in known and state not in (low, high):
        middle += f", with {known[state]:.0f} in {state}"
    months = (math.floor(known[low]), round(known[high]))
    return {
        "months": list(months),
        "says": says(months),
        "text": f"From asking the utility to switching on, the middle project of {size} took {middle}. "
        "Ask whether one that never sends power out can go faster.",
        "from": [{"name": "Berkeley Lab", "url": LBNL}],
    }
