"""The search box: towns, states, ZIP codes and coordinates."""

import pytest

from poprocks.places import Places


@pytest.mark.parametrize(
    "typed, label, lat, lon",
    [
        ("dallas", "Dallas, TX", 32.78, -96.8),
        ("dallas tx", "Dallas, TX", 32.78, -96.8),
        ("St. Louis, MO", "St. Louis, MO", 38.63, -90.2),
        ("columbus, ohio", "Columbus, OH", 39.96, -83.0),
        ("20147", "20147", 39.04, -77.48),
    ],
)
def test_finds_towns_and_zip_codes(engine, typed, label, lat, lon):
    best = engine.places.search(typed)[0]
    assert best["label"] == label
    assert abs(best["lat"] - lat) < 0.2 and abs(best["lon"] - lon) < 0.2


def test_finds_states(engine):
    assert engine.places.search("ohio")[0]["kind"] == "state"


@pytest.mark.parametrize("typed", ["40.70, -99.08", "40.70 -99.08", "-99.08, 40.70"])
def test_reads_coordinates_either_way_round(engine, typed):
    best = engine.places.search(typed)[0]
    assert (round(best["lat"], 2), round(best["lon"], 2)) == (40.7, -99.08)


def test_nonsense_finds_nothing(engine):
    assert engine.places.search("zzzzqqq") == [] and engine.places.search("") == []


@pytest.mark.parametrize(
    "typed, states",
    [("OH, IN and Kentucky", ["IN", "KY", "OH"]), ("ohio and indiana", ["IN", "OH"]), ("texas", ["TX"])],
)
def test_reads_several_states(engine, typed, states):
    assert sorted(engine.places.search(typed)[0]["states"]) == states


def test_finds_regions(engine):
    assert {"OH", "IN", "MI"} <= set(engine.places.search("midwest")[0]["states"])


def test_states_that_are_not_covered_find_nothing(engine):
    assert engine.places.search("Hawaii") == [] and engine.places.search("alaska") == []
    assert engine.places.search("Hawaiian Gardens")[0]["label"] == "Hawaiian Gardens, CA"


def test_an_address_nobody_mapped_leads_to_its_town():
    places = Places()
    assert places.town_in("7130 Krick Rd, Walton Hills, OH")[0]["label"] == "Walton Hills, OH"
    assert places.town_in("1 Nowhere Lane, Dallas, Texas 75201")[0]["label"] == "75201"
    assert places.town_in("12 Purple Street") == []
