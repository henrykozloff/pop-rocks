"""Asking for more power: the service to ask for, what it would run, and how long others have waited for it."""

import numpy as np
import pytest

from poprocks import energy, service, waits
from poprocks.plants import ask_mw

SUN = np.tile(np.clip(np.sin(np.linspace(-np.pi / 2, 1.5 * np.pi, 24)), 0, None) * 800, (12, 1))
AIR = np.tile(20.0 + 8 * np.sin(np.linspace(-np.pi / 2, 1.5 * np.pi, 24)), (12, 1))


@pytest.mark.parametrize("sqft, amps", [(100_000, 600), (300_000, 1200), (500_000, 2500), (1_500_000, 4000)])
def test_the_service_to_ask_for_runs_the_whole_floor(sqft, amps):
    ask = ask_mw("robotics", sqft)
    need, cap = energy.peak("robotics", ask, AIR), service.mw_of(amps)
    got = energy.plan("robotics", sqft, SUN, AIR, 9, ask, cap, None, service.grown(need))
    for name, case in got["cases"].items():
        assert (case["share"] == 1) or not name.startswith("big"), name
        assert np.max(case["grid"]) <= (got["big_mw"] if name.startswith("big") else cap) * 1.02
    if got["lean_amps"]:  # the roof and battery never make it a bigger one
        assert amps < got["lean_amps"] <= service.amps_for(got["big_mw"]) + 1


def test_no_bigger_service_when_nobody_needs_one():
    ask = ask_mw("robotics", 100_000)
    got = energy.plan("robotics", 100_000, SUN, AIR, 9, ask, service.mw_of(4000))
    assert got["big_mw"] is None and "big grid" not in got["cases"]


def test_the_wait_follows_what_has_to_be_built():
    assert waits.path(2, 480, "yes") == waits.path(2, 480, "maybe") == "service"
    assert waits.path(20, 480, "yes") == waits.path(2, 12_470, "yes") == "feed"
    assert waits.path(2, 480, "no") == "substation"


def test_waits_read_like_people_say_them():
    assert waits.wait("service")["says"] == "4 to 24 months"
    assert waits.wait("feed")["says"] == "3 to 5 years"
    assert waits.wait("substation")["says"] == "1.5 to 5 years"
    assert waits.roof(3, "Ohio")["says"] == "10 to 45 months"


def test_a_roof_uses_its_own_state_when_it_has_one():
    assert "18 in Massachusetts" in waits.roof(0.4, "Ohio")["text"]
    assert "with 32 in Massachusetts" in waits.roof(3, "Massachusetts")["text"]
    assert "Washington" not in waits.roof(3, "Washington")["text"]  # too few big ones finished there
