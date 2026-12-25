"""Ranking the national list."""

import json
from pathlib import Path

from poprocks import scout
from poprocks.db import site_id


def test_the_weights_add_to_100():
    assert sum(scout.WEIGHTS.values()) == 100


def test_the_list_is_there_and_national(engine):
    assert len(engine.sites) == 9000
    assert len({s["state"] for s in engine.sites}) >= 45


def test_picks_come_best_first(engine):
    found = engine.scout("robotics", 1_000_000, None)
    scores = [p["score"] for p in found["picks"]]
    assert scores == sorted(scores, reverse=True) and scores[0] > 80
    assert found["checked"] >= found["room"] >= found["powered"] >= len(found["picks"])
    assert all(p["level"] == "yes" for p in found["picks"])


def test_a_state_search_stays_in_the_state(engine):
    assert {p["state"] for p in engine.scout("cells", 2_000_000, 120, states=["OH"])["picks"]} == {"OH"}


def test_a_search_near_a_town_stays_near_it(engine):
    dallas = (-96.8, 32.78)
    for p in engine.scout("robotics", 500_000, None, near=dallas)["picks"]:
        assert abs(p["lon"] - dallas[0]) < 3 and abs(p["lat"] - dallas[1]) < 3


def test_a_harder_ask_leaves_fewer_sites(engine):
    counts = [engine.scout("robotics", 1_000_000, mw)["powered"] for mw in (5, 50, 250, 900)]
    assert counts == sorted(counts, reverse=True) and counts[-1] == 0


def test_picks_spread_out(engine):
    spots = [(p["lon"], p["lat"]) for p in engine.scout("robotics", 1_000_000, None)["picks"]]
    assert len(set(spots)) == len(spots)


def test_the_list_says_what_the_page_says(engine):
    """The list keeps its own copy of the grid numbers, so a file that changed or left has to reach it too."""
    for s in engine.sites[::300]:
        page = engine.site("robotics", lon=s["lon"], lat=s["lat"])
        assert (page["name"], page["county"], page["state"]) == (s["name"], s["county"], s["state"])
    shared = {
        u["id"] for u in json.loads((Path(__file__).parents[1] / "data/app/capacity.json").read_bytes())["utilities"]
    }
    assert {s["grid"]["spare"]["utility"] for s in engine.sites if s["grid"]["spare"]} <= shared


def test_ids_come_from_the_spot(engine):
    """A saved site has to mean the same field after the list is rebuilt."""
    assert all(s["id"] == site_id(s["lon"], s["lat"]) for s in engine.sites)


def test_bad_land_cannot_ride_on_good_power(engine):
    site = next(s for s in engine.sites if not s["flood"] and not s["zoning"])
    dry, wet = scout.score(site, 6, 500_000), scout.score({**site, "flood": "Floods"}, 6, 500_000)
    assert wet["score"] < dry["score"]


def test_a_dead_end_points_somewhere_that_works(engine):
    stuck = json.loads(json.dumps(engine.site("cells", 4_000_000, lon=-108.5, lat=47.9)))  # as the panel gets it
    there = stuck["closest"]
    assert stuck["answer"]["level"] == "no" and there["mi"] > 60 and not there["within"]
    assert engine.site("cells", 4_000_000, site_id=there["id"])["answer"]["level"] == "yes"
