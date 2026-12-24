"""Turns a kind of factory and its size into a floor plan the blueprint can draw.

Everything is in meters. The building sits at the center: x runs the way work moves through the
plant, from the parts dock to the shipping dock, and z runs from the power yard at the back
(negative) to the front. The result is plain boxes and paths. The drawing happens in
web/src/three/blueprint.ts.
"""

from __future__ import annotations

import math

import numpy as np
import shapely

from poprocks.energy import PANEL, ROOF_SHARE
from poprocks.plants import KINDS, SQM_PER_SQFT

BAY = 12  # column spacing
RATIO = 1.8  # length to width
MAX_THINGS = 900  # equipment boxes in one building, so a huge plant still draws fast
YARD = 34  # depth of the power yard behind the building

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


def crossings(paths: list, x: np.ndarray, z: np.ndarray, half_x: float, half_z: float) -> np.ndarray:
    """For a building tried at many spots at once: does any of these paths run through it?"""
    seg = [(a, b) for p in paths for a, b in zip(p[:-1], p[1:])]
    if not seg:
        return np.zeros(len(x), bool)
    a, b = (np.array([s[i] for s in seg], float).T[:, None, :] for i in (0, 1))  # x and z, one column a segment
    enter, leave = np.zeros((len(x), len(seg))), np.ones((len(x), len(seg)))
    for start, end, mid, half in ((a[0], b[0], x, half_x), (a[1], b[1], z, half_z)):
        run = np.where(end == start, 1e-9, end - start)
        t0, t1 = (mid[:, None] - half - start) / run, (mid[:, None] + half - start) / run
        enter, leave = np.maximum(enter, np.minimum(t0, t1)), np.minimum(leave, np.maximum(t0, t1))
    return (enter < leave).any(1)


def place(kind_plan: dict, around: dict, side: float, supply: tuple[float, float] | None) -> dict:
    """Slides the building inside its square of open land until it is clear of the wires, rail and roads that
    really run there, and turns its power yard to face the substation. Says what it still crosses, if anything."""
    turn = round(math.atan2(-supply[0], -supply[1]) / (math.pi / 2)) * 90 if supply else 0
    best = None
    for extra in (0, 90):
        long, deep = kind_plan["length"] / 2 + 25, kind_plan["width"] / 2 + YARD + 15
        half_x, half_z = (long, deep) if (turn + extra) % 180 == 0 else (deep, long)
        steps = lambda half: np.linspace(-1, 1, 21) * max(side / 2 - half, 0)
        x, z = (g.ravel() for g in np.meshgrid(steps(half_x), steps(half_z)))
        hits = {
            name: crossings(paths, x, z, half_x, half_z)
            for name, paths in (
                ("a freeway", around["highways"]),
                ("a rail line", around["rail"]),
                ("a power line", [w["path"] for w in around["lines"]]),
            )
        }
        cost = sum(5000 * h for h in hits.values()) + np.hypot(x, z) + extra * 5
        i = int(cost.argmin())
        if best is None or cost[i] < best[0]:
            best = (
                cost[i],
                {
                    "x": float(x[i]),
                    "z": float(z[i]),
                    "turn": (turn + extra) % 360,
                    "crosses": [n for n, h in hits.items() if h[i]],
                },
            )
    return best[1]


