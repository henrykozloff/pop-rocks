"""The blueprint's floor plan, in meters from the middle of the building."""

from collections import Counter

import numpy as np
import pytest
import shapely

from poprocks import layout
from poprocks.plants import KINDS, MAX_SQFT, MIN_SQFT, SQM_PER_SQFT


@pytest.mark.parametrize("sqft", [MIN_SQFT, 1_000_000, MAX_SQFT])
@pytest.mark.parametrize("kind", KINDS)
def test_everything_fits_inside_the_walls(kind, sqft):
    plan = layout.plan(kind, sqft)
    L, W = plan["length"], plan["width"]
    assert L * W == pytest.approx(sqft * SQM_PER_SQFT, rel=0.15)
    stages = plan["stages"]
    assert (stages[0]["x0"], stages[-1]["x1"]) == (pytest.approx(-L / 2), pytest.approx(L / 2))
    for a, b in zip(stages, stages[1:]):
        assert a["x1"] == b["x0"]  # no gap and no overlap between stages
    for s in stages:
        for x, z in s["at"]:
            assert s["x0"] <= x <= s["x1"] and abs(z) <= W / 2
    assert sum(len(s["at"]) for s in stages) <= layout.MAX_THINGS * 1.2


@pytest.mark.parametrize("kind", KINDS)
def test_every_feed_starts_at_the_substation_yard(kind):
    plan = layout.plan(kind, 1_000_000)
    assert plan["wires"][0]["path"][0][2] < -plan["width"] / 2 + 1
    for i, feed in enumerate(plan["feeds"]):
        assert way(plan, i)[0] == plan["wires"][0]["path"][0]
        assert 0 < feed["share"] <= 1


def way(plan, i):
    """The corners one feed passes on its way, over every wire that carries it."""
    corners = []
    for wire in plan["wires"]:
        if i in wire["feeds"]:
            assert not corners or corners[-1] == wire["path"][0]  # it picks up where the last one ended
            corners += wire["path"][bool(corners) :]
    return corners


@pytest.mark.parametrize("kind", KINDS)
def test_no_stretch_of_wire_is_drawn_twice(kind):
    """Two feeds that go the same way share one wire, so how thick it is says how much is in it."""
    for plan in (layout.plan(kind, 1_000_000), fit(kind, shapely.Polygon(COURTYARD))):
        lines = [shapely.LineString([(x, z) for x, _, z in w["path"]]) for w in plan["wires"]]
        for i, a in enumerate(lines):
            for b in lines[i + 1 :]:
                assert a.intersection(b).length < 1


def test_the_building_slides_off_a_power_line():
    plan = layout.plan("robotics", 1_000_000)
    around = {
        "half": 2500,
        "lines": [{"kv": 345, "path": [[0, -2500], [0, 2500]]}],
        "subs": [],
        "highways": [],
        "rail": [],
    }
    assert layout.place(plan, around, 1500, None)["crosses"] == []
    assert layout.place(plan, around, 1, None)["crosses"]  # no room to move, so it says so


@pytest.mark.parametrize("supply, turn", [((0, -900), 0), ((900, 0), 270), ((0, 900), 180), ((-900, 0), 90)])
def test_the_power_yard_faces_the_substation(supply, turn):
    """The yard is on the building's north side before it turns."""
    nothing = {"half": 2500, "lines": [], "subs": [], "highways": [], "rail": []}
    assert layout.place(layout.plan("cells", 1_000_000), nothing, 900, supply)["turn"] == turn


# ---------- a building that already stands ----------

ANGLED = [(-160, 0), (-90, -40), (90, -40), (160, 0), (140, 60), (60, 30), (-60, 30), (-140, 60)]
L_SHAPE = [(-120, -60), (120, -60), (120, 60), (70, 60), (70, -10), (-120, -10)]
COURTYARD = [(-120, -60), (-80, -60), (-80, 0), (80, 0), (80, -60), (120, -60), (120, 60), (-120, 60)]
SIDEWAYS_U = [(-120, -60), (120, -60), (120, -30), (-60, -30), (-60, 30), (120, 30), (120, 60), (-120, 60)]
# Real ones the drawing used to get wrong
LEXINGTON = (-84.459, 38.0446)  # it has wings, and its tenants' spaces came out half as big as asked
SEAL_BEACH = (-118.0941, 33.74419)
CASA_GRANDE = (-111.72901, 32.87779)
KENLY = (-78.14015, 35.58528)
ONTARIO = (-116.96465, 44.03712)
PANAMA_CITY = (-85.6667, 30.17038)
WHEATLAND = (-104.98972, 42.22657)
MONROE = (-92.07557, 32.49379)
SILSBEE = (-94.16787, 30.36923)
MIAMI = (-80.31994, 25.80455)
COLLIERVILLE = (-89.64841, 35.06871)


@pytest.fixture
def walls(engine):
    """The walls of a real building, or of a made up one."""

    def of(where):
        if len(where) > 2:
            return shapely.Polygon(where)
        return engine.buildings.outline(engine.buildings.at(*where), *where)

    return of


