"""The kinds of automation Pop Rocks can plan, and how much power each one takes.

Five kinds of factory start from real plants: the peak on the power bills of the ones that never stop, written down
by the engineers who visit them for the Department of Energy (data/clean/metered_plants.csv). Robot warehouses start
from the meters of real ones (data/truth/robot_warehouses.csv), and cold stores and plain warehouses from EIA's survey
of commercial buildings for 2018 (tables C22 and E6). Battery cells come from the loads two real plants asked for, and
chips from EIA's Manufacturing Energy Consumption Survey for 2022, floor space in table 9.1. That survey also says what
each industry uses its electricity for (table 5.3). `python scripts/benchmark_meters.py` prints the comparison.
"""

from __future__ import annotations

import numpy as np

# Where only a yearly average is known, the peak is planned at twice that. Measured warehouses swing about that much.
RUN_FACTOR = 2.0
# A plant that never stops still has busy hours: its peak stands this far over its yearly average (1,311 plants).
SWING = 1.5
# What to ask the utility for: the peak plus a fifth, for the hottest day and motors starting up.
MARGIN = 1.2
# The peaks were measured in plants of every size. These are for 200,000 square feet, and a bigger plant takes less for
# each square foot, because more of it is aisles and storage: twice the floor takes about 23% less. Past a million
# square feet too few were measured to go on lowering it. scripts/benchmark_meters.py fits both numbers.
SIZE, SLOPE = 200_000, 0.37
SMALLEST, BIGGEST = 50_000, 1_000_000
# What a plain warehouse takes, in running watts a square foot, by the same rule. EIA's Commercial Buildings Energy
# Consumption Survey for 2018 has warehouses that aren't refrigerated at 5.3 kWh a square foot a year.
STORAGE_WATTS = 5.3 * 1000 / 8760 * RUN_FACTOR
# Big factories sit on land about three times their own footprint: yard, docks, storm water, room to grow.
BUILDING_SHARE = 0.3
SQFT_PER_ACRE = 43_560
SQM_PER_SQFT = 0.092903

# What the electricity does. The survey's names on the right.
SYSTEMS = {
    "motion": "Robots and motors",  # machine drive, onsite transportation
    "heat": "Ovens and heat",  # process heating, boilers
    "cold": "Process cooling",  # process cooling and refrigeration
    "process": "Process lines",  # electro-chemical and other process use
    "air": "Building air",  # facility HVAC
    "building": "Lights and controls",  # lighting, other facility support and the rest
}


def _kind(
    name,
    one,
    stages,
    height,
    uses,
    kwh_sqft=None,
    watts=None,
    half=None,
    swing=RUN_FACTOR,
    plants=0,
    note="",
    names=None,
):
    """`watts` is the peak for each square foot, or else `swing` times the yearly average. `plants` is how many real ones
    it was measured in, and `half` where the middle half of them fall."""
    total = sum(uses.values())
    return {
        "name": name,
        "one": one,
        "stages": stages,
        "height_m": height,
        "kwh_sqft": kwh_sqft,
        "watts": watts or kwh_sqft * 1000 / 8760 * swing,
        "half": half,
        "swing": swing,
        "plants": plants,
        "note": note,
        "shares": {k: uses.get(k, 0) / total for k in SYSTEMS},
        "systems": {**SYSTEMS, **(names or {})},
    }


def _survey(name, one, gwh, msqft, stages, height, watts=None, half=None, plants=0, note="", names=None, **uses):
    """An industry the survey covers: its yearly electricity in million kWh, floor space in million square feet,
    and the same electricity split by what it was used for."""
    swing = SWING if plants else RUN_FACTOR
    return _kind(name, one, stages, height, uses, gwh / msqft, watts, half, swing, plants, note, names)


