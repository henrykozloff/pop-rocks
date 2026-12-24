"""Turns a kind of factory and its size into a floor plan the blueprint can draw.

Everything is in meters. The building sits at the center: x runs the way work moves through the
plant, from the parts dock to the shipping dock, and z runs from the power yard at the back
(negative) to the front. The result is plain boxes and paths. The drawing happens in
web/src/three/blueprint.ts.
"""
from __future__ import annotations

import math

from poprocks.energy import PANEL, ROOF_SHARE
from poprocks.plants import KINDS, SQM_PER_SQFT

BAY = 12                # column spacing
RATIO = 1.8             # length to width
MAX_THINGS = 900        # equipment boxes in one building, so a huge plant still draws fast
YARD = 34               # depth of the power yard behind the building

# What stands on the floor: footprint and height of one, and the room it takes with its aisle
THINGS = {
    "racks": {"w": 2.6, "d": 16, "h": 9, "sx": 6, "sz": 20},
    "cnc": {"w": 5, "d": 3.4, "h": 2.8, "sx": 10, "sz": 9},
    "press": {"w": 7, "d": 5, "h": 8, "sx": 14, "sz": 14},
    "oven": {"w": 5.5, "d": 26, "h": 4.5, "sx": 12, "sz": 32},
    "robots": {"w": 6, "d": 6, "h": 3.4, "sx": 11, "sz": 11},
    "clean": {"w": 14, "d": 14, "h": 4.2, "sx": 18, "sz": 18},
    "cold": {"w": 11, "d": 18, "h": 8, "sx": 15, "sz": 23},
    "belts": {"w": 2, "d": 24, "h": 1.6, "sx": 6, "sz": 28},
}


def snap(m: float) -> int:
    return max(2, round(m / BAY)) * BAY


def footprint(sqft: float) -> tuple[int, int]:
    area = sqft * SQM_PER_SQFT
    width = snap(math.sqrt(area / RATIO))
    return snap(area / width), width


def fill(kind: str, x0: float, x1: float, depth: float, budget: int) -> list[list[float]]:
    """Rows of one machine across a stage, spread out evenly. Bigger plants get bigger gaps, not more boxes."""
    t = THINGS[kind]
    wide, deep = x1 - x0 - 6, depth - 14
    grow = max(1.0, math.sqrt((wide / t["sx"]) * (deep / t["sz"]) / budget))
    nx, nz = max(1, int(wide / (t["sx"] * grow))), max(1, int(deep / (t["sz"] * grow)))
    return [[round(x0 + 3 + wide * (i + 0.5) / nx, 1), round(-depth / 2 + 7 + deep * (j + 0.5) / nz, 1)] for i in range(nx) for j in range(nz)]


def plan(kind: str, sqft: float) -> dict:
    k = KINDS[kind]
    length, width = footprint(sqft)
    height = k["height_m"]
    x, stages = -length / 2, []
    budget = MAX_THINGS // len(k["stages"])
    on_floor = {}
    for _, _, share, system in k["stages"]:
        on_floor[system] = on_floor.get(system, 0) + share
    for name, thing, share, system in k["stages"]:
        x1 = x + length * share
        t = THINGS[thing]
        stages.append({"name": name, "thing": thing, "system": system, "x0": round(x, 1), "x1": round(x1, 1),
                       "share": round(share / on_floor[system], 3),       # of that system's power, used here
                       "size": [t["w"], t["h"], t["d"]], "at": fill(thing, x, x1, width, budget)})
        x = x1

    back = -width / 2
    yard_z = back - YARD / 2 - 6
    # The power yard sits behind the middle: the plant's own substation, the battery, then the chillers
    substation = {"x": 0, "z": yard_z, "w": 44, "d": YARD - 6}
    battery = {"x": 0 + 22 + 10 + 20, "z": yard_z, "w": 40, "d": 22}
    chillers = {"x": -(22 + 10 + 16), "z": yard_z, "w": 32, "d": 18}
    bus_y, bus_z = height - 1.5, back + 4
    hvac = [[round(-length / 2 + length * (i + 0.5) / n, 1), round(z, 1)] for n in [max(3, length // 40)] for i in range(n) for z in (back * 0.5, -back * 0.5)]

    # Where the power goes. Each path carries one system's share, so the drawing can size its flow by the hour
    feeds = [{"system": s["system"], "share": s["share"], "to": s["name"],
              "path": [[0, 6, yard_z], [0, bus_y, bus_z], [mid := round((s["x0"] + s["x1"]) / 2, 1), bus_y, bus_z], [mid, bus_y, round(-back - 8, 1)]]} for s in stages]
    if "cold" not in on_floor:
        feeds.append({"system": "cold", "share": 1, "to": "Chillers", "path": [[0, 4, yard_z], [chillers["x"], 4, yard_z]]})
    if "process" not in on_floor:
        feeds.append({"system": "process", "share": 1, "to": stages[1]["name"], "path": feeds[1]["path"]})
    for side in (-1, 1):
        feeds.append({"system": "air", "share": 0.5, "to": "Air handlers",
                      "path": [[0, 6, yard_z], [0, height + 2, back], [0, height + 2, round(side * -back * 0.5, 1)], [round(side * (length / 2 - 12), 1), height + 2, round(side * -back * 0.5, 1)]]})
    feeds.append({"system": "building", "share": 1, "to": "Lights and controls",
                  "path": [[0, 6, yard_z], [0, bus_y - 2, bus_z], [round(-length / 2 + 6, 1), bus_y - 2, bus_z], [round(-length / 2 + 6, 1), bus_y - 2, round(-back - 6, 1)]]})

    docks = max(4, min(28, round(sqft / 25_000)))
    dock = lambda side: [[round(side * (length / 2 + 9), 1), round(-width / 2 + 10 + (width - 20) * (i + 0.5) / docks, 1)] for i in range(docks)]
    return {"length": length, "width": width, "height": height, "bay": BAY, "stages": stages, "feeds": feeds,
            "substation": substation, "battery": battery, "chillers": chillers, "hvac": hvac,
            "docks": {"in": dock(-1), "out": dock(1)},
            "solar": {"share": ROOF_SHARE, "panel": PANEL}, "machines": sum(len(s["at"]) for s in stages)}