def fill(kind: str, x0: float, x1: float, depth: float, budget: int) -> list[list[float]]:
    """Rows of one machine across a stage, spread out evenly. Bigger plants get bigger gaps, not more boxes."""
    t = THINGS[kind]
    wide, deep = max(x1 - x0 - 6, 1), max(depth - 14, 1)  # a sliver of a stage still counts, even with nothing in it
    grow = max(1.0, math.sqrt((wide / t["sx"]) * (deep / t["sz"]) / budget))
    nx, nz = max(1, int(wide / (t["sx"] * grow))), max(1, int(deep / (t["sz"] * grow)))
    return [
        [round(x0 + 3 + wide * (i + 0.5) / nx, 1), round(-depth / 2 + 7 + deep * (j + 0.5) / nz, 1)]
        for i in range(nx)
        for j in range(nz)
    ]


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
        stages.append(
            {
                "name": name,
                "thing": thing,
                "system": system,
                "x0": round(x, 1),
                "x1": round(x1, 1),
                "share": round(share / on_floor[system], 3),  # of that system's power, used here
                "size": [t["w"], t["h"], t["d"]],
                "at": fill(thing, x, x1, width, budget),
            }
        )
        x = x1

    back = -width / 2
    yard_z = back - YARD / 2 - 6
    # The power yard sits behind the middle: the plant's own substation, the battery, then the chillers
    substation = {"x": 0, "z": yard_z, "w": 44, "d": YARD - 6}
    battery = {"x": 0 + 22 + 10 + 20, "z": yard_z, "w": 40, "d": 22}
    chillers = {"x": -(22 + 10 + 16), "z": yard_z, "w": 32, "d": 18}
    bus_y, bus_z = height - 1.5, back + 4
    hvac = [
        [round(-length / 2 + length * (i + 0.5) / n, 1), round(z, 1)]
        for n in [max(3, length // 40)]
        for i in range(n)
        for z in (back * 0.5, -back * 0.5)
    ]

    # Where the power goes. Each path carries one system's share, so the drawing can size its flow by the hour
    feeds = [
        {
            "system": s["system"],
            "share": s["share"],
            "to": s["name"],
            "path": [
                [0, 6, yard_z],
                [0, bus_y, bus_z],
                [mid := round((s["x0"] + s["x1"]) / 2, 1), bus_y, bus_z],
                [mid, bus_y, round(-back - 8, 1)],
            ],
        }
        for s in stages
    ]
    # A system no stage runs on still has to go somewhere
    if "cold" not in on_floor:
        feeds.append(
            {"system": "cold", "share": 1, "to": "Chillers", "path": [[0, 4, yard_z], [chillers["x"], 4, yard_z]]}
        )
    if "process" not in on_floor:
        feeds.append({"system": "process", "share": 1, "to": stages[1]["name"], "path": feeds[1]["path"]})
    for side in (-1, 1):
        feeds.append(
            {
                "system": "air",
                "share": 0.5,
                "to": "Air handlers",
                "path": [
                    [0, 6, yard_z],
                    [0, height + 2, back],
                    [0, height + 2, round(side * -back * 0.5, 1)],
                    [round(side * (length / 2 - 12), 1), height + 2, round(side * -back * 0.5, 1)],
                ],
            }
        )
    feeds.append(
        {
            "system": "building",
            "share": 1,
            "to": "Lights and controls",
            "path": [
                [0, 6, yard_z],
                [0, bus_y - 2, bus_z],
                [round(-length / 2 + 6, 1), bus_y - 2, bus_z],
                [round(-length / 2 + 6, 1), bus_y - 2, round(-back - 6, 1)],
            ],
        }
    )

    feeds = [f for f in feeds if k["shares"][f["system"]] > 0]
    docks = max(4, min(28, round(sqft / 25_000)))
    dock = lambda side: [
        [round(side * (length / 2 + 9), 1), round(-width / 2 + 10 + (width - 20) * (i + 0.5) / docks, 1)]
        for i in range(docks)
    ]
    return {
        "length": length,
        "width": width,
        "height": height,
        "bay": BAY,
        "stages": stages,
        "feeds": feeds,
        "substation": substation,
        "battery": battery,
        "chillers": chillers if k["shares"]["cold"] > 0 else None,
        "hvac": hvac,
        "docks": {"in": dock(-1), "out": dock(1)},
        "solar": {"share": ROOF_SHARE, "panel": PANEL},
    }


# ---------- a building that already stands ----------


def square_up(outline: shapely.Polygon) -> tuple[shapely.Polygon, float]:
    """The outline turned so its long side runs along x, and the turn that puts it back, in degrees."""
    box = shapely.minimum_rotated_rectangle(outline)
    c = shapely.get_coordinates(box)
    long = max((c[1] - c[0], c[2] - c[1]), key=lambda s: math.hypot(*s)) if len(c) > 3 else np.array([1.0, 0.0])
    turn = -math.degrees(math.atan2(long[1], long[0]))
    return spin(outline, -turn), turn


def bay(outline: shapely.Polygon, part: float) -> shapely.Polygon:
    """One end of a building, for a tenant who takes only `part` of its floor."""
    shape, turn = square_up(outline)
    x0, z0, x1, z1 = shape.bounds
    low, high = x0, x1
    for _ in range(30):
        x = (low + high) / 2
        low, high = (x, high) if shape.intersection(shapely.box(x0, z0, x, z1)).area < part * shape.area else (low, x)
    piece = shape.intersection(shapely.box(x0, z0, high, z1))
    biggest = max(getattr(piece, "geoms", [piece]), key=lambda g: g.area)
    return spin(shapely.Polygon(biggest.exterior), turn)


def spin(shape, turn: float):
    """Turns a shape around the middle the way three.js turns a group about its y axis."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return shapely.transform(shape, lambda p: np.column_stack([p[:, 0] * c + p[:, 1] * s, p[:, 1] * c - p[:, 0] * s]))


def runs(shape, x: float) -> list[list[float]]:
    """Where a line across the building at x is indoors: pairs of z, back to front."""
    z0, z1 = shape.bounds[1] - 1, shape.bounds[3] + 1
    cut = shape.intersection(shapely.LineString([(x, z0), (x, z1)]))
    parts = [g for g in getattr(cut, "geoms", [cut]) if g.geom_type == "LineString" and g.length > 1]
    return sorted([round(g.bounds[1], 1), round(g.bounds[3], 1)] for g in parts)


def fit(
    kind: str, outline: shapely.Polygon, height: float, neighbors: list, supply, need_mw: float, battery_mwh: float
):
    """A floor plan inside a real building's walls. The walls are real. What stands between them is an example.
    Returns the plan and how far to turn it, with the power yard on the clearer long side."""
    shape, turn = square_up(outline)
    k = KINDS[kind]
    x0, z0, x1, z1 = shape.bounds
    trucks = [spin(n, -turn) for n in neighbors]
    pads = max(1, min(6, math.ceil(need_mw / 2.5)))
    cans = max(2, min(24, math.ceil(battery_mwh / 1.5)))
    yard = {"w": 8 * pads + 4, "d": 10}
    store = {"w": 8 * math.ceil(cans / 2) + 2, "d": 14}
    wide = yard["w"] + 8 + store["w"]
    toward = spin(shapely.Point(supply), -turn) if supply else None

    # Try the power yard all along both long sides, and keep the spot with the most room
    best = None
    for side in (-1, 1):
        for at in np.linspace(x0 + wide / 2, x1 - wide / 2, 9) if x1 - x0 > wide else [(x0 + x1) / 2]:
            near = runs(shape, at) or [[z0, z1]]
            wall = near[0][0] if side < 0 else near[-1][1]
            z = wall + side * 16
            spot = shapely.box(at - wide / 2, z - 8, at + wide / 2, z + 8)
            hit = spot.intersection(shape).area + sum(spot.intersection(n).area for n in trucks)
            far = math.hypot(at - toward.x, z - toward.y) if toward else 0
            cost = hit * 50 + abs(at - (x0 + x1) / 2) + far * 0.02
            if best is None or cost < best[0]:
                best = (cost, side, at, z)
    _, side, at, z = best
    if side > 0:  # the drawing always keeps its yard at the back, so turn the whole thing around instead
        shape, turn, at, z = spin(shape, 180), turn + 180, -at, -z
        x0, z0, x1, z1 = shape.bounds
    left = at - wide / 2
    substation = {"x": round(left + yard["w"] / 2, 1), "z": round(z, 1), **yard, "pads": pads}
    battery = {"x": round(left + wide - store["w"] / 2, 1), "z": round(z, 1), **store, "cans": cans}

    # Stages take their share of the real floor, whatever its shape
    steps = np.linspace(x0, x1, 240)
    depth = np.array([sum(b - a for a, b in runs(shape, x)) for x in (steps[:-1] + steps[1:]) / 2])
    filled = np.r_[0, np.cumsum(depth)] / max(depth.sum(), 1e-9)
    edges = np.interp(np.cumsum([0, *(s[2] for s in k["stages"])]), filled, steps)
    inside = shapely.buffer(shape, -4)
    shapely.prepare(inside)
    on_floor = {}
    for _, _, share, system in k["stages"]:
        on_floor[system] = on_floor.get(system, 0) + share
    budget = MAX_THINGS // len(k["stages"]) * (x1 - x0) * (z1 - z0) / shape.area
    stages = []
    for (name, thing, share, system), a, b in zip(k["stages"], edges[:-1], edges[1:]):
        t = THINGS[thing]
        tall = min(t["h"], height - 1.5)
        spots = fill(thing, a, b, z1 - z0, budget)
        mid = (z0 + z1) / 2
        half_w, half_d = t["w"] / 2, t["d"] / 2
        ok = [
            [x, round(z + mid, 1)]
            for x, z in spots
            if inside.contains(shapely.box(x - half_w, z + mid - half_d, x + half_w, z + mid + half_d))
        ]
        stages.append(
            {
                "name": name,
                "thing": thing,
                "system": system,
                "x0": round(a, 1),
                "x1": round(b, 1),
                "share": round(share / on_floor[system], 3),
                "size": [t["w"], round(tall, 1), t["d"]],
                "at": ok,
                "wall": runs(shape, a) if stages else [],
                "front": (runs(shape, (a + b) / 2) or [[z0, z1]])[-1][1],
                # The name stands clear of every wall near it
                "clear": max((runs(shape, x) or [[z0, z0]])[-1][1] for x in np.linspace(a - 14, b + 14, 9)),
            }
        )

    # The main run follows the back wall from the yard, then drops down the middle of each stage
    top = round(height - 1.2, 1)
    mids = [round((s["x0"] + s["x1"]) / 2, 1) for s in stages]
    begin = substation["x"]

    def run(x: float, y: float, drop: bool = False) -> list[list[float]]:
        way, room = [], None
        for v in np.linspace(begin, x, max(2, int(abs(x - begin) / 2) + 1)):
            rooms = runs(shape, v) or [[z0, z1]]
            # A courtyard splits the floor in two, and the run stays in the part it is in
            room = next((r for r in rooms if room and r[0] < room[1] - 4 and r[1] > room[0] + 4), rooms[0])
            way.append((round(float(v), 1), round(room[0] + 3, 1)))
        line = way[:1]
        for (ax, az), (bx, bz) in zip(way, way[1:]):
            if abs(az - bz) > 3 * abs(ax - bx):  # the wall steps in or out here, so the run turns a corner indoors
                line.append((ax, bz) if bz > az else (bx, az))
            line.append((bx, bz))
        line = shapely.get_coordinates(shapely.simplify(shapely.LineString(line), 0.5)).round(1).tolist()
        if drop:
            line.append([line[-1][0], round(max(room[1] - 6, line[-1][1]), 1)])
        return [[begin, 3, substation["z"]], *([vx, y, vz] for vx, vz in line)]

    feeds = [
        {
            "system": s["system"],
            "share": s["share"],
            "to": s["name"],
            "path": run(m, top, drop=True),
        }
        for s, m in zip(stages, mids)
    ]
    for system in ("cold", "process"):
        if system not in on_floor:
            feeds.append({"system": system, "share": 1, "to": stages[1]["name"], "path": feeds[1]["path"]})
    ends = (round(x0 + 8, 1), round(x1 - 8, 1))
    for x in ends:
        feeds.append({"system": "air", "share": 0.5, "to": "Air handlers", "path": run(x, round(height + 1.5, 1))})
    feeds.append(
        {"system": "building", "share": 1, "to": "Lights and controls", "path": run(ends[0], round(top - 1.5, 1))}
    )
    n = max(2, int((x1 - x0) // 36))
    roof = [
        [round(x, 1), round(a + (b - a) * f, 1)]
        for x in x0 + (x1 - x0) * (np.arange(n) + 0.5) / n
        for a, b in runs(shape, x)
        for f in ((0.3, 0.7) if b - a > 50 else (0.5,))
    ]
    return {
        "length": round(x1 - x0, 1),
        "width": round(z1 - z0, 1),
        "height": round(height, 1),
        "bay": BAY,
        "outline": np.round(shapely.get_coordinates(shape), 1).tolist(),
        "stages": stages,
        "feeds": [f for f in feeds if k["shares"][f["system"]] > 0],
        "substation": substation,
        "battery": battery,
        "chillers": None,
        "hvac": roof,
        "docks": {"in": [], "out": []},
        "solar": {"share": ROOF_SHARE, "panel": PANEL},
    }, round(turn, 2) % 360