# `stages` is the order work moves through the building: (what it's called, what stands there, share of the floor,
# which system it draws from). poprocks/layout.py turns it into a floor plan.
KINDS = {
    # The middle one of six with robots all through, counting every level inside: 8.6 kWh. An ordinary warehouse's air
    # (2.5) and lights and controls (1.8) stay, and the rest moves goods.
    "warehouse": _kind(
        "Robot warehouse",
        "a robot warehouse",
        [
            ("Receiving", "belts", 0.14, "motion"),
            ("Robot storage", "racks", 0.42, "motion"),
            ("Robot picking", "robots", 0.2, "motion"),
            ("Packing lines", "belts", 0.12, "motion"),
            ("Ship out", "racks", 0.12, "motion"),
        ],
        11,
        {"motion": 4.3, "air": 2.5, "building": 1.8},
        kwh_sqft=8.6,
        note="Six real robot warehouses with public meters use {kwh:.1f} kWh a year for each square foot of floor, going by the middle one. "
        "Pop Rocks plans the peak at twice that average, plus a fifth for the hottest day: {ask:.1f} watts a square foot.",
        names={"motion": "Robots and conveyors"},
    ),
    # The same buildings by the roof they stand under, which is the size the app knows. Eight of the nine are Amazon's,
    # with robots on two to four levels.
    "fulfillment": _kind(
        "Robot warehouse on several levels",
        "a robot warehouse on several levels",
        [
            ("Receiving", "belts", 0.12, "motion"),
            ("Robot storage", "racks", 0.5, "motion"),
            ("Robot picking", "robots", 0.18, "motion"),
            ("Packing lines", "belts", 0.1, "motion"),
            ("Ship out", "racks", 0.1, "motion"),
        ],
        20,
        {"motion": 4.3, "air": 2.5, "building": 1.8},
        kwh_sqft=28.3,
        note="Nine real robot warehouses with public meters use {kwh:.0f} kWh a year for each square foot of roof, going by the middle one. "
        "Most have robots on two to four levels. Pop Rocks plans the peak at twice that average, plus a fifth for the hottest day: "
        "{ask:.1f} watts a square foot of roof.",
        names={"motion": "Robots and conveyors"},
    ),
    # A refrigerated warehouse averages 29.6 kWh. What it uses beyond an ordinary one is counted as refrigeration.
    "coldstore": _kind(
        "Cold storage",
        "an automated cold store",
        [
            ("Cold dock", "cold", 0.14, "cold"),
            ("Robot storage", "racks", 0.46, "motion"),
            ("Robot picking", "robots", 0.18, "motion"),
            ("Blast freezers", "cold", 0.12, "cold"),
            ("Ship out", "racks", 0.1, "motion"),
        ],
        12,
        {"motion": 1.8, "cold": 24.3, "air": 1.7, "building": 1.8},
        kwh_sqft=29.6,
        swing=1.6,  # the middle of 31 measured ones. Freezers hardly rest, so their peak isn't far over their average
        note="US refrigerated warehouses use {kwh:.1f} kWh a square foot a year, and the one automated cold store with a public meter uses 33. "
        "Measured ones peak at 1.6 times their average, so that is the plan, plus a fifth for the hottest day: {ask:.1f} watts a square foot. "
        "The survey is EIA CBECS, 2018.",
        names={"motion": "Robots and conveyors", "cold": "Refrigeration"},
    ),
    # Panasonic Energy in De Soto, Kansas: 250 MW for 4.7 million square feet. BlueOval SK in Glendale, Kentucky:
    # 260 MW for 8.5 million. The split is a cell line measured at Johnson Controls (Yuan and others, 2017).
    "cells": _kind(
        "Battery cells",
        "a battery cell plant",
        [
            ("Mix and coat", "belts", 0.14, "motion"),
            ("Drying ovens", "oven", 0.26, "heat"),
            ("Dry rooms", "clean", 0.26, "air"),
            ("Robot assembly", "robots", 0.2, "motion"),
            ("Charge and ship", "racks", 0.14, "process"),
        ],
        12,
        {"motion": 23.26, "heat": 46.84, "process": 0.53, "air": 29.37},
        watts=(250 + 260) / (4.7 + 8.5) / MARGIN,
        swing=SWING,
        names={"heat": "Drying ovens", "air": "Dry rooms", "process": "First charge"},
        note="Two US battery plants have said what they would need: Panasonic in De Soto, Kansas (250 MW for 4.7 million square feet) "
        "and, in 2023, two BlueOval SK buildings in Glendale, Kentucky (260 MW for 8.5 million), which are now Ford's. "
        "Together that is {ask:.0f} watts a square foot. "
        "The split between systems comes from a cell line measured in 2017.",
    ),
    "chips": _survey(
        "Computer chips",
        "a chip plant",
        14_215,
        90,
        [
            ("Gas and chemicals", "racks", 0.12, "process"),
            ("Clean rooms", "clean", 0.42, "process"),
            ("Furnaces", "oven", 0.14, "heat"),
            ("Robot handling", "robots", 0.16, "motion"),
            ("Test and ship", "racks", 0.16, "motion"),
        ],
        14,
        note="US chip plants use {kwh:.0f} kWh a square foot each year. That average takes in old plants and offices, and new ones draw far more, "
        "so Pop Rocks plans at twice that plus a fifth: {ask:.0f} watts a square foot. The newest can go well past it. Ohio's utility is to bring Intel 500 MW for two.",
        motion=3_285 + 19,
        heat=1_113 + 100,
        cold=2_428,
        process=320 + 2_532,
        air=2_971,
        building=628 + 618 + 190 + 11,
        names={"air": "Clean room air"},
    ),
    "electronics": _survey(
        "Electronics assembly",
        "an electronics plant",
        28_801 - 14_215,
        448 - 90,
        [
            ("Parts store", "racks", 0.16, "motion"),
            ("Board lines", "belts", 0.24, "process"),
            ("Solder ovens", "oven", 0.12, "heat"),
            ("Robot assembly", "robots", 0.32, "motion"),
            ("Test and ship", "racks", 0.16, "motion"),
        ],
        10,
        watts=6.1,
        half=(4.2, 8.7),
        plants=66,  # too few never stop, so these are the ones that run three shifts
        motion=2_706 + 82,
        heat=547 + 122,
        cold=1_249,
        process=69 + 3_324,
        air=3_488,
        building=1_595 + 843 + 217 + 344,
    ),
    "robotics": _survey(
        "Robots and machinery",
        "a robot and machinery plant",
        22_442,
        1_018,
        [
            ("Parts store", "racks", 0.16, "motion"),
            ("Machining", "cnc", 0.24, "process"),
            ("Paint and cure", "oven", 0.12, "heat"),
            ("Robot assembly", "robots", 0.32, "motion"),
            ("Test and ship", "racks", 0.16, "motion"),
        ],
        12,
        watts=7.4,
        half=(4.6, 14.4),
        plants=55,
        motion=9_198,
        heat=1_178 + 143,
        cold=775,
        process=66 + 1_062,
        air=4_481,
        building=2_140 + 1_025 + 1_442,
    ),
    "vehicles": _survey(
        "Vehicles and parts",
        "a vehicle plant",
        47_451,
        1_408,
        [
            ("Stamping", "press", 0.18, "motion"),
            ("Weld shop", "robots", 0.28, "process"),
            ("Paint shop", "oven", 0.18, "heat"),
            ("Final assembly", "robots", 0.24, "motion"),
            ("Ship out", "racks", 0.12, "motion"),
        ],
        14,
        watts=9.7,
        half=(6.5, 14.1),
        plants=92,
        motion=19_836 + 694,
        heat=3_401 + 389,
        cold=2_663,
        process=380 + 1_894,
        air=9_218,
        building=5_908 + 1_499 + 173 + 1_396,
    ),
    "metal": _survey(
        "Metal parts",
        "a metal parts plant",
        42_069,
        1_767,
        [
            ("Raw stock", "racks", 0.14, "motion"),
            ("Stamping", "press", 0.2, "motion"),
            ("Machining", "cnc", 0.28, "process"),
            ("Heat treat", "oven", 0.16, "heat"),
            ("Robot finishing", "robots", 0.22, "motion"),
        ],
        12,
        watts=9.0,
        half=(4.9, 13.2),
        plants=101,
        motion=19_312 + 311,
        heat=6_466 + 155,
        cold=922,
        process=782 + 1_751,
        air=6_016,
        building=3_637 + 1_269 + 1_369,
    ),
    "food": _survey(
        "Food",
        "a food plant",
        86_835,
        1_115,
        [
            ("Cold store", "cold", 0.24, "cold"),
            ("Prep lines", "belts", 0.22, "motion"),
            ("Ovens", "oven", 0.16, "heat"),
            ("Robot packing", "robots", 0.2, "motion"),
            ("Ship out", "cold", 0.18, "cold"),
        ],
        11,
        watts=11.6,
        half=(7.2, 17.3),
        plants=207,
        motion=38_630 + 846,
        heat=3_981 + 3_278,
        cold=22_335,
        process=389 + 1_512,
        air=7_132,
        building=4_880 + 1_971 + 335 + 1_546,
    ),
}
# What goes on inside each one, for someone who was only told "a robotics company"
ABOUT = {
    "warehouse": "Robots store and fetch goods on one level, and people pack and ship them.",
    "fulfillment": "Robots store and fetch goods on two to four levels under one roof, the way Amazon does it.",
    "coldstore": "Robots store and fetch frozen goods, with freezers that hardly rest.",
    "cells": "Makes battery cells, in ovens and dry rooms that never stop.",
    "chips": "Makes computer chips in clean rooms.",
    "electronics": "Puts circuit boards and devices together with robots.",
    "robotics": "A factory that builds robots or other machines day and night, from cutting the parts to painting them.",
    "vehicles": "Stamps, welds, paints and assembles vehicles or their parts.",
    "metal": "Stamps and machines metal parts, and finishes them with robots.",
    "food": "Cooks and packs food, with a cold store at both ends.",
}
DEFAULT = {"kind": "cells", "sqft": 2_000_000}
DEFAULT_INDOORS = "robotics"  # what a building that already stands is tried with first
MIN_SQFT, MAX_SQFT = 50_000, 8_500_000  # up to the biggest battery plant there is


