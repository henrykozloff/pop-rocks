"""The blueprint's floor plan, in meters from the middle of the building."""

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
    for feed in plan["feeds"]:
        assert feed["path"][0][2] < -plan["width"] / 2 + 1
        assert 0 < feed["share"] <= 1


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


@pytest.mark.parametrize(
    "corners",
    [
        [(-160, 0), (-90, -40), (90, -40), (160, 0), (140, 60), (60, 30), (-60, 30), (-140, 60)],  # wings at an angle
        [(-120, -60), (120, -60), (120, 60), (70, 60), (70, -10), (-120, -10)],  # an L
        [(-120, -60), (-80, -60), (-80, 0), (80, 0), (80, -60), (120, -60), (120, 60), (-120, 60)],  # a courtyard
    ],
)
def test_cables_stay_inside_the_walls(corners):
    walls = shapely.Polygon(corners)
    plan, _ = layout.fit("robotics", walls, 9, [], None, 1.5, 3)
    floor = shapely.Polygon(plan["outline"]).buffer(0.5)
    for feed in plan["feeds"]:
        indoors = shapely.LineString([(x, z) for x, _, z in feed["path"][1:]])  # the first stretch comes from the yard
        assert indoors.difference(floor).length < 1
