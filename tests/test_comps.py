"""Real listings that say what service a building has, and how the guess holds up against them."""

from statistics import median

from poprocks import comps
from poprocks.service import usual_amps


def test_every_listing_says_what_it_has_and_where_that_came_from():
    rows = comps.listings()
    assert len(rows) >= 50
    for r in rows:
        assert r["sqft"] >= 50_000 and 500 <= r["amps"] <= 40_000 and r["url"].startswith("https://"), r


def test_the_ones_shown_are_the_same_kind_and_about_the_size():
    for factory in (False, True):
        found = comps.like(200_000, factory)
        assert len(found) == comps.FEW
        assert all(r["factory"] == factory and 100_000 <= r["sqft"] <= 400_000 for r in found)
        assert [r["sqft"] for r in found] == sorted(r["sqft"] for r in found)
    assert comps.like(9_000_000, False) == []


def test_the_guess_holds_up_against_the_listings():
    for factory, least in ((False, 0.7), (True, 0.5)):
        rows = [r for r in comps.listings() if r["factory"] == factory]
        middle = median(usual_amps(r["sqft"], factory=factory) / r["amps"] for r in rows)
        assert 0.75 <= middle <= 1.33, middle
        t = comps.tested(factory)
        assert t["of"] == len(rows) and t["good"] >= least * t["of"]
