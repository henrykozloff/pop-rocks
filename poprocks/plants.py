"""The kinds of factory Pop Rocks can plan, and how much power each one takes.

Most of it comes from EIA's Manufacturing Energy Consumption Survey for 2022: yearly electricity by
industry and what it was used for (table 5.3), and floor space (table 9.1). Dividing the two gives
kWh a square foot. Everything from there to MW is Pop Rocks' own planning rule, spelled out below.
Battery cells are too new for the survey, so they come from the loads two real plants asked for.
Warehouses come from EIA's survey of commercial buildings for 2018 (tables C22 and E6).
"""

from __future__ import annotations

# The survey averages in every night and weekend a plant sits idle. An automated plant doesn't stop,
# so its running load is planned at twice the yearly average.
RUN_FACTOR = 2.0
# What to ask the utility for: the running load plus a fifth, for the hottest day and motors starting up.
MARGIN = 1.2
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


def _kind(name, one, stages, height, uses, kwh_sqft=None, ask_watts=None, note="", names=None):
    total = sum(uses.values())
    return {
        "name": name,
        "one": one,
        "stages": stages,
        "height_m": height,
        "kwh_sqft": kwh_sqft,
        "ask_watts": ask_watts,
        "note": note,
        "shares": {k: uses.get(k, 0) / total for k in SYSTEMS},
        "systems": {**SYSTEMS, **(names or {})},
    }


def _survey(name, one, gwh, msqft, stages, height, note="", names=None, **uses):
    """An industry the survey covers: its yearly electricity in million kWh, floor space in million square feet,
    and the same electricity split by what it was used for."""
    return _kind(name, one, stages, height, uses, kwh_sqft=gwh / msqft, note=note, names=names)


# `stages` is the order work moves through the building: (what it's called, what stands there, share of the floor,
# which system it draws from). poprocks/layout.py turns it into a floor plan.
KINDS = {
    # Nobody publishes robot warehouses apart from ordinary ones, so this is where the busiest quarter of distribution
    # centers starts: 7.8 kWh. An ordinary warehouse's air (2.5) and lights and controls (1.8) stay, and the rest moves goods.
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
        {"motion": 3.5, "air": 2.5, "building": 1.8},
        kwh_sqft=7.8,
        note="No public survey separates robot warehouses from ordinary ones. The busiest quarter of US distribution centers starts at "
        "{kwh:.1f} kWh a square foot a year, so Pop Rocks plans at twice that, for running day and night, plus a fifth for the "
        "hottest day: {ask:.1f} watts a square foot. The survey is EIA CBECS, 2018.",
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
        note="US refrigerated warehouses use {kwh:.1f} kWh a square foot a year. Pop Rocks plans at twice that, for the busiest hours, "
        "plus a fifth for the hottest day: {ask:.1f} watts a square foot. Freezers hardly rest, so this one leans high. The survey is EIA CBECS, 2018.",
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
        ask_watts=(250 + 260) / (4.7 + 8.5),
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
        motion=9_198,
        heat=1_178,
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
        motion=19_836 + 694,
        heat=3_401,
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
        motion=19_312 + 311,
        heat=6_466,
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
        motion=38_630 + 846,
        heat=3_981,
        cold=22_335,
        process=389 + 1_512,
        air=7_132,
        building=4_880 + 1_971 + 335 + 1_546,
    ),
}
DEFAULT = {"kind": "cells", "sqft": 2_000_000}
DEFAULT_INDOORS = "robotics"  # what a building that already stands is tried with first
MIN_SQFT, MAX_SQFT = 50_000, 8_500_000  # up to the biggest battery plant there is


def ask_watts(kind: str) -> float:
    """Watts a square foot to ask the utility for."""
    k = KINDS[kind]
    return k["ask_watts"] or k["kwh_sqft"] * 1000 / 8760 * RUN_FACTOR * MARGIN


def ask_mw(kind: str, sqft: float) -> float:
    """The power to ask the utility for, in MW."""
    return ask_watts(kind) * sqft / 1e6


def tidy(mw: float) -> float:
    return round(float(mw), 2 if mw < 2 else 1 if mw < 20 else 0)


def sized_by(kind: str) -> tuple[str, ...]:
    """The sources (poprocks/sources.py) behind how much power a kind takes."""
    return {"cells": ("cells", "cell_split"), "warehouse": ("cbecs",), "coldstore": ("cbecs",)}.get(kind, ("mecs",))


def acres_needed(sqft: float) -> float:
    return sqft / SQFT_PER_ACRE / BUILDING_SHARE


def why(kind: str) -> str:
    k, ask = KINDS[kind], ask_watts(kind)
    if k["note"]:
        return k["note"].format(kwh=k["kwh_sqft"] or 0, ask=ask)
    return (
        f"US plants of this kind use {k['kwh_sqft']:.0f} kWh a square foot each year, or {k['kwh_sqft'] / 8.76:.1f} watts on average. "
        f"That average counts idle nights and weekends, so Pop Rocks plans an automated plant at twice that, "
        f"plus a fifth for the hottest day and motors starting up: {ask:.1f} watts a square foot. The survey is EIA MECS, 2022."
    )


def catalog() -> list[dict]:
    return [
        {
            "id": i,
            "name": k["name"],
            "one": k["one"],
            "watts": round(ask_watts(i), 3),
            "height_m": k["height_m"],
            "why": why(i),
        }
        for i, k in KINDS.items()
    ]
