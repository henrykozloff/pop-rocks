"""Can the grid feed it? The rules behind the answer."""

import pytest

from poprocks import power
from poprocks.plants import KINDS, ask_mw


def test_bigger_loads_never_get_a_better_answer(grid):
    ranks = [power.RANK[power.answer(grid, mw)["level"]] for mw in (1, 5, 6, 10, 11, 50, 51, 300, 301, 900)]
    assert ranks == sorted(ranks, reverse=True)


def test_nothing_past_300_mw_is_a_likely_yes(grid):
    grid["subs"]["345"] = {"mi": 0.2, "kv": 500}
    assert power.answer(grid, 400)["level"] == "maybe"


def test_the_utility_has_the_last_word_on_small_loads(grid):
    grid["spare"] = {"mw": 2.0, "utility": "Con Edison"}
    tight = power.answer(grid, 6)
    assert (tight["level"], tight["basis"]) == ("maybe", "utility")
    grid["spare"]["mw"] = 8.0
    assert power.answer(grid, 6)["level"] == "yes"


def test_local_lines_do_not_decide_big_loads(grid):
    grid["spare"] = {"mw": 2.0, "utility": "Con Edison"}
    assert power.answer(grid, 40)["basis"] == "rule"


def test_an_empty_grid_is_unlikely():
    nothing = {"subs": {}, "line220": None, "line345": None, "gen_mw": 0, "spare": None}
    assert {power.answer(nothing, mw)["level"] for mw in (2, 8, 40, 200, 500)} == {"no"}
    assert power.reach(nothing) == 0


@pytest.mark.parametrize("mw, text", [(0.4, "400 kW"), (6, "6 MW"), (24.4, "24 MW"), (1500, "1.5 GW")])
def test_megawatts_read_well(mw, text):
    assert power.fmt_mw(mw) == text


@pytest.mark.parametrize("kind", KINDS)
def test_a_bigger_plant_asks_for_more(kind):
    assert 0 < ask_mw(kind, 200_000) < ask_mw(kind, 2_000_000)


def test_the_answer_and_the_drawing_use_the_same_wire(grid):
    """Where 138 kV is close and 230 kV isn't, the plant is drawn plugged into the 138."""
    grid["subs"].update({"220": {"mi": 9.0, "kv": 230}, "100": {"mi": 0.5, "kv": 138}})
    assert power.answer(grid, 86)["level"] == "maybe" and "138 kV" in power.answer(grid, 86)["why"]
    assert power.supply(grid, 86)["kv"] == 138


def test_more_than_100_mw_at_138_kv_wants_a_second_substation(grid):
    grid["subs"].update({"220": {"mi": 9.0, "kv": 230}, "100": {"mi": 0.5, "kv": 138}})
    assert power.answer(grid, 130)["level"] == "no"
    grid["second"] = {"100": {"mi": 1.5, "kv": 138}}
    assert power.answer(grid, 130)["level"] == "maybe"


def test_a_bigger_plant_never_gets_a_better_answer(engine):
    """On every real site, with no published number in the way."""
    sizes = (0.5, 2, 5, 6, 10, 11, 20, 50, 51, 77, 100, 101, 150, 300, 301, 600)
    for s in engine.sites[::7]:
        grid = {**s["grid"], "spare": None}
        ranks = [power.RANK[power.answer(grid, mw)["level"]] for mw in sizes]
        assert ranks == sorted(ranks, reverse=True), s["name"]


def test_a_big_line_can_be_tapped_when_no_substation_suits(grid):
    grid["subs"].update({"220": None, "100": None, "345": None})
    grid["line345"] = {"mi": 1.7, "kv": 345, "lon": -111.2, "lat": 39.8}
    assert power.answer(grid, 77)["level"] == "maybe" and power.supply(grid, 77) is None
    assert power.source(grid, 77)["tap"] and power.source(grid, 77)["mi"] == 1.7


@pytest.mark.parametrize("mw", [3, 8, 20])
def test_a_small_plant_next_to_the_backbone_is_told_so(grid, mw):
    """With only a 230 kV substation close by, no size gets told that nothing is there."""
    grid["subs"].update({"any": {"mi": 9.0, "kv": 69}, "60": None, "100": None})
    got = power.answer(grid, mw)
    assert got["level"] == "yes" and "230 kV" in got["why"] and "transformer" in got["why"]
    assert power.answer({**grid, "gen_mw": 200}, mw)["level"] == "maybe"
    assert power.source(grid, mw)["kv"] == 230


def test_reach_only_grows_from_a_likely_yes(grid):
    assert power.reach(grid, 77) == 100  # past that it takes a second substation
    grid["second"] = {"220": {"mi": 3.0, "kv": 230}}
    assert power.reach(grid, 77) == 200  # and past that, more power plants than stand around here
    grid["subs"].update({"any": {"mi": 9.0, "kv": 69}, "60": None, "100": None, "220": {"mi": 2.6, "kv": 230}})
    assert power.answer(grid, 15)["level"] == "maybe" and power.reach(grid, 15) == 0


def test_direct_current_lines_are_not_supply(engine):
    """Right under the Pacific Intertie in Nevada and the CU line in North Dakota."""
    for lon, lat, kv in ((-119.5, 40.5, 1000), (-99.0, 46.6, 400)):
        line = engine.atlas.big_line(345, lon, lat)
        assert line is None or line["kv"] != kv
    assert not {250, 400, 450, 1000} & set(engine.atlas.line_kv[engine.atlas._tap[220][1]])
