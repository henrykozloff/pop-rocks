"""The search box: towns, states, ZIP codes and coordinates."""

import json
import math
from pathlib import Path

import pytest

from poprocks.places import Places, abroad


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


@pytest.mark.parametrize(
    "typed, label",
    [
        ("New York, NY", "New York City, NY"),
        ("New York, New York", "New York City, NY"),
        ("Washington, DC", "Washington, DC"),
        ("Wyoming, MI", "Wyoming, MI"),
        ("Delaware, OH", "Delaware, OH"),
        ("Oklahoma, OK", "Oklahoma City, OK"),
        ("Bedford Park, IL", "Bedford Park, IL"),
        ("University Park, IL", "University Park, IL"),
        ("Newark, CA", "Newark, CA"),
        ("City of Industry, CA", "City of Industry, CA"),
        ("kansas, missouri", "Kansas and Missouri"),
        ("Florida, New York", "Florida and New York"),
    ],
)
def test_a_town_named_like_a_state_and_towns_only_the_map_knows(engine, typed, label):
    assert engine.places.search(typed)[0]["label"] == label


def test_a_leftover_word_is_not_a_town(engine):
    """The "Park" in "Foo Park" isn't Park City, and nobody means a small town called Empire by the Inland Empire."""
    assert engine.places.town_in("9 Foo Park, IL") == []
    assert engine.search("Inland Empire, CA")[0]["label"] == "California"
    assert engine.places.town_in("9 Oak St, Tinytown, Washington") == []
    assert engine.places.town_in("South Austin, TX")[0]["label"] == "Austin, TX"


@pytest.mark.parametrize(
    "typed, labels",
    [
        ("Harris County", ["Harris County, TX", "Harris County, GA"]),
        ("Cook County", ["Cook County, IL"]),
        ("King County", ["King County, WA"]),
        ("Orange County", ["Orange County, CA", "Orange County, FL"]),
        ("Richmond County, VA", ["Richmond County, VA", "Richmond city, VA"]),
        ("Baltimore County", ["Baltimore County, MD", "Baltimore city, MD"]),
    ],
)
def test_the_county_with_that_very_name_and_the_most_jobs_comes_first(engine, typed, labels):
    assert [p["label"] for p in engine.places.search(typed)][: len(labels)] == labels


@pytest.mark.parametrize(
    "words, state, label",
    [
        ("LA MIRADA CA 90638", "CA", "La Mirada, CA"),
        ("LA MIRADA, CA - 227,200 SF - 2,000 AMPS", "CA", "La Mirada, CA"),
        ("DE SOTO, TX", "TX", "DeSoto, TX"),
        ("LA PORTE, TX", "TX", "La Porte, TX"),
        ("columbus, ga - 200,000 SF - 2,000 amps", "GA", "Columbus, GA"),
        ("portland, me - 200,000 SF", "ME", "Portland, ME"),
        ("springfield, oh 45501", "OH", "Springfield, OH"),
        ("Dallas TX Industrial", "TX", "Dallas, TX"),
        ("FOR LEASE OR SALE IN DALLAS, TX", "TX", "Dallas, TX"),
    ],
)
def test_the_state_is_the_one_after_the_town(engine, words, state, label):
    place = engine.placing.where(words)
    assert (place["state"], place["spots"][0]["label"]) == (state, label)


@pytest.mark.parametrize(
    "typed, street",
    [
        ("9400 Sandhill Road, Reno, NV", "Sandhill Road"),
        ("4900 Longley Lane, Reno, NV 89502", "Longley Lane"),
        ("Longley Lane, Reno, NV", "Longley Lane"),
    ],
)
def test_a_number_nobody_mapped_leads_to_the_buildings_on_its_street(engine, typed, street):
    """A third of the buildings have a street but no number, so the search shows them instead of nothing."""
    found = [f for f in engine.search(typed) if f["kind"] == "building"]
    assert found and all(f["maybe"] and f["label"] == f"Building on {street}, Reno, NV" for f in found)
    sizes = [f["sqft"] for f in found]
    assert sizes == sorted(sizes, reverse=True)


def test_a_street_that_is_not_there_finds_no_building(engine):
    assert engine.placing.on_street("12 Zzyzx Qwerty Road, Reno, NV") == []


@pytest.mark.parametrize(
    "text",
    [
        "200 Bay Street, Toronto, ON",
        "Hamilton, ON L8P 1A1",
        "50 King St, Hamilton, Ontario",
        "Moncton, New Brunswick",
        "Av. Industrial 5, Tijuana, Mexico",
        "Calgary, Alberta",
        "Honolulu, HI 96819",
        "Anchorage, ak",
        "Toronto, Ontario, Canada",
        "50 king st, london, on, 100,000 sf",
        "vancouver, bc, 100,000 sf",
        "500 Industrial Way, Halifax, Nova Scotia, or call, 100,000 SF",
        "Calgary, Alberta, NE quadrant",
    ],
)
def test_places_we_do_not_cover(text):
    assert abroad(text)


@pytest.mark.parametrize(
    "text",
    [
        "Hi,",
        "100,000 SF, on-site parking",
        "3800 E Philadelphia St, Ontario, CA, hi-bay lighting",
        "36' clear, Hi-cube",
        "Hi-Lex Controls",
        "Ontario, CA",
        "New Brunswick, NJ",
        "Mexico, MO",
        "100 Main St, Alberta, VA",
        "Canada, Kentucky",
        "1 Alaska Ave, Torrance, CA",
    ],
)
def test_words_that_only_look_like_places_far_away(text):
    assert not abroad(text)


