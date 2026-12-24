"""The metered buildings and plants in data/clean, and the rules scripts/build_meters.py keeps them by."""

import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_meters as meters

from poprocks.atlas import miles_between


def rows(name):
    return list(csv.DictReader((ROOT / "data" / "clean" / f"{name}.csv").open()))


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
    # unless only the older one says what the peak was
    assert [r["year"] for r in meters.clean("Seattle", [{**old, "peak_kw": 120}, new])] == [2023]


def test_a_roof_needs_two_reasons():
    here, next_door = {"id": 1, "sqft": 100_000}, {"id": 2, "sqft": 205_000}
    assert meters.pick(150_000, here, here) is here  # address and coordinates agree
    assert meters.pick(200_000, here, next_door) is next_door  # they don't, so the size decides
    assert meters.pick(104_000, here, None) is here
    assert meters.pick(150_000, here, next_door) is None


def test_the_files_hold_what_they_say(engine):
    buildings = rows("metered_buildings")
    ids = [int(r["building"]) for r in buildings if r["building"]]
    assert len(ids) == len(set(ids)) > 3000
    placed = [r for r in buildings if r["building"] and r["lon"]]
    at = [(engine.buildings.lon[i], engine.buildings.lat[i]) for i in (int(r["building"]) for r in placed)]
    miles = sorted(miles_between(float(r["lon"]), float(r["lat"]), *spot) for r, spot in zip(placed, at))
    assert miles[int(len(miles) * 0.95)] < 0.2  # the rest have the right address, and coordinates that are off
    for r in buildings + rows("metered_plants") + rows("metered_survey"):
        assert float(r["kwh_sqft"]) == pytest.approx(int(r["kwh"]) / int(r["sqft"]), abs=0.02)
        assert not r["peak_kw"] or int(r["peak_kw"]) >= int(r["kwh"]) / 8760 * 0.98 - 1
