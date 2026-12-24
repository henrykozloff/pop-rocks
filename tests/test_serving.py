"""Who serves a spot, and what they charge."""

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
        ((-122.96, 46.64), "WA", "Pud No 1 of Lewis County"),  # Chehalis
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
