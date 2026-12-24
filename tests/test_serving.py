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
