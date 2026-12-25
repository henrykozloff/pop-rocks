"""Who serves a spot, and what they charge."""

import json
from pathlib import Path

import pytest

CHICAGO, PHOENIX = (-87.9, 41.98), (-112.07, 33.45)


def test_a_wholesaler_is_never_who_to_call(engine):
    serving = engine.atlas.serving
    assert not {
        serving.props[i]["type"]
        for lon in range(-120, -70, 2)
        for lat in range(28, 48, 2)
        if (i := serving.pick(lon + 0.3, lat + 0.3, serving.territories(lon + 0.3, lat + 0.3))[0]) is not None
    } & {"Federal", "Marketer"}


@pytest.mark.parametrize("spot, state, own", [(CHICAGO, "IL", False), (PHOENIX, "AZ", True)])
def test_states_with_a_choice_of_supplier_use_the_average(engine, spot, state, own):
    """In Illinois the utility's own price covers only the small customers who never picked a supplier."""
    found = engine.atlas.serving.describe(*spot, state)
    assert found["own_price"] is own and 3 < found["cents"] < 30


@pytest.mark.parametrize(
    "spot, state, name",
    [
        (
            (-122.272, 47.925),
            "WA",
            "Snohomish County PUD",
        ),  # Everett, drawn as Puget Sound Energy, which sells gas there
        ((-122.96, 46.64), "WA", "Lewis County PUD No. 1"),  # Chehalis
        ((-123.0, 44.93), "OR", "Portland General Electric"),  # Salem, drawn as the city's small co-op
        ((-122.2, 47.61), "WA", "Puget Sound Energy"),  # Bellevue
    ],
)
def test_holes_in_the_territory_map_are_filled(engine, spot, state, name):
    assert engine.atlas.serving.describe(*spot, state)["name"] == name


def test_a_city_that_runs_its_own_utility_keeps_it(engine):
    """Edison's wires cross Vernon, so it is named beside the city's own utility, and nobody is a safe call."""
    found = engine.atlas.serving.describe(-118.21, 34.0, "CA")
    assert found["name"] == "Vernon Public Utilities" and not found["sure"]
    assert "Southern California Edison" in found["others"]


@pytest.mark.parametrize(
    "spot, state, town, utility",
    [
        ((-84.93844, 34.78844), "GA", "Dalton", "Dalton Utilities"),
        ((-84.53384, 33.92887), "GA", "Marietta", "City of Marietta"),
        ((-77.86803, 35.76022), "NC", "Wilson", "City of Wilson"),
        ((-89.09975, 41.92374), "IL", "Rochelle", "Rochelle Municipal Utilities"),
        ((-88.26819, 41.867), "IL", "Batavia", "City of Batavia"),
    ],
)
def test_a_towns_own_utility_is_never_left_out(engine, spot, state, town, utility):
    """The territory map draws these towns' utilities small or not at all, so the big one around them isn't a safe call."""
    found = engine.atlas.serving.describe(*spot, state, town)
    assert utility == [found["name"], *found["others"]][0 if found["name"] == utility else 1] and not found["sure"]


@pytest.mark.parametrize(
    "spot, state, town, utility",
    [
        (
            (-122.39679, 37.63734),
            "CA",
            "San Francisco",
            "PG&E (Pacific Gas & Electric)",
        ),  # the city's own serves the city
        ((-80.4145, 27.64815), "FL", "Vero Beach", "Florida Power & Light"),  # which bought the city's own in 2018
    ],
)
def test_a_city_utility_that_serves_no_factories_is_not_named(engine, spot, state, town, utility):
    found = engine.atlas.serving.describe(*spot, state, town)
    assert found["name"] == utility and found["sure"]


@pytest.mark.parametrize(
    "spot, state, name",
    [
        ((-86.34436, 39.68731), "IN", "Hendricks County REMC"),  # 2801 Reeves Road, Plainfield, was Duke Energy
        ((-86.37966, 39.97967), "IN", "Boone County REMC"),  # 4255 Anson Boulevard, Whitestown, was Duke Energy
        ((-122.56615, 45.56343), "OR", "Pacific Power"),  # 5850 NE 92nd Drive, Portland, was Portland General
        ((-88.57679, 30.35102), "MS", "Mississippi Power"),  # Pascagoula, was the co-op around it
        ((-91.04129, 41.43758), "IA", "Muscatine Power and Water"),  # was MidAmerican Energy
        ((-92.41888, 35.07254), "AR", "Conway Corporation"),  # was Entergy, and Conway's own never came up
        ((-85.87584, 37.58692), "KY", "Kentucky Utilities"),  # the battery plant at Glendale
    ],
)
def test_the_states_own_map_decides(engine, spot, state, name):
    found = engine.atlas.serving.describe(*spot, state)
    assert found["name"] == name and found["sure"] and not found["others"]
    assert found["map"]["by"] and found["map"]["page"].startswith("https://")


