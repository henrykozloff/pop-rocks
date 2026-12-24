"""Asking for more power: the service to ask for, what it would run, and how long others have waited for it."""

import numpy as np
import pytest

from poprocks import energy, power, report, service, waits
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
    assert [waits.path(mw, mw, 480, "") for mw in (0.1, 0.5, 2, 20)] == ["small", "middling", "service", "feed"]
    assert waits.path(2, 1, 480, power.LINES) == "feed"
    assert waits.path(0.1, 0.1, 480, power.SUBSTATION) == "substation"


def test_a_building_on_a_high_voltage_only_waits_for_what_it_adds():
    assert waits.path(2, 0.03, 4160, "") == "small"
    assert waits.path(20, 12, 12_470, "") == "feed"


def test_a_worse_grid_never_waits_less():
    starts = [waits.wait(name)["months"][0] for name in ("small", "middling", "service", "feed", "substation")]
    assert starts == sorted(starts)


def test_waits_read_like_people_say_them():
    assert waits.wait("middling")["says"] == "15 to 35 weeks"
    assert waits.wait("service")["says"] == "18 to 24 months or longer"
    assert waits.wait("feed")["says"] == waits.wait("substation")["says"] == "3 to 5 years"
    assert waits.roof(3, "Ohio")["says"] == "10 to 45 months"


def test_a_roof_uses_its_own_state_when_it_has_one():
    assert "18 in Massachusetts" in waits.roof(0.4, "Ohio")["text"]
    assert waits.roof(3, "New York")["says"] == "About 45 months in New York"
    assert waits.roof(3, "Washington")["says"] == "10 to 45 months"  # too few big ones finished there


def bought(kind="robotics", sqft=300_000, amps=1200, volts=480, state="Ohio", answer=None, main=None):
    """The ways to more power that a building's page lists."""
    ask, cap = ask_mw(kind, sqft), service.mw_of(amps, volts)
    big = service.grown(energy.peak(kind, ask, AIR), volts)
    plan = energy.plan(kind, sqft, SUN, AIR, 9, ask, cap, None, big)
    answer = answer or {"level": "yes", "label": "Likely yes", "why": "A substation is close.", "builds": ""}
    has = {"amps": amps, "volts": volts, "known": True, "main": main}
    return plan, {f["id"]: f for f in report.fixes(plan, has, answer, ask, state)}


def test_a_high_voltage_service_is_never_compared_with_one_at_480():
    plan, ways = bought(amps=50, volts=12_470)
    raised = service.raised(plan["need_mw"], 12_470)
    assert plan["big_mw"] == pytest.approx(service.mw_of(raised, 12_470))
    assert f"to about {raised}." in ways["service"]["text"] and "would do" not in ways["service"]["text"]


def test_no_smaller_service_when_the_roof_and_battery_do_it_on_this_one():
    plan, ways = bought(amps=4000, sqft=500_000)
    assert ways["roof"]["share"] > 0.994 and plan["lean_amps"] is None
    assert "to all of it" in ways["roof"]["text"] and "barely" not in ways["roof"]["text"]


def test_the_smaller_service_does_not_depend_on_the_one_it_replaces():
    assert len({bought(amps=amps, sqft=500_000)[0]["lean_amps"] for amps in (400, 500, 1200, 2000)}) == 1


def test_a_new_service_says_its_volts_when_they_are_not_todays():
    assert report.grown(0.3, 208) == "600 amps at 480 volts" and report.grown(0.3, 480) == "600 amps"


def test_a_tenant_asks_for_more_of_the_building_first():
    _, ways = bought(main={"amps": 5000, "known": True, "share": 1.0, "left": 3000})
    assert list(ways) == ["lease", "roof", "service"] and ways["lease"]["wait"]["months"] is None
    _, ways = bought(main={"amps": 5000, "known": True, "share": 0.1, "left": 300})
    assert list(ways) == ["roof", "service"]


def test_the_amps_it_needs_never_read_as_the_amps_it_has():
    assert report.amps(1334, 1300) == "1,330 amps" and report.amps(37, 38) == "37 amps"
    assert report.amps(1334) == "1,300 amps" and report.amps(0.3) == "1 amp"


def test_sentences_read_well():
    assert [report.an(s) for s in ("800 kWh", "11 MWh", "1.1 MWh", "110 kWh", "18 MWh")] == [
        "an 800 kWh",
        "an 11 MWh",
        "a 1.1 MWh",
        "a 110 kWh",
        "an 18 MWh",
    ]
    assert report.of_it(0) == "none of it" and report.of_it(1) == "all of it" and report.of_it(0.24) == "24%"
