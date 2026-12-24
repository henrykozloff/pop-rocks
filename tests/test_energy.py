"""The hourly simulation has to add up, or the blueprint is just decoration."""

import numpy as np
import pytest

from poprocks import energy, service
from poprocks.climate import Climate
from poprocks.plants import KINDS, MARGIN, ask_mw

PLACES = {"Phoenix": (-112.07, 33.45), "Kearney": (-99.08, 40.7), "Seattle": (-122.3, 47.6)}


@pytest.fixture(scope="module")
def climate():
    return Climate()


@pytest.fixture(scope="module", params=[(k, p) for k in ("robotics", "cells") for p in PLACES], ids=str)
def run(request, climate):
    kind, place = request.param
    sun, air = climate.at(*PLACES[place])
    return energy.plan(kind, 1_000_000, sun, air, 8.0, ask_mw(kind, 1_000_000))


def test_every_hour_balances(run):
    load, roof = np.array(run["load"]).sum(-1), np.array(run["solar"])
    for name, sun in (("grid", 0), ("solar", 1), ("battery", 0), ("both", 1)):
        c = run["cases"][name]
        assert np.allclose(np.array(c["grid"]) + np.array(c["battery"]) + roof * sun, load, atol=0.01), name


def test_the_battery_gives_back_only_what_it_took(run):
    for name in ("battery", "both"):
        flow = np.array(run["cases"][name]["battery"])
        out, taken = np.maximum(flow, 0).sum(1), np.maximum(-flow, 0).sum(1)
        assert np.allclose(out, taken * energy.ROUND_TRIP, atol=0.01 * run["battery_mwh"])
        assert np.abs(flow).max() <= run["battery_mwh"] / energy.BATTERY_HOURS + 0.01


def test_a_battery_never_raises_the_peak(run):
    cases = run["cases"]
    assert cases["battery"]["peak_mw"] <= cases["grid"]["peak_mw"]
    assert cases["both"]["peak_mw"] <= cases["solar"]["peak_mw"]


def test_the_plant_stays_inside_what_it_asked_for(run):
    assert run["peak_mw"] <= run["ask_mw"] * 1.02
    assert run["mw"] == pytest.approx(run["ask_mw"] / MARGIN, rel=0.02)


def test_the_sun_is_up_at_noon_and_down_at_midnight(climate):
    for spot in PLACES.values():
        sun, _ = climate.at(*spot)
        assert (sun[:, 0] == 0).all() and (sun[:, 12] > 100).all()
        assert sun[5].sum() > sun[11].sum()  # June beats December


def test_phoenix_makes_more_than_seattle(climate):
    yearly = {p: (climate.at(*at)[0].sum(1) * energy.DAYS).sum() for p, at in PLACES.items()}
    assert yearly["Phoenix"] > yearly["Kearney"] > yearly["Seattle"]


@pytest.mark.parametrize("kind", KINDS)
def test_the_load_is_split_fully(kind):
    assert sum(KINDS[kind]["shares"].values()) == pytest.approx(1, abs=0.001)


def test_hours_are_clock_hours(climate):
    """El Paso and Midland share the sun, not the clock: by El Paso's clock the July sun comes up an hour earlier."""
    first = lambda county, *spot: int(np.argmax(climate.at(*spot, county)[0][6] > 0))
    assert first("Midland|TX", -103.0, 31.9) - first("El Paso|TX", -103.0, 31.9) == 1


def test_a_spot_halfway_between_two_hours_goes_the_same_way_everywhere(climate):
    """Phoenix and Tampa both sit on a line between two of NASA's slices. Noon has the most sun in either one."""
    for county, spot in {"Maricopa|AZ": (-112.5, 33.45), "Hillsborough|FL": (-82.5, 27.95)}.items():
        year = climate.at(*spot, county)[0].sum(0)
        assert int(np.argmax(year)) in (12, 13), county


def test_cells_are_mostly_ovens_and_dry_rooms():
    shares = KINDS["cells"]["shares"]
    assert shares["heat"] + shares["air"] > 0.7


def test_hot_places_need_more_for_the_same_floor():
    hot, cold = (np.tile(t + 8 * np.sin(np.linspace(-np.pi / 2, 1.5 * np.pi, 24)), (12, 1)) for t in (28.0, 8.0))
    assert energy.peak("warehouse", 1, hot) > 1.1 * energy.peak("warehouse", 1, cold)


def test_a_roof_helps_a_building_too_small_for_its_own_lights():
    sun, air = (
        np.tile(np.clip(np.sin(np.linspace(-np.pi / 2, 1.5 * np.pi, 24)), 0, None) * 800, (12, 1)),
        np.full((12, 24), 20.0),
    )
    plan = energy.plan("robotics", 500_000, sun, air, 9, ask_mw("robotics", 500_000), service.mw_of(400))
    assert plan["starved"] and max(plan["cases"]["solar"]["load"][6]) > 1.3 * max(plan["cases"]["grid"]["load"][6])


@pytest.mark.parametrize("space", [5_000, 7_000, 7_500, 11_000, 40_000])
def test_a_tenants_share_does_not_jump_with_a_few_more_square_feet(space):
    air, cap = np.full((12, 24), 25.0), service.mw_of(service.usual_amps(space, 400_000))
    runs = lambda sqft, cap: energy.running("robotics", sqft, air * 0, air, ask_mw("robotics", sqft), cap)
    here = runs(space, cap)
    assert here == pytest.approx(runs(space * 1.02, service.mw_of(service.usual_amps(space * 1.02, 400_000))), abs=0.02)
    # A small plant takes more for each square foot, so an even share of the amps never does better than the whole roof
    assert here <= runs(400_000, service.mw_of(3000)) + 0.011