def test_close_to_a_border_on_a_states_map_nobody_is_a_safe_call(engine):
    """Two utilities meet along the edge of Plainfield, and a building there could be either one's."""
    serving = engine.atlas.serving
    spots = [(-86.40 + step / 1000, 39.70) for step in range(100)]
    close = [spot for spot in spots if serving.by_state(*spot, "IN")[1]]
    assert close and len(close) < len(spots)
    for spot in close:
        found = serving.describe(*spot, "IN")
        assert not found["sure"] and found["others"]


@pytest.mark.parametrize(
    "spot, state, name",
    [
        ((-94.46385, 37.0623), "MO", "Liberty"),  # Joplin
        ((-86.46578, 42.11526), "MI", "Indiana Michigan Power"),  # Benton Harbor
        ((-87.75674, 43.72675), "WI", "Alliant Energy"),  # Sheboygan
    ],
)
def test_holes_in_the_national_map_are_filled(engine, spot, state, name):
    """The map leaves these towns to a co-op or to the next town's own utility."""
    assert engine.atlas.serving.describe(*spot, state)["name"] == name


def test_with_a_second_co_op_or_big_utility_around_nobody_is_a_safe_call(engine):
    """Held against the states' own maps, the pick is wrong one time in four there."""
    serving = engine.atlas.serving
    found = serving.describe(-86.46578, 42.11526, "MI", "Benton Harbor")
    assert not found["map"] and not found["sure"] and "Midwest Energy Cooperative" in found["others"]


@pytest.mark.parametrize(
    "spot, state, town, name",
    [
        ((-74.22522, 40.59557), "NJ", "Carteret", "PSE&G (Public Service Electric & Gas)"),  # not Con Edison
        ((-86.39921, 35.82565), "TN", "Murfreesboro", "Middle Tennessee EMC"),  # the city sold its own in 2020
    ],
)
def test_only_who_sells_power_in_the_state_is_named(engine, spot, state, town, name):
    found = engine.atlas.serving.describe(*spot, state, town)
    assert found["name"] == name and found["sure"]
    for props in engine.atlas.serving.props:
        assert props.get("states") != []


def test_a_town_with_its_own_utility_hears_about_it_however_it_is_spelled(engine):
    """EIA writes them "Orlando Utilities Comm" and "Newnan Wtr, Sewer & Light Comm"."""
    serving = engine.atlas.serving
    for spot, state, town, name in [
        ((-81.28233, 28.45519), "FL", "Orlando", "Orlando Utilities Commission"),
        ((-84.75989, 33.33953), "GA", "Newnan", "Newnan Water, Sewer & Light Commission"),
    ]:
        found = serving.describe(*spot, state, town)
        assert name in [found["name"], *found["others"]] and not found["sure"]


def test_every_map_is_named_and_every_outline_has_its_utility(engine):
    config = json.loads((Path(__file__).parents[1] / "scripts" / "service_areas.json").read_bytes())
    serving = engine.atlas.serving
    assert set(serving.states) == set(config) and len(config) == 21
    assert {s for _, s in serving.on_map} == set(config)
    assert serving.drawn_u.max() < len(serving.props)
    assert all(serving.props[i]["name"] and serving.props[i]["type"] for i in set(serving.drawn_u.tolist()))


@pytest.mark.parametrize(
    "spot, state, name, around",
    [
        ((-71.62528, 42.53519), "MA", "Devens Utilities", "National Grid"),
        ((-75.19397, 39.89748), "PA", "The Navy Yard's own utility (PIDC)", "PECO"),
        ((-122.26496, 38.09284), "CA", "Island Energy (Pittsburg Power Company)", "PG&E (Pacific Gas & Electric)"),
        ((-69.92944, 43.89845), "ME", "Brunswick Landing Electric Utility", "Central Maine Power"),
        ((-95.28133, 36.23696), "OK", "Grand River Dam Authority", "PSO (Public Service Company of Oklahoma)"),
    ],
)
def test_a_park_with_its_own_grid_is_named_before_the_utility_around_it(engine, spot, state, name, around):
    serving = engine.atlas.serving
    found = serving.describe(*spot, state)
    assert (found["name"], found["others"], found["sure"], found["map"]) == (name, [around], False, None)
    assert not found["own_price"] and found["cents"] == serving.averages[state] == serving.price(*spot, state)
    assert engine.atlas.spare(*spot) is None  # the room on the big utility's lines isn't the park's to give


def test_a_park_only_covers_itself(engine):
    describe = engine.atlas.serving.describe
    assert describe(-75.19, 39.9, "PA")["name"] == "PECO"  # across the street from the Navy Yard
    assert describe(-122.25, 38.1, "CA")["name"].startswith("PG&E")  # the rest of Vallejo


@pytest.mark.parametrize("spot", [(-74.12485, 40.64768), (-74.12465, 40.64623), (-73.7214, 41.09882)])
def test_a_line_across_the_state_border_has_no_room_to_give(engine, spot):
    """Con Edison publishes its room right up to Bayonne and Greenwich, and serves neither."""
    assert engine.atlas.spare(*spot) is None


def test_every_state_map_has_a_page_and_a_date(engine):
    states = engine.atlas.serving.states
    assert len(states) == 21 and all(s["page"].startswith("https://") and s["as_of"] for s in states.values())
