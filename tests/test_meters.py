"""The metered buildings and plants in data/clean, and the rules scripts/build_meters.py keeps them by."""

import csv
import sys
from pathlib import Path
from statistics import median

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_meters as meters

from poprocks.atlas import miles_between
from poprocks.plants import KINDS, run_watts


def rows(name):
    return list(csv.DictReader((ROOT / "data" / "clean" / f"{name}.csv").open(encoding="utf-8")))


def test_a_peak_has_to_fit_the_year():
    assert meters.true_peak(200, 876_000) == 200  # 100 kW on average
    assert meters.true_peak(90, 876_000) is None  # less than the average
    assert meters.true_peak(5000, 876_000) is None  # fifty times it


def test_mixed_up_units_and_empty_buildings_are_left_out():
    assert meters.believable("Warehouse", 100_000, 500_000)
    assert not meters.believable("Warehouse", 120_000, 160_000_000)
    assert not meters.believable("Warehouse", 1_000_000, 300)
    assert not meters.believable("Factory", 40_000, 1_000_000)


def test_one_row_a_building_and_the_newest_year_wins():
    report = {"source_id": "7", "type": "Warehouse", "sqft": 100_000}
    old, new = {**report, "year": 2023, "bought": 400_000}, {**report, "year": 2025, "bought": 300_000}
    assert [r["year"] for r in meters.clean("Seattle", [old, new])] == [2025]
    assert [r["year"] for r in meters.clean("Seattle", [old, {**new, "bought": 0}])] == [2023]
    assert not meters.clean("Seattle", [{**old, "year": 2016}])


def test_a_warehouse_that_became_an_office_is_left_out():
    was = {"source_id": "7", "type": "Warehouse", "sqft": 100_000, "year": 2023, "bought": 400_000}
    assert not meters.clean("Seattle", [was, {"source_id": "7", "year": 2025, "type": None}])
    assert meters.clean("Seattle", [was, {"source_id": "7", "year": 2022, "type": None}])


def test_a_roof_needs_two_reasons():
    here, next_door = {"id": 1, "sqft": 100_000}, {"id": 2, "sqft": 205_000}
    assert meters.pick(150_000, here, False, here, "address") is here  # address and coordinates agree
    assert meters.pick(200_000, here, True, next_door, "address") is next_door  # they don't, so the size decides
    assert meters.pick(104_000, here, False, None, "") is here
    assert meters.pick(190_000, here, False, None, "") is None


def test_a_building_with_two_floors_has_half_the_roof():
    here, next_door = {"id": 1, "sqft": 100_000}, {"id": 2, "sqft": 105_000}
    assert meters.pick(195_000, here, True, None, "") is here  # the coordinates are inside its walls
    assert meters.pick(195_000, None, False, here, "address") is here
    assert meters.pick(195_000, None, False, here, "street") is None
    assert meters.pick(195_000, here, True, next_door, "address") is None  # one says this and one says that


def test_house_numbers():
    assert meters.door("57-48 49th Place", "NY") == ("57-48", "49")
    assert meters.door("2012-2054 Zanker Road", "CA")[0] == "2012"
    assert meters.across("9125", "9130") and not meters.across("9125", "9151")


def test_the_files_hold_what_they_say(engine):
    buildings, known = rows("metered_buildings"), engine.buildings.middles
    at = lambda r: tuple(map(float, r["building"].split(",")))
    spots = [at(r) for r in buildings if r["building"]]
    assert len(spots) == len(set(spots)) > 3000
    assert sum(s in known for s in spots) > 0.99 * len(spots)  # a rebuild of the buildings may drop a few
    placed = [r for r in buildings if r["building"] and r["lon"]]
    miles = sorted(miles_between(float(r["lon"]), float(r["lat"]), *at(r)) for r in placed)
    assert miles[int(len(miles) * 0.95)] < 0.2  # the rest have the right address, and coordinates that are off
    for r in buildings + rows("metered_plants") + rows("metered_survey"):
        assert float(r["kwh_sqft"]) == pytest.approx(int(r["kwh"]) / int(r["sqft"]), abs=0.02)
        assert not r.get("peak_kw") or int(r["peak_kw"]) >= int(r["kwh"]) / 8760 * 0.98 - 1


def test_robot_warehouses_match_the_meters_and_the_roofs(engine):
    metered = {(r["source"], r["source_id"]): r for r in rows("metered_buildings")}
    for r in csv.DictReader((ROOT / "data" / "truth" / "robot_warehouses.csv").open(encoding="utf-8")):
        assert r["quote"] and r["url"].startswith("https://") and r["meter_url"].startswith("https://")
        here = r["building"] and engine.buildings.at(*map(float, r["building"].split(",")))
        assert not here or here["sqft"] == int(r["sqft"])
        same = metered.get((r["source"], r["source_id"]))
        assert not same or same["kwh"] == r["kwh"]


def test_the_plan_is_what_real_plants_take():
    """The middle of the plants that never stop, for every kind the app says it measured, small and big ones alike."""
    import benchmark_meters as bench

    plants = bench.load("metered_plants")
    for kind in (k for k, v in KINDS.items() if v["plants"]):
        real = bench.nonstop(plants, kind)
        assert len(real) == KINDS[kind]["plants"]
        ratio = [r["peak_kw"] * 1000 / r["sqft"] / run_watts(kind, r["sqft"]) for r in real]
        assert median(ratio) == pytest.approx(1, abs=0.1), kind
    small, big = (
        median(
            r["peak_kw"] * 1000 / r["sqft"] / run_watts(kind, r["sqft"])
            for kind in KINDS
            if KINDS[kind]["plants"]
            for r in bench.nonstop(plants, kind)
            if low <= r["sqft"] < high
        )
        for low, high in ((50_000, 100_000), (400_000, 1_000_000))
    )
    assert 0.85 < small < 1.2 and 0.85 < big < 1.2