def run_watts(kind: str, sqft=SIZE):
    """What a plant takes at its peak, in watts for each square foot, by its size or by an array of sizes."""
    k = KINDS[kind]
    return k["watts"] * (np.clip(sqft, SMALLEST, BIGGEST) / SIZE) ** (-SLOPE if k["plants"] else 0)


def ask_watts(kind: str, sqft=SIZE):
    """Watts a square foot to ask the utility for."""
    return run_watts(kind, sqft) * MARGIN


def ask_mw(kind: str, sqft: float) -> float:
    """The power to ask the utility for, in MW."""
    return float(ask_watts(kind, sqft) * sqft / 1e6)


def tidy(mw: float) -> float:
    return round(float(mw), 3 if mw < 0.1 else 2 if mw < 2 else 1 if mw < 20 else 0)


def sized_by(kind: str) -> tuple[str, ...]:
    """The sources (poprocks/sources.py) behind how much power a kind takes."""
    from_ = {"cells": ("cells", "cell_split"), "warehouse": ("robots", "cbecs"), "fulfillment": ("robots", "cbecs")}
    return from_.get(kind) or (
        ("cbecs",) if kind == "coldstore" else ("visits", "mecs") if KINDS[kind]["plants"] else ("mecs",)
    )


def acres_needed(sqft: float) -> float:
    return sqft / SQFT_PER_ACRE / BUILDING_SHARE


def why(kind: str) -> str:
    k = KINDS[kind]
    if k["note"]:
        return k["note"].format(kwh=k["kwh_sqft"] or 0, ask=ask_watts(kind))
    hours = "run three shifts" if kind == "electronics" else "never stop"
    low, high = k["half"]
    return (
        f"Engineers visited {k['plants']} US plants of this kind that {hours} and wrote down the peak on their power bills. At 200,000 "
        f"square feet the middle one takes {k['watts']:.1f} watts a square foot, and half of them fall between {low:.1f} and {high:.1f}. A bigger "
        f"plant takes less for each square foot. Pop Rocks adds a fifth for the hottest day and motors starting up."
    )


def catalog() -> list[dict]:
    """What the web app needs to size a plant itself while a slider moves: `watts` for each square foot at `size`."""
    return [
        {
            "id": i,
            "name": k["name"],
            "one": k["one"],
            "about": ABOUT[i],
            "watts": round(ask_watts(i), 3),
            "lighter": bool(k["plants"]),
            "height_m": k["height_m"],
            "why": why(i),
        }
        for i, k in KINDS.items()
    ]
