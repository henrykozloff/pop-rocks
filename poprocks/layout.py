"""Turns a kind of factory and its size into a floor plan the blueprint can draw.

Everything is in meters. The building sits at the center: x runs the way work moves through the
plant, from the parts dock to the shipping dock, and z runs from the power yard at the back
(negative) to the front. The result is plain boxes and paths. The drawing happens in
web/src/three/blueprint.ts.
"""

from __future__ import annotations

import math
from collections import deque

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


def rooms(walls: shapely.Polygon, at, wide: float = 0.1) -> list[list[tuple[float, float]]]:
    """Where a strip this wide across the building is all indoors, at each x: pairs of z, back to front."""
    _, z0, _, z1 = walls.bounds
    strips = shapely.box(np.subtract(at, wide / 2), z0 - 1, np.add(at, wide / 2), z1 + 1)
    yards, of = shapely.get_parts(shapely.difference(strips, walls), return_index=True)
    found, reached = [[] for _ in at], [z0 - 1] * len(at)
    # Whatever lies between two pieces of outdoors is a room
    for i, (_, start, _, end) in sorted(
        zip(of.tolist(), shapely.bounds(yards).tolist()), key=lambda y: (y[0], y[1][1])
    ):
        if start - reached[i] > 1:
            found[i].append((reached[i], start))
        reached[i] = max(reached[i], end)
    return found


def keep_off(walls: shapely.Polygon, part: float = 1) -> shapely.Polygon:
    """The floor that is left four meters in from the walls. A narrow building can't spare as much."""
    x0, _, x1, _ = walls.bounds
    return shapely.buffer(walls, -part * min(4, walls.area / (x1 - x0) / 10))


def fill(kind: str, x0: float, x1: float, walls: shapely.Polygon, room: float) -> tuple[list[list[float]], float]:
    """Rows of one machine across a stage, wherever one can stand clear of the walls. Bigger plants get bigger gaps,
    not more boxes: each has at least `room` square meters. Where the full size doesn't fit, it is cut down, gaps and
    all, until one does. Gives the spots and that cut."""
    t = THINGS[kind]
    aisle = min(3, (x1 - x0) / 6)
    for cut in (1, 0.7, 0.5, 0.35, 0.25, 0.15):
        w, d, sx, sz = (t[k] * cut for k in ("w", "d", "sx", "sz"))
        inside = keep_off(walls, cut)
        a, b = max(x0 + aisle, inside.bounds[0]), min(x1 - aisle, inside.bounds[2])
        if w > b - a + aisle:
            continue
        grow = max(1.0, math.sqrt(room / (sx * sz)))
        n = max(1, int((b - a) / (sx * grow)))
        at = a + (b - a) * (np.arange(n) + 0.5) / n
        spots = [
            [round(float(x), 1), round(z0 + (z1 - z0) * (j + 0.5) / m, 1)]
            for x, clear in zip(at, rooms(inside, at, w))
            for z0, z1 in clear
            if z1 - z0 > d
            for m in [max(1, int((z1 - z0) / (sz * grow)))]
            for j in range(m)
        ]
        if spots:
            return spots, cut
    return [], 1


