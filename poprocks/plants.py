"""The kinds of factory Pop Rocks can plan, and how much power each one takes.

The electricity numbers come from EIA's Manufacturing Energy Consumption Survey for 2022: yearly use
by industry and what it was used for (table 5.3), and floor space (table 9.1). Dividing the two gives
kWh a square foot. Everything from there to MW is Pop Rocks' own planning rule, spelled out below.
"""
from __future__ import annotations

SOURCE = {"name": "EIA Manufacturing Energy Consumption Survey 2022, tables 5.3 and 9.1", "short": "EIA MECS, 2022",
          "url": "https://www.eia.gov/consumption/manufacturing/data/2022/"}

# The survey averages in every night and weekend a plant sits idle. An automated plant doesn't stop,
# so its running load is planned at twice the yearly average.
RUN_FACTOR = 2.0
# What to ask the utility for: the running load plus a fifth, for the hottest day and motors starting up.
MARGIN = 1.2
# Big factories sit on land about three times their own footprint: yard, docks, storm water, room to grow.
BUILDING_SHARE = 0.3
SQFT_PER_ACRE = 43_560
SQM_PER_SQFT = 0.092903

# What the electricity does. The survey's names on the right.
SYSTEMS = {
    "motion": "Robots and motors",        # machine drive, onsite transportation
    "heat": "Ovens and heat",             # process heating
    "cold": "Process cooling",            # process cooling and refrigeration
    "process": "Process lines",           # electro-chemical and other process use
    "air": "Building air",                # facility HVAC
    "building": "Lights and controls",    # lighting, other facility support and the rest
}


def _kind(name, one, naics, gwh, msqft, stages, height, **uses):
    total = sum(uses.values())
    return {"name": name, "one": one, "naics": naics, "kwh_sqft": gwh / msqft, "height_m": height,
            "shares": {k: uses.get(k, 0) / total for k in SYSTEMS}, "stages": stages}


# gwh and msqft are the industry's yearly electricity (million kWh) and floor space (million square feet).
# `stages` is the order work moves through the building: (what it's called, what stands there, share of the floor,
# which system it draws from). poprocks/layout.py turns it into a floor plan.
KINDS = {
    "robotics": _kind("Robots and machinery", "a robot and machinery plant", "333", 22_442, 1_018, [
        ("Parts store", "racks", 0.16, "motion"), ("Machining", "cnc", 0.24, "process"), ("Paint and cure", "oven", 0.12, "heat"),
        ("Robot assembly", "robots", 0.32, "motion"), ("Test and ship", "racks", 0.16, "motion")], 12,
        motion=9_198, heat=1_178, cold=775, process=66 + 1_062, air=4_481, building=2_140 + 1_025 + 1_442),
    "vehicles": _kind("Vehicles and parts", "a vehicle plant", "336", 47_451, 1_408, [
        ("Stamping", "press", 0.18, "motion"), ("Weld shop", "robots", 0.28, "process"), ("Paint shop", "oven", 0.18, "heat"),
        ("Final assembly", "robots", 0.24, "motion"), ("Ship out", "racks", 0.12, "motion")], 14,
        motion=19_836 + 694, heat=3_401, cold=2_663, process=380 + 1_894, air=9_218, building=5_908 + 1_499 + 173 + 1_396),
    "electronics": _kind("Electronics", "an electronics plant", "334", 28_801, 448, [
        ("Parts store", "racks", 0.14, "motion"), ("Clean rooms", "clean", 0.36, "process"), ("Solder ovens", "oven", 0.12, "heat"),
        ("Robot assembly", "robots", 0.24, "motion"), ("Test and ship", "racks", 0.14, "motion")], 10,
        motion=5_991 + 101, heat=1_660, cold=3_677, process=389 + 5_854, air=6_459, building=2_223 + 1_461 + 407 + 355),
    "batteries": _kind("Batteries and electrical", "a battery and electrical plant", "335", 11_790, 307, [
        ("Materials", "racks", 0.14, "motion"), ("Dry rooms", "clean", 0.24, "process"), ("Drying ovens", "oven", 0.2, "heat"),
        ("Robot assembly", "robots", 0.26, "motion"), ("Test and ship", "racks", 0.16, "process")], 12,
        motion=4_382 + 188, heat=1_482, cold=375, process=984 + 380, air=2_012, building=893 + 239 + 511),
    "food": _kind("Food", "a food plant", "311", 86_835, 1_115, [
        ("Cold store", "cold", 0.24, "cold"), ("Prep lines", "belts", 0.22, "motion"), ("Ovens", "oven", 0.16, "heat"),
        ("Robot packing", "robots", 0.2, "motion"), ("Ship out", "cold", 0.18, "cold")], 11,
        motion=38_630 + 846, heat=3_981, cold=22_335, process=389 + 1_512, air=7_132, building=4_880 + 1_971 + 335 + 1_546),
    "metal": _kind("Metal parts", "a metal parts plant", "332", 42_069, 1_767, [
        ("Raw stock", "racks", 0.14, "motion"), ("Stamping", "press", 0.2, "motion"), ("Machining", "cnc", 0.28, "process"),
        ("Heat treat", "oven", 0.16, "heat"), ("Robot finishing", "robots", 0.22, "motion")], 12,
        motion=19_312 + 311, heat=6_466, cold=922, process=782 + 1_751, air=6_016, building=3_637 + 1_269 + 1_369),
}
DEFAULT = {"kind": "robotics", "sqft": 1_000_000}
MIN_SQFT, MAX_SQFT = 50_000, 4_000_000


def watts_sqft(kind: str) -> float:
    return KINDS[kind]["kwh_sqft"] * 1000 / 8760 * RUN_FACTOR


def ask_mw(kind: str, sqft: float) -> float:
    """The power to ask the utility for, in MW."""
    return tidy(watts_sqft(kind) * sqft / 1e6 * MARGIN)


def tidy(mw: float) -> float:
    return round(float(mw), 1 if mw < 20 else 0)


def acres_needed(sqft: float) -> float:
    return sqft / SQFT_PER_ACRE / BUILDING_SHARE


def why(kind: str) -> str:
    k = KINDS[kind]
    return (f"US plants of this kind use {k['kwh_sqft']:.0f} kWh a square foot each year, or {k['kwh_sqft'] / 8.76:.1f} watts on average. "
            f"That average counts idle nights and weekends, so Pop Rocks plans an automated plant at twice that, "
            f"plus a fifth for the hottest day and motors starting up: {watts_sqft(kind) * MARGIN:.1f} watts a square foot.")


def catalog() -> list[dict]:
    return [{"id": i, "name": k["name"], "one": k["one"], "watts": round(watts_sqft(i) * MARGIN, 3), "height_m": k["height_m"], "why": why(i)} for i, k in KINDS.items()]
