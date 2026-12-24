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
