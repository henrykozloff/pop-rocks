"""Asking for more power: the service to ask for, what it would run, and how long others have waited for it."""

from datetime import date

import numpy as np
import pytest

from poprocks import energy, power, report, service, waits
from poprocks.names import STATES
from poprocks.plants import ask_mw

TODAY = date(2026, 12, 24)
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
    for utility in ("", *waits.CALIFORNIA):
        runs = [waits.wait(name, utility) for name in ("small", "middling", "service", "feed", "substation")]
        for ends in ([w["months"][1] for w in runs], [w["window"][0] for w in runs]):
            assert ends == sorted(ends)
        likely = [w["window"][1] or 999 for w in runs]  # some never get there
        assert likely == sorted(likely)


def test_waits_read_like_people_say_them():
    assert waits.wait("small")["says"] == "2 to 10 months"
    assert waits.wait("middling")["says"] == "4 to 16 months"
    assert waits.wait("service")["says"] == "18 to 24 months or longer"
    assert waits.wait("feed")["says"] == "16 months to 5 years"
    assert waits.wait("substation")["says"] == "3 to 5 years"
    assert waits.roof(3, "OH")["says"] == "10 to 45 months"


def test_a_roof_uses_its_own_state_when_it_has_one():
    assert "18 in Massachusetts" in waits.roof(0.4, "OH")["text"]
    assert waits.roof(3, "NY")["says"] == "About 45 months in New York"
    assert waits.roof(3, "WA")["says"] == "10 to 45 months"  # too few big ones finished there
    assert set(waits.ROOF) <= set(STATES)


def test_likely_takes_half_as_much_time_again():
    """The long end is an average, or what a utility quotes, so reaching it is no better than a coin toss."""
    for name in ("small", "middling", "service"):
        for utility in ("", *waits.CALIFORNIA):
            w = waits.wait(name, utility)
            last = w["months"][1]
            assert [waits.in_time(w, m) for m in (last, 1.5 * last)] == ["maybe", "yes"]
    assert waits.in_time(waits.wait("feed"), 60) == waits.in_time(waits.wait("substation"), 60) == "maybe"


def test_the_middle_project_never_makes_a_date_likely():
    for state in (*waits.ROOF, "OH"):
        for mw in (0.5, 3):
            assert waits.in_time(waits.roof(mw, state), 60) == "maybe"
    assert waits.in_time(waits.roof(3, "NY"), 16) == "no"  # half of them took 45 months there


def test_a_megawatt_never_goes_by_the_wait_for_a_service_line_alone():
    for utility in waits.CALIFORNIA:
        assert waits.wait("service", utility)["months"][0] >= 14


def test_a_spot_nobody_serves_on_the_map_still_has_a_wait():
    assert waits.wait("service", None) == waits.wait("service")


@pytest.mark.parametrize("by, takes, says", [("2028-10", 18, "April 2027"), ("2028-10", 14.2, "July 2027")])
def test_when_the_utility_has_to_hear_about_it(by, takes, says):
    assert waits.ask_by(waits.when(by, TODAY), takes) == says
    assert waits.ask_by(waits.when(by, TODAY), 21.2) == ""  # this month


def bought(kind="robotics", sqft=300_000, amps=1200, volts=480, state="OH", answer=None, main=None, utility=""):
    """The ways to more power that a building's page lists."""
    ask, cap = ask_mw(kind, sqft), service.mw_of(amps, volts)
    big = service.grown(energy.peak(kind, ask, AIR), volts)
    plan = energy.plan(kind, sqft, SUN, AIR, 9, ask, cap, None, big)
    answer = answer or {"level": "yes", "label": "Likely yes", "why": "A substation is close.", "builds": ""}
    has = {"amps": amps, "volts": volts, "known": True, "main": main}
    facts = {"state": state, "utility": {"name": utility}}
    return plan, {f["id"]: f for f in report.fixes(plan, has, answer, ask, facts)}


def test_a_big_utility_in_california_goes_by_its_own_numbers():
    page = bought(state="CA", utility="PG&E (Pacific Gas & Electric)")[1]["service"]["wait"]
    assert page["says"] == "14 to 24 months or longer" and [f["name"] for f in page["from"]] == ["PG&E", "EPRI"]
    assert waits.wait("feed", "PG&E")["says"] == waits.wait("feed")["says"]  # it's the same published range everywhere


# ---------- a must be running by date ----------