def fit(kind, walls):
    return layout.fit(kind, walls, 9, [], None, 1.5, 3)[0]


def box(g, w=None, d=None):
    x, z, w, d = (*g, w, d) if w else (g["x"], g["z"], g["w"], g["d"])
    return shapely.box(x - w / 2, z - d / 2, x + w / 2, z + d / 2)


@pytest.mark.parametrize(
    "where", [ANGLED, L_SHAPE, COURTYARD, SIDEWAYS_U, SEAL_BEACH, CASA_GRANDE, KENLY], ids=lambda w: str(w[0])
)
def test_cables_stay_inside_the_walls(walls, where):
    plan = fit("robotics", walls(where))
    floor = shapely.Polygon(plan["outline"]).buffer(0.5)
    for i, stage in enumerate(plan["stages"]):
        assert stage["x0"] - 2 < way(plan, i)[-1][0] < stage["x1"] + 2  # and still get where they are going
    for i in range(len(plan["feeds"])):
        indoors = shapely.LineString([(x, z) for x, _, z in way(plan, i)[1:]])  # the first stretch comes from the yard
        assert indoors.difference(floor).length < 1


@pytest.mark.parametrize("kind", KINDS)
def test_the_lines_of_a_system_carry_all_of_it_once(kind):
    """Dry rooms already take all the air of a battery plant, so the air handlers get none of it again."""
    for plan in (layout.plan(kind, 1_000_000), fit(kind, shapely.Polygon(L_SHAPE))):
        carried = Counter()
        for feed in plan["feeds"]:
            carried[feed["system"]] += feed["share"]
        for system, share in KINDS[kind]["shares"].items():
            assert carried[system] == pytest.approx(1, abs=0.004) or not share


@pytest.mark.parametrize("where", [ANGLED, L_SHAPE, COURTYARD, LEXINGTON, PANAMA_CITY], ids=lambda w: str(w[0]))
def test_the_lit_floor_is_the_share_it_says(walls, where):
    plan = fit("food", walls(where))
    floor = shapely.Polygon(plan["outline"])
    yard = shapely.Point(plan["substation"]["x"], plan["substation"]["z"])
    lit = [yard.buffer(plan["reach"][n], 64).intersection(floor).area / floor.area for n in range(0, 101, 10)]
    assert lit == pytest.approx(np.arange(0, 101, 10) / 100, abs=0.01)
    assert all(len(s["reach"]) == 101 for s in plan["stages"])


@pytest.mark.parametrize(
    "where, kind",
    [
        (PANAMA_CITY, "food"),
        (LEXINGTON, "food"),
        (WHEATLAND, "food"),
        (ONTARIO, "vehicles"),
        (CASA_GRANDE, "coldstore"),
    ],
)
def test_every_stage_with_room_has_machines(walls, where, kind):
    plan = fit(kind, walls(where))
    floor = shapely.Polygon(plan["outline"])
    for s in plan["stages"]:
        assert s["at"], s["name"]
        w, _, d = s["size"]
        assert all(floor.contains(box(at, w, d)) for at in s["at"])
        assert all(s["x0"] <= x - w / 2 and x + w / 2 <= s["x1"] for x, _ in s["at"])


@pytest.mark.parametrize("where", [MONROE, SEAL_BEACH, ANGLED], ids=lambda w: str(w[0]))
def test_air_units_stand_on_the_roof(walls, where):
    plan = fit("robotics", walls(where))
    roof = shapely.Polygon(plan["outline"]).buffer(0.2)
    assert plan["hvac"] and all(roof.contains(box(at, 9, 5)) for at in plan["hvac"])


@pytest.mark.parametrize("part", [0.05, 0.2, 0.3, 0.5, 0.8])
@pytest.mark.parametrize("where", [SIDEWAYS_U, COURTYARD, LEXINGTON, SEAL_BEACH, COLLIERVILLE], ids=lambda w: str(w[0]))
def test_a_bay_has_the_size_that_was_asked_for(walls, where, part):
    whole = walls(where)
    bay = layout.bay(whole, part)
    assert bay.area == pytest.approx(part * whole.area, rel=0.03)
    assert bay.difference(whole.buffer(0.1)).area < 1
    _, z0, _, z1 = layout.square_up(bay)[0].bounds
    assert z1 - z0 > 4  # nobody leases a sliver


@pytest.mark.parametrize("where, sqft", [(SILSBEE, 31_125), (MIAMI, 36_275), (LEXINGTON, 57_200), (LEXINGTON, 5_000)])
def test_a_tenants_yard_stands_clear_of_the_rest_of_the_building(engine, where, sqft):
    site = engine.building(*where, kind="robotics", space=sqft)
    plan, rest = site["layout"], site["around"]["buildings"][0]["at"]
    rest = shapely.Polygon(list(zip(rest[::2], rest[1::2])))
    assert rest.area > shapely.Polygon(plan["outline"]).area
    for gear in ("substation", "battery"):
        assert layout.spin(box(plan[gear]), site["spot"]["turn"]).intersection(rest).area < 1
    assert all(s["at"] for s in plan["stages"])  # even the smallest space has something in it
