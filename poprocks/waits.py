"""How long more power takes to arrive, from what utilities, national labs and builders have published.

Every number is somebody else's, given in months. No building's own wait is public, so the app shows the range and
sends people to the utility for the date.

Each wait has two pairs of months. `months` is the published range, which the page draws. `window` is what a promised
date is held against: before the first it is likely too late, and only from the second on is it likely in time."""

from __future__ import annotations

import math
from datetime import date

from poprocks import power, service
from poprocks.names import STATES

LBNL = "https://eta-publications.lbl.gov/sites/default/files/2026-09/der_interconnection_timelines_and_costs_2026_final_main_report.pdf"
EPRI = "https://restservice.epri.com/publicdownload/000000003002030647/0/Product"
GRID = (
    "https://www.nationalgridus.com/media/pdfs/your-account/cm10810-ma-electric-connections-project-durations-chart.pdf"
)
PGE = "https://docs.cpuc.ca.gov/PublishedDocs/Efile/G000/M621/K646/621646142.PDF"
SCE = "https://docs.cpuc.ca.gov/PublishedDocs/Efile/G000/M604/K030/604030059.PDF"
SDGE = "https://docs.cpuc.ca.gov/PublishedDocs/Efile/G000/M621/K013/621013150.PDF"
NLR = "https://docs.nlr.gov/docs/fy26osti/96783.pdf"

# An average hides the jobs that ran long, and only counts the ones that got done. So a date needs half as much time
# again before Pop Rocks calls it likely. At Southern California Edison that covers about four jobs in five: 338 working
# days on average, give or take 192.
SPARE = 1.5

# Days from the application to power on, as California's big utilities file them with the state: on average, for a new
# service line alone and for one that needs more of the utility's line in the street too. Every kind of customer is in
# there, and nobody whose job is still open. Two of them count working days, and the state takes 4.8 of those to a week.
DAY = 12 / 365.25  # in months
WORKDAY = DAY * 7 / 4.8
CALIFORNIA = {
    "PG&E": (307 * DAY, 439 * DAY, "June 2026", ", 55% of the total", PGE),
    "Southern California Edison": (
        171 * WORKDAY,
        338 * WORKDAY,
        "December 2025",
        ", with about as many still open",
        SCE,
    ),
    "SDG&E": (99 * WORKDAY, 298 * WORKDAY, "June 2026", ", counted from a complete application", SDGE),
}
QUICK, SLOW = min(low for low, *_ in CALIFORNIA.values()), max(high for _, high, *_ in CALIFORNIA.values())
ALONE = max(low for low, *_ in CALIFORNIA.values())  # the slowest of them for a service line alone
UPSTREAM = 433 * DAY  # what PG&E's customers waited when a circuit or substation behind them had to grow too