def then(by, own=0.4, both=0.6, roof=(10, None), bigger=(8, 24), level="yes", main=None, known=True, takes=1.0):
    plan = {"cases": {"grid": {"share": own}, "both": {"share": both}}, "need_mw": takes, "cap_mw": 2.0}
    ways = {"roof": roof and {"window": roof}, "service": {"window": bigger}}
    has = {"main": main, "known": known, "by": "typed" if known else "size"}
    return report.on_the_day(waits.when(by, TODAY), plan, has, {"level": level}, ways)


def test_the_months_left_run_to_the_first_of_the_month():
    assert waits.left("2027-01", TODAY) == pytest.approx(0.24, abs=0.01)
    assert waits.left("2027-12", TODAY) == pytest.approx(11.24, abs=0.01)
    assert waits.left("2026-03", TODAY) == 0  # that has passed, so nothing more gets built
    assert waits.spell("2027-10") == "October 2027"


@pytest.mark.parametrize(
    "by, ways, share, maybe, says",
    [
        (
            "2027-04",
            ("no", "no"),
            0.4,
            0.4,
            "Count on 40% in April 2027, since more power usually takes longer than that.",
        ),
        (
            "2027-10",
            ("no", "maybe"),
            0.4,
            1,
            "Count on 40% in October 2027, or all of it if a bigger service is done in time.",
        ),
        ("2029-01", ("maybe", "yes"), 1, 1, "Likely all of it in January 2029 with a bigger service."),
    ],
)
def test_a_date_counts_only_on_what_others_got_done_by_then(by, ways, share, maybe, says):
    got = then(by)
    assert (got["ways"]["roof"], got["ways"]["service"]) == ways
    assert (got["share"], got["maybe"], got["says"]) == (share, maybe, says)


def test_a_grid_that_may_have_to_grow_is_never_counted_on():
    got = then("2031-10", level="maybe", roof=None)
    assert got["ways"] == {"service": "maybe"} and got["share"] == 0.4


@pytest.mark.parametrize(
    "known, takes, says",
    [
        (True, 1.0, "It has the power already, so January 2027 doesn't wait on the utility."),
        (False, 1.0, "It likely has the power already, so January 2027 doesn't wait on the utility."),
        (True, 1.9, "It has the power already, but only just, so January 2027 doesn't wait on the utility."),
        (
            False,
            1.7,
            "It likely has the power already, but only just, so get the real amps before promising January 2027.",
        ),
    ],
)
def test_a_date_changes_nothing_for_a_floor_that_already_runs(known, takes, says):
    got = then("2027-01", own=1, both=1, known=known, takes=takes)
    assert got["share"] == 1 and not got["ways"] and not got["ask"] and got["says"] == says


def test_a_guess_is_never_something_to_count_on():
    assert then("2027-04", known=False)["says"].startswith("Likely 40%")


def test_a_date_says_when_the_utility_has_to_be_asked():
    assert then("2027-10")["ask"] == "Ask the utility soon. After February 2027 it would likely come too late."
    assert then("2029-01")["ask"] == "That counts on asking the utility by January 2027."
    assert then("2027-04")["ask"] == ""  # too late either way
    assert then("2027-02", main={"share": 1.0})["ask"] == ""  # that one is up to the landlord


def test_a_tenant_can_get_there_through_the_lease():
    got = then("2027-02", main={"share": 1.0})
    assert (
        got["share"] == 0.4 and got["says"] == "Count on 40% in February 2027, or all of it if the lease promises more."
    )


def test_more_time_never_means_less_floor():
    for level in ("yes", "maybe", "no"):
        days = [then(f"{2027 + q // 4}-{('01', '04', '07', '10')[q % 4]}", level=level) for q in range(24)]
        for key in ("share", "maybe"):
            assert [d[key] for d in days] == sorted(d[key] for d in days)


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


def test_amps_that_take_two_services_are_never_said_as_one():
    """4,007 amps take two services of 4,000, so "about 4,000" would read as asking for double."""
    assert report.amps(4007) == "4,010 amps" and report.amps(3960) == "4,000 amps" and report.amps(8020) == "8,020 amps"


def test_a_roof_waits_by_the_size_the_page_gives_it():
    """1.3 MW of panels never push out more than about 1 MW, but it goes by what is on the roof."""
    plan, ways = bought(amps=1200, sqft=130_000)
    assert plan["solar_mwp"] > 1 > plan["solar_peak_mw"]
    assert "more than a megawatt" in str(ways["roof"]["wait"])