def plan(kind: str, sqft: float) -> dict:
    k = KINDS[kind]
    length, width = footprint(sqft)
    height = k["height_m"]
    x, stages = -length / 2, []
    walls = shapely.box(-length / 2, -width / 2, length / 2, width / 2)
    on_floor = {}
    for _, _, share, system in k["stages"]:
        on_floor[system] = on_floor.get(system, 0) + share
    for name, thing, share, system in k["stages"]:
        x1 = x + length * share
        t = THINGS[thing]
        spots, cut = fill(thing, x, x1, walls, share * length * width * len(k["stages"]) / MAX_THINGS)
        stages.append(
            {
                "name": name,
                "thing": thing,
                "system": system,
                "x0": round(x, 1),
                "x1": round(x1, 1),
                "share": round(share / on_floor[system], 3),  # of that system's power, used here
                "size": [round(t["w"] * cut, 1), t["h"], round(t["d"] * cut, 1)],
                "at": spots,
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

    # Where the power goes. Each feed carries one system's share, so the drawing can size its flow by the hour
    mids = [round((s["x0"] + s["x1"]) / 2, 1) for s in stages]
    ends = [round(side * (length / 2 - 12), 1) for side in (-1, 1)]
    stops = sorted([*mids, *ends], key=abs)
    along = lambda to: (
        [[0, 6, yard_z], [0, bus_y, bus_z]] + [[x, bus_y, bus_z] for x in stops if x * to > 0 and abs(x) <= abs(to)]
    )
    feeds = [
        {
            "system": s["system"],
            "share": s["share"],
            "to": s["name"],
            "path": [*along(mid), [mid, bus_y, round(-back - 8, 1)]],
        }
        for s, mid in zip(stages, mids)
    ]
    # A system no stage runs on still has to go somewhere
    if "cold" not in on_floor:
        feeds.append(
            {"system": "cold", "share": 1, "to": "Chillers", "path": [[0, 6, yard_z], [chillers["x"], 4, yard_z]]}
        )
    if "process" not in on_floor:
        feeds.append({"system": "process", "share": 1, "to": stages[1]["name"], "path": feeds[1]["path"]})
    for end in ends if "air" not in on_floor else ():
        up = [[end, height + 2, bus_z], [end, height + 2, round(end / abs(end) * -back * 0.5, 1)]]
        feeds.append({"system": "air", "share": 0.5, "to": "Air handlers", "path": [*along(end), *up]})
    feeds.append({"system": "building", "share": 1, "to": "Lights and controls", "path": along(ends[0])})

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
        **wired(feeds),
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


def cut_off(shape: shapely.Polygon, area: float) -> shapely.Polygon:
    """The low x end of a shape, cut straight across where the biggest piece of it comes closest to an area."""
    x0, z0, x1, z1 = shape.bounds
    end = lambda x: max(shapely.get_parts(shape.intersection(shapely.box(x0, z0, x, z1))), key=shapely.area)
    low, high = x0, x1
    for _ in range(16):
        x = (low + high) / 2
        low, high = (x, high) if end(x).area < area else (low, x)
    return min(end(high), end(low), key=lambda p: abs(p.area - area))


def bay(outline: shapely.Polygon, part: float) -> shapely.Polygon:
    """One end of a building, for a tenant who takes only `part` of its floor. Nobody leases a sliver, so it is never
    more than three times as deep as it is wide. A straight cut can miss the size where a building has wings, or leave
    a crooked piece, so every side gets a try."""
    whole, turn = square_up(outline)
    want = part * whole.area

    def end(side: int) -> shapely.Polygon:
        shape = spin(whole, side)
        _, z0, _, z1 = shape.bounds
        slab = cut_off(shape, max(want, (z1 - z0) * math.sqrt(want / 3)))
        return spin(cut_off(spin(slab, 90), want), turn - side - 90)

    crooked = lambda p: 1 - p.area / shapely.minimum_rotated_rectangle(p).area
    return min(map(end, (0, 180, 90, 270)), key=lambda p: round(5 * abs(p.area / want - 1) + crooked(p), 2))


def spin(shape, turn: float):
    """Turns a shape around the middle the way three.js turns a group about its y axis."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return shapely.transform(shape, lambda p: np.column_stack([p[:, 0] * c + p[:, 1] * s, p[:, 1] * c - p[:, 0] * s]))


def sprinkle(shape: shapely.Polygon, n: int = 12_000) -> tuple[np.ndarray, np.ndarray]:
    """Points spread evenly over the floor, so any share of the floor is just a share of them."""
    x0, z0, x1, z1 = shape.bounds
    i = np.arange(n)
    x, z = x0 + (x1 - x0) * (i + 0.5) / n, z0 + (z1 - z0) * (i * 0.6180339887 % 1)
    on = shapely.contains_xy(shape, x, z)
    return x[on], z[on]


def covered(far: np.ndarray) -> list[float]:
    """How far from the power room each percent of a floor is covered, from none of it to all of it."""
    return np.quantile(far, np.linspace(0, 1, 101)).round(1).tolist() if len(far) else []


def yard(shape: shapely.Polygon, others: list, supply, need_mw: float, battery_mwh: float) -> tuple[int, dict, dict]:
    """The transformers and the battery, at the spot with the most room along either long side.
    The first number is -1 for the back and 1 for the front."""
    x0, z0, x1, z1 = shape.bounds
    pads = max(1, min(6, math.ceil(need_mw / 2.5)))
    cans = max(2, min(24, math.ceil(battery_mwh / 1.5)))
    gear, store = {"w": 8 * pads + 4, "d": 10}, {"w": 8 * math.ceil(cans / 2) + 2, "d": 14}
    wide = gear["w"] + 18 + store["w"]
    middle, half = (x0 + x1) / 2, (x1 - x0) / 2
    others = [shape, *(o for o in others if o.distance(shape) < wide + 24)]
    best = None
    # A tenant's bay can have the rest of the building in front and behind, so it may slide past the corners
    at = middle + np.linspace(-1, 1, 21) * (half + wide / 2)
    for x, near in zip(at, rooms(shape, np.clip(at, x0 + 1, x1 - 1))):
        for side, wall in ((-1, near[0][0] if near else z0), (1, near[-1][1] if near else z1)):
            for off in (16, 9):  # a narrow alley still holds it close to the wall
                z = wall + side * off
                spot = shapely.box(x - wide / 2, z - 8, x + wide / 2, z + 8)
                hit = shapely.area(shapely.intersection(spot, others)).sum()
                far = math.hypot(x - supply.x, z - supply.y) if supply else 0
                cost = hit * 50 + abs(x - middle) + far * 0.02 + 16 - off
                if best is None or cost < best[0]:
                    best = cost, side, x - wide / 2, z
    _, side, left, z = best
    return (
        side,
        {"x": round(left + gear["w"] / 2, 1), "z": round(z, 1), **gear, "pads": pads},
        {"x": round(left + wide - store["w"] / 2, 1), "z": round(z, 1), **store, "cans": cans},
    )


def wiring(walls: shapely.Polygon, begin: float):
    """Gives a function that finds the way from the yard to any x: along the back wall, and indoors through every
    wing, by the fewest steps from one strip of the floor to the next."""
    for part in (1, 0.5, 0.2, 0):  # as far off the walls as still gets into every wing
        inside = keep_off(walls, part)
        at = np.linspace(inside.bounds[0], inside.bounds[2], 160)
        # Every strip is cut into its rooms, and a room is known by its strip and its place in it
        floor = {(i, j): room for i, strip in enumerate(rooms(inside, at)) for j, room in enumerate(strip)}
        deep = range(1 + max(j for _, j in floor))
        first = min(floor, key=lambda r: (abs(at[r[0]] - begin), r[1]))
        came, line = {first: None}, deque([first])
        while line:
            here = line.popleft()
            back, front = floor[here]
            for there in [(here[0] + side, j) for side in (-1, 1) for j in deep]:
                if there in floor and there not in came and floor[there][0] < front - 1 and floor[there][1] > back + 1:
                    came[there] = here
                    line.append(there)
        if len(came) == len(floor):
            break

    def way(x: float, drop: bool = False) -> list[list[float]]:
        """The corners on the way to the longest room at x, and down to its front if it should drop."""
        last = min(came, key=lambda r: (abs(at[r[0]] - x), floor[r][0] - floor[r][1]))
        steps = [last]
        while came[steps[-1]]:
            steps.append(came[steps[-1]])
        steps.reverse()
        path = [(at[first[0]], floor[first][0])]
        for here, there in zip(steps, steps[1:]):
            (px, pz), hx = path[-1], at[here[0]]
            x, z = (hx + at[there[0]]) / 2, max(floor[here][0], floor[there][0])
            if abs(z - pz) > 3 * abs(x - px):  # the wall steps in or out here, so it turns a corner
                path += [(hx, pz), (hx, z)]
            path.append((x, z))
        end, z = at[last[0]], path[-1][1]
        path += [(end, z), (end, max(z, floor[last][1] - 2) if drop else z)]
        return [[float(vx), float(vz)] for vx, vz in path]

    return way


def one_line(feeds: list[dict]) -> list[dict]:
    """The feeds' paths laid over each other as real wiring is: one run in from the yard, one along the wall and a
    branch wherever something is fed. Each stretch says which feeds pass through it, so nothing is drawn twice."""
    wires = []

    def follow(here: tuple, path: list, step: int, going: list[int]) -> None:
        """Goes on from a point for as long as every feed takes the same way, then splits."""
        while True:
            ways = {}
            for i in going:
                if step < len(feeds[i]["path"]):
                    ways.setdefault(tuple(feeds[i]["path"][step]), []).append(i)
            if len(ways) != 1 or len(next(iter(ways.values()))) < len(going):
                break
            here = next(iter(ways))
            path, step = [*path, here], step + 1
        if len(path) > 1:
            wires.append({"path": straight(path), "feeds": going})
        for there, some in ways.items():
            follow(there, [here, there], step + 1, some)

    start = tuple(feeds[0]["path"][0])
    follow(start, [start], 1, list(range(len(feeds))))
    return wires


def wired(feeds: list[dict]) -> dict:
    return {"feeds": [{k: f[k] for k in ("system", "share", "to")} for f in feeds], "wires": one_line(feeds)}


def straight(path: list[tuple]) -> list[list[float]]:
    """The same line without the points it doesn't turn at."""
    kept = [path[0]]
    for here, there in zip(path[1:], path[2:]):
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = kept[-1], here, there
        flat = shapely.LineString([(ax, az), (cx, cz)]).distance(shapely.Point(bx, bz)) < 0.25 and ay == by == cy
        if not flat:
            kept.append(here)
    return [[round(v, 1) for v in p] for p in [*kept, path[-1]]]


def fit(
    kind: str, outline: shapely.Polygon, height: float, neighbors: list, supply, need_mw: float, battery_mwh: float
):
    """A floor plan inside a real building's walls. The walls are real. What stands between them is an example.
    Returns the plan and how far to turn it, with the power yard on the clearer long side."""
    shape, turn = square_up(outline)
    k = KINDS[kind]
    toward = spin(shapely.Point(supply), -turn) if supply else None
    side, substation, battery = yard(shape, [spin(n, -turn) for n in neighbors], toward, need_mw, battery_mwh)
    if side > 0:  # the drawing always keeps its yard at the back, so turn the whole thing around instead
        shape, turn = spin(shape, 180), turn + 180
        for box in (substation, battery):
            box.update(x=-box["x"], z=-box["z"])
    x0, z0, x1, z1 = shape.bounds

    # Stages take their share of the real floor, whatever its shape
    x, z = sprinkle(shape)
    far = np.hypot(x - substation["x"], z - substation["z"])
    edges = [x0, *np.quantile(x, np.cumsum([s[2] for s in k["stages"][:-1]])), x1]
    walls = [[], *rooms(shape, edges[1:-1])]
    mids = [(a + b) / 2 for a, b in zip(edges, edges[1:])]
    on_floor = {}
    for _, _, share, system in k["stages"]:
        on_floor[system] = on_floor.get(system, 0) + share
    stages = []
    for (name, thing, share, system), a, b, wall, middle in zip(
        k["stages"], edges, edges[1:], walls, rooms(shape, mids)
    ):
        t = THINGS[thing]
        spots, cut = fill(thing, a, b, shape, share * shape.area * len(k["stages"]) / MAX_THINGS)
        front = middle[-1][1] if middle else z1
        stages.append(
            {
                "name": name,
                "thing": thing,
                "system": system,
                "x0": round(a, 1),
                "x1": round(b, 1),
                "share": round(share / on_floor[system], 3),
                "size": [round(t["w"] * cut, 1), round(min(t["h"], height - 1.5), 1), round(t["d"] * cut, 1)],
                "at": spots,
                "reach": covered(far[(x >= a) & (x <= b)]),
                "wall": np.round(wall, 1).tolist(),
                "front": round(front, 1),
                # The name stands clear of every wall near it
                "clear": round(max(front, z[(x > a - 14) & (x < b + 14)].max()), 1),
            }
        )

    # The main run follows the back wall from the yard, then drops down the middle of each stage
    way, top = wiring(shape, substation["x"]), round(height - 1.2, 1)
    run = lambda to, drop=False: [
        [substation["x"], 3, substation["z"]],
        *([vx, top, vz] for vx, vz in way(to, drop)),
    ]
    feeds = [
        {"system": s["system"], "share": s["share"], "to": s["name"], "path": run(m, drop=True)}
        for s, m in zip(stages, mids)
    ]
    for system in ("cold", "process"):
        if system not in on_floor:
            feeds.append({"system": system, "share": 1, "to": stages[1]["name"], "path": feeds[1]["path"]})
    if "air" not in on_floor:
        for end in (x0 + 8, x1 - 8):
            *path, (x, _, z) = run(end)
            up = [[x, top, z], [x, round(height + 1.5, 1), z]]
            feeds.append({"system": "air", "share": 0.5, "to": "Air handlers", "path": [*path, *up]})
    feeds.append({"system": "building", "share": 1, "to": "Lights and controls", "path": run(x0 + 8)})
    # Where the power stops, the lights of a plain warehouse stay on, whatever the kind
    feeds = [f for f in feeds if k["shares"][f["system"]] > 0 or f["system"] == "building"]
    # The page draws each unit on the roof 9 by 5 meters, and all of it has to stand on the building
    n = max(2, int((x1 - x0) // 36))
    along = x0 + (x1 - x0) * (np.arange(n) + 0.5) / n
    roof = [
        [round(float(at), 1), round(a + (b - a) * f, 1)]
        for at, clear in zip(along, rooms(shape, along, 9))
        for a, b in clear
        if b - a > 5
        for f in ((0.3, 0.7) if b - a > 50 else (0.5,))
    ]
    return {
        "length": round(x1 - x0, 1),
        "width": round(z1 - z0, 1),
        "height": round(height, 1),
        "bay": BAY,
        "outline": np.round(shapely.get_coordinates(shape), 1).tolist(),
        "reach": covered(far),
        "stages": stages,
        **wired(feeds),
        "substation": substation,
        "battery": battery,
        "chillers": None,
        "hvac": roof,
        "docks": {"in": [], "out": []},
        "solar": {"share": ROOF_SHARE, "panel": PANEL},
    }, round(turn, 2) % 360
