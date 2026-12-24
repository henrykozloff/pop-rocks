"""How long more power takes to arrive, from what utilities, national labs and builders have published.

Every number is somebody else's, given in months. No building's own wait is public, so the app shows the range and
sends people to the utility for the date."""

from __future__ import annotations

import math

from poprocks import power, service

LBNL = "https://eta-publications.lbl.gov/sites/default/files/2026-09/der_interconnection_timelines_and_costs_2026_final_main_report.pdf"
EPRI = "https://restservice.epri.com/publicdownload/000000003002030647/0/Product"
GRID = (
    "https://www.nationalgridus.com/media/pdfs/your-account/cm10810-ma-electric-connections-project-durations-chart.pdf"
)
PGE = "https://docs.cpuc.ca.gov/PublishedDocs/Efile/G000/M562/K082/562082274.PDF"
NLR = "https://docs.nlr.gov/docs/fy26osti/96783.pdf"

# What National Grid's own chart leaves out, in its footing
ITS_PART = "That is its own part of the work. It leaves out rights of way, and your paperwork, payment and inspections."
WAITS = {
    "small": {
        "months": (2.3, 4.4),
        "says": "10 to 19 weeks",
        "text": f"National Grid in Massachusetts averages that for a service under 200 kW. {ITS_PART}",
        "from": (("National Grid", GRID),),
    },
    "middling": {
        "months": (3.5, 8),
        "says": "15 to 35 weeks",
        "text": f"National Grid in Massachusetts averages that for a service of 200 kW or more. {ITS_PART}",
        "from": (("National Grid", GRID),),
    },
    "service": {
        "months": (18, 24),
        "says": "18 to 24 months or longer",
        "text": "EPRI says that is what utilities typically quote for a megawatt and up. Some are faster: National Grid in "
        "Massachusetts averages 15 to 35 weeks for its own part of a service like this.",
        "from": (("EPRI", EPRI), ("National Grid", GRID)),
    },
    "feed": {
        "months": (36, 60),
        "says": "3 to 5 years",
        "text": "PG&E took a little over three years on average to finish a new or upgraded circuit, and EPRI says three to five "
        "years is not uncommon once lines or substations have to grow.",
        "from": (("PG&E", PGE), ("EPRI", EPRI)),
    },
    "substation": {
        "months": (36, 60),
        "says": "3 to 5 years",
        "text": "A national lab says utilities often take that long to plan and build stronger lines or a substation. National "
        "Grid averages a year and a half to three and a half years for its own part.",
        "from": (("National Laboratory of the Rockies", NLR), ("National Grid", GRID)),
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


def path(need_mw: float, more_mw: float, volts: float, builds: str) -> str:
    """What has to be built for a floor whose worst hour takes `need_mw`, `more_mw` past what its service brings.
    `builds` is what the grid outside would have to add, by power.answer."""
    if builds:
        return "feed" if builds == power.LINES else "substation"
    # A building on a high voltage has its own feed already, so only what it adds counts
    size = need_mw if volts <= 600 else more_mw
    if service.order(service.amps_for(size))[0] > service.MANY:
        return "feed"
    return "small" if size < 0.2 else "middling" if size < 1 else "service"


def wait(name: str) -> dict:
    w = WAITS[name]
    return {**w, "months": list(w["months"]), "from": [{"name": n, "url": u} for n, u in w["from"]]}


def lease() -> dict:
    """More of the power that is already in the building. No utility has to build anything for that."""
    return {
        "months": None,
        "says": "Up to the landlord",
        "text": "The utility has nothing to build. An electrician has to check that the switchgear has a place for it.",
        "from": [],
    }


def roof(mw: float, state: str) -> dict:
    """The same for panels and a battery that together can push out `mw`. In a state with a number of its own, that one
    comes first."""
    big = mw > 1
    known = {name: both[big] for name, both in ROOF.items() if both[big]}
    low, high = min(known, key=known.get), max(known, key=known.get)
    size = "more than a megawatt" if big else "50 kW to 1 MW"
    ends = f"from {known[low]:.0f} months in {low} to {known[high]:.0f} in {high}"
    if own := known.get(state):
        months, says = (own - 1, own + 1), f"About {own:.0f} months in {state}"
        text = f"Half the projects of {size} there took longer, from asking the utility to switching on. In the states with enough of them the middle one runs {ends}."
    else:
        months, says = (known[low], known[high]), f"{math.floor(known[low])} to {known[high]:.0f} months"
        text = f"From asking the utility to switching on, the middle project of {size} ran {ends}. Half took longer."
    return {
        "months": list(months),
        "says": says,
        "text": f"{text} Ask whether one that never sends power out can go faster.",
        "from": [{"name": "Berkeley Lab", "url": LBNL}],
    }