def test_a_building_called_canada_is_found(engine):
    assert abroad("Jomac Canada") and engine.search("Jomac Canada")[0]["kind"] == "building"


@pytest.mark.parametrize(
    "typed, label",
    [
        ("Vernon, CA", "Vernon, CA"),
        ("Otay Mesa, CA", "Otay Mesa, CA"),
        ("Logan Township, NJ", "Logan Township, NJ"),
        ("Edison Township, NJ", "Edison, NJ"),
    ],
)
def test_a_factory_town_the_post_office_files_under_a_neighbor(engine, typed, label):
    """Vernon is nearly all factories, and every building in it has a Los Angeles or Huntington Park address."""
    assert engine.places.search(typed)[0]["label"] == label


@pytest.mark.parametrize(
    "typed, label, sub",
    [
        ("Franklin Township, NJ", "Franklin Township, NJ", "Somerset County, 131 buildings"),
        ("Moon Township, PA", "Moon Township, PA", "Allegheny County, 24 buildings"),
        ("Hazle Twp, PA", "Hazle Township, PA", "Luzerne County, 53 buildings"),
        ("Orion Charter Township, MI", "Orion Township, MI", "Oakland County, 33 buildings"),
        ("Canton Township, MI", "Canton, MI", "86,825 people"),  # not Clinton Township, across Detroit
        ("Shelby Township, MI", "Shelby, MI", "74,099 people"),
        ("Elk Grove, IL", "Elk Grove Village, IL", "33,238 people"),
    ],
)
def test_a_township_is_found_by_its_real_name(engine, typed, label, sub):
    """Brokers in these states say the township, and the post office has never heard of it."""
    best = engine.search(typed)[0]
    assert (best["label"], best["sub"]) == (label, sub)


@pytest.mark.parametrize("typed", ["Clay, NY", "White, GA", "Union, NY", "York, PA", "Clinton, MI", "Franklin, NJ"])
def test_the_exact_name_and_state_always_come_first(engine, typed):
    """Clay is where Micron is building. It has no population in the list of towns, so Clayton used to win."""
    assert engine.search(typed)[0]["label"] == typed


@pytest.mark.parametrize(
    "typed, lat, lon",
    [
        ("Jackson, NJ", 40.09, -74.36),  # was at another Jackson, two counties away
        ("Voorhees, NJ", 39.85, -74.95),
        ("Florence, NJ", 40.12, -74.81),
        ("Holly Springs, MS", 34.77, -89.45),
        ("Otay Mesa, CA", 32.56, -116.97),  # by its factories, not by the middle of San Diego
    ],
)
def test_a_town_stands_where_the_census_puts_it(engine, typed, lat, lon):
    best = engine.places.search(typed)[0]
    assert best["label"] == typed and abs(best["lat"] - lat) < 0.03 and abs(best["lon"] - lon) < 0.03


def test_no_town_is_on_the_map_twice_far_apart():
    """The map of towns had 142 of them twice, one of the two miles away from where the town is."""
    t, seen = json.loads((Path(__file__).parents[1] / "data/app/towns.json").read_bytes()), {}
    for i, town in enumerate(zip(t["names"], t["st"], t["pop"])):
        seen.setdefault(town, []).append(t["xy"][2 * i : 2 * i + 2])
    # Nocatee, Florida, really is two places, and the Census Bureau knows both
    far = [n for (n, *_), at in seen.items() if len(at) > 1 and math.dist(*at[:2]) > 2000]
    assert far == ["Nocatee"]


@pytest.mark.parametrize("typed, state", [("Nowhere Township, PA", "Pennsylvania"), ("Nowhereville, OH", "Ohio")])
def test_a_town_the_map_does_not_know_says_so(engine, typed, state):
    """Its state is still an answer, but never as if it were the town."""
    hit = engine.search(typed)[0]
    assert hit["label"] == state and hit["sub"] == "Town not mapped"
    assert engine.search("Nowhereville Co") == []


@pytest.mark.parametrize(
    "typed, first",
    [
        ("DHL", "DHL"),
        ("UPS", "UPS"),
        ("Amazon", "Amazon"),
        ("Costco Tracy CA", "Costco"),
    ],
)
def test_a_company_finds_its_buildings(engine, typed, first):
    found = next(h for h in engine.search(typed) if h["kind"] == "building")
    assert first in f"{found['label']} {found['sub']}" and "sq ft" in found["sub"]


@pytest.mark.parametrize("typed, label", [("LA", "Louisiana"), ("Ontario", "Ontario, CA"), ("San", "San Antonio, TX")])
def test_a_place_still_comes_before_a_company(engine, typed, label):
    assert engine.search(typed)[0]["label"] == label


def test_a_company_nobody_mapped_leads_to_its_town(engine):
    found = engine.search("Acme Savannah GA")
    assert (found[0]["label"], found[0]["sub"]) == ("Savannah, GA", "Name not mapped")


@pytest.mark.parametrize("typed, label", [("atlanta, ga", "Atlanta, GA"), ("fort gibson, ok", "Fort Gibson, OK")])
def test_a_town_with_its_state_is_the_town(engine, typed, label):
    """A few buildings on the map are called "Atlanta, GA", and somebody who types that wants the city."""
    found = engine.search(typed)
    assert (found[0]["kind"], found[0]["label"]) == ("town", label)
    assert not [r for r in found if r["kind"] == "building"]