# National Grid's chart is for its own part of the work, as its footing says
ITS_PART = "That leaves out rights of way, and your paperwork, payment and inspections."
THE_THREE = (("PG&E", PGE), ("SCE", SCE), ("SDG&E", SDGE))
WAITS = {
    "small": {
        "months": (2.3, ALONE),
        "window": (2.3, SPARE * ALONE),
        "says": f"2 to {ALONE:.0f} months",
        "text": f"National Grid in Massachusetts averages 10 to 19 weeks for its own part of a service under 200 kW. {ITS_PART} "
        f"California's big utilities count all of it, and average {QUICK:.0f} to {ALONE:.0f} months for a new service line.",
        "from": (("National Grid", GRID), *THE_THREE),
    },
    "middling": {
        "months": (3.5, SLOW),
        "window": (3.5, SPARE * SLOW),
        "says": f"4 to {SLOW:.0f} months",
        "text": f"National Grid in Massachusetts averages 15 to 35 weeks for its own part of a service of 200 kW or more. {ITS_PART} "
        f"California's big utilities count all of it, and average {QUICK:.0f} to {SLOW:.0f} months.",
        "from": (("National Grid", GRID), *THE_THREE),
    },
    "service": {
        "months": (18, 24),
        "window": (SLOW, SPARE * 24),  # some are faster than what is typically quoted
        "says": "18 to 24 months or longer",
        "text": "EPRI says that is what utilities typically quote for a megawatt and up. Some are faster: National Grid in "
        "Massachusetts averages 15 to 35 weeks for its own part of a service like this.",
        "from": (("EPRI", EPRI), ("National Grid", GRID)),
    },
    "feed": {
        "months": (SLOW, 60),
        "window": (SLOW, None),
        "says": f"{SLOW:.0f} months to 5 years",
        "text": "PG&E averages a little over two and a half years to finish a new or upgraded circuit. Its customers who "
        f"needed work like that still got their power {UPSTREAM:.0f} months after the need was found, on average, since some of "
        "it had already started. Finding the need comes after you ask. EPRI says three to five years is not uncommon once lines or substations have to grow.",
        "from": (("PG&E", PGE), ("EPRI", EPRI)),
    },
    "substation": {
        "months": (36, 60),
        "window": (36, None),
        "says": "3 to 5 years",
        "text": "A national lab says utilities often take that long to plan and build stronger lines or a substation. PG&E "
        "averages three and a half years to upgrade one.",
        "from": (("National Laboratory of the Rockies", NLR), ("PG&E", PGE)),
    },
}
# Months from asking the utility to switching on, for the middle project finished from 2020 to 2024: the lab's five states
# with enough of them. Building it is part of that. (50 kW to 1 MW, more than 1 MW)
ROOF = {
    "WA": (6, None),
    "AZ": (9.4, 10.2),
    "NY": (16, 45.3),
    "RI": (16.8, None),
    "MA": (18.1, 31.5),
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


def wait(name: str, utility: str | None = None) -> dict:
    """How long one of those takes. California's big utilities publish their own averages, so there theirs come first.
    `utility` is None where the map doesn't know who serves a spot."""
    w = WAITS[name]
    own = next((k for k in CALIFORNIA if (utility or "").startswith(k)), None)
    if own and name in ("small", "middling", "service"):
        low, high, when, but, url = CALIFORNIA[own]
        # A megawatt takes more than a new service line, so it starts from the jobs that needed the street line too
        big = name == "service"
        first, last = (high, 24) if big else (low, high)
        text = (
            f"{own} averages {low:.0f} months from the application to power on for a new service line, and {high:.0f} when "
            f"its line in the street has to grow too. That is through {when}, for jobs of every size, and only the finished "
            f"ones{but}."
        )
        if big:
            text += " EPRI says utilities typically quote 18 to 24 months or longer for a megawatt and up."
        w = {
            "months": (first, last),
            "window": (first, SPARE * last),
            "says": f"{first:.0f} to {last:.0f} months{' or longer' if big else ''}",
            "text": text,
            "from": ((own, url), *((("EPRI", EPRI),) if big else ())),
        }
    return {
        **w,
        "months": list(w["months"]),
        "window": list(w["window"]),
        "from": [{"name": n, "url": u} for n, u in w["from"]],
    }


def lease() -> dict:
    """More of the power that is already in the building. No utility has to build anything for that."""
    return {
        "months": None,
        "window": None,
        "says": "Up to the landlord",
        "text": "The utility has nothing to build. An electrician has to check that the switchgear has a place for it.",
        "from": [],
    }


def roof(mw: float, state: str) -> dict:
    """The same for `mw` of panels, counted by their rating like on the page. In a state with a number of its own, that one
    comes first. All the lab gives is the middle project, and half of them took longer, so no date makes this likely."""
    big = mw > 1
    known = {code: both[big] for code, both in ROOF.items() if both[big]}
    low, high = min(known, key=known.get), max(known, key=known.get)
    size = "more than a megawatt" if big else "50 kW to 1 MW"
    ends = f"from {known[low]:.0f} months in {STATES[low]} to {known[high]:.0f} in {STATES[high]}"
    if own := known.get(state):
        months, start, says = (own - 1, own + 1), own / SPARE, f"About {own:.0f} months in {STATES[state]}"
        text = f"Half the projects of {size} there took longer, from asking the utility to switching on. In the states with enough of them the middle one runs {ends}."
    else:
        months, start = (known[low], known[high]), known[low]
        says = f"{math.floor(known[low])} to {known[high]:.0f} months"
        text = f"From asking the utility to switching on, the middle project of {size} ran {ends}. Half took longer."
    return {
        "months": list(months),
        "window": [start, None],
        "says": says,
        "text": f"{text} Ask whether one that never sends power out can go faster.",
        "from": [{"name": "Berkeley Lab", "url": LBNL}],
    }


# ---------- by a date ----------

MONTHS = "January February March April May June July August September October November December".split()


def spell(by: str) -> str:
    """2027-10 as people write it."""
    year, month = by.split("-")
    return f"{MONTHS[int(month) - 1]} {year}"


def left(by: str, today: date | None = None) -> float:
    """Months from today to the first day of a month."""
    today = today or date.today()
    year, month = map(int, by.split("-"))
    return max(0.0, 12 * (year - today.year) + month - today.month - (today.day - 1) / 30.44)


def when(by: str, today: date | None = None) -> tuple[str, float]:
    """A month somebody has to be running by, with how long that leaves. Together they name one answer."""
    return by, round(left(by, today), 1)


def in_time(wait: dict | None, months: float, sure: bool = True) -> str | None:
    """Whether what took others `wait` would be done in so many months: yes, maybe or no. It is never a yes when the
    grid outside may have to grow for it, which is what `sure` says."""
    if not wait or not wait["window"]:
        return None
    first, likely = wait["window"]
    return "no" if months < first else "yes" if sure and likely and months >= likely else "maybe"


def ask_by(by: tuple[str, float], takes: float) -> str:
    """The month to have asked the utility by, for something that takes so many months. Nothing when that is this one."""
    day, months = by
    if math.ceil(takes) >= math.ceil(months):
        return ""
    year, month = divmod(12 * int(day[:4]) + int(day[5:]) - 1 - math.ceil(takes), 12)
    return f"{MONTHS[month]} {year}"
