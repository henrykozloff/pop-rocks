"""Which buildings are on the map, and which of them a search may suggest."""

import re
import sys
from datetime import date

import pytest
from sqlalchemy import select

from poprocks import report, scout, shortlist, waits
from poprocks.buildings import buildings
from poprocks.db import ROOT
from poprocks.unfit import is_data_center

HENDERSON = {"lon": -88.0222, "lat": 41.6982, "kind": "electronics"}


@pytest.fixture(scope="module")
def build():
    """The script that makes the list. What it reads with isn't part of the app."""
    pytest.importorskip("pyarrow")
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_buildings

    return build_buildings


def test_the_map_has_no_tanks_blanks_or_shops(engine):
    c = buildings.c
    rows = engine.buildings._rows(select(c.name, c.address, c.city, c.use))
    assert not any("<null>" in f"{r['name']} {r['address']} {r['city']}".lower() for r in rows)
    names = {r["name"].lower() for r in rows if r["use"] != "Warehouse"}
    assert not re.search(r"\breservoir\b|cooling tower|water treatment", " | ".join(names))
    assert not {"hy-vee", "albertsons", "winn-dixie", "best western"} & names
    assert "Walmart DC 3006" in {r["name"] for r in rows}  # where a chain keeps its goods stays


@pytest.mark.parametrize(
    "name, cls, sqft, stays",
    [
        ("Hy-Vee", "", 80_000, False),
        ("Hy-Vee", "", 600_000, True),
        ("Hy-Vee", "warehouse", 80_000, True),
        ("Woods Supermarket", "", 60_000, False),
        ("Metal Supermarkets", "", 60_000, True),
        ("Acme Tool", "", 60_000, True),
    ],
)
def test_a_shop_goes_and_its_warehouse_stays(build, name, cls, sqft, stays):
    chains = build.chains(
        ["Hy-Vee", "Hy-Vee #1204", "Acme Tool"], ["supermarket", "retail", "industrial"], [80_000] * 3
    )
    assert build.is_store(name, cls, sqft, chains) != stays


def test_water_works_go_and_the_firms_that_build_them_stay(build):
    for name in "Towson Reservoir", "Pelton Dam", "Cooling Tower 2", "Queen Lane Water Treatment Plant 2":
        assert build.WATER.search(name)
    for name in "Van Dam Machine", "World Water Works", "Filtration Group", "Beaver Dam Warehouse":
        assert not build.WATER.search(name)


def test_the_town_is_in_the_buildings_own_state(build):
    towns = {"03820": "Dover, NH"}
    assert build.town("", "NH", "03820", towns) == "Dover"
    assert build.town("", "ME", "03820", towns) == ""  # so the closest town in Maine stands in


@pytest.mark.parametrize(
    "lon, lat, need, never",
    [
        (-97.7553, 32.2346, 140_000, "Comanche Peak"),
        (-76.269, 39.759, 65_000, "Peach Bottom"),
        (-77.4875, 39.0437, 200_000, "Amazon IAD-"),
        (-90.1300, 38.6950, 60_000, "Hot Strip"),
        (-105.3800, 44.2900, 100_000, "Wyodak"),
    ],
)
def test_no_power_station_mill_or_data_center_is_suggested(engine, lon, lat, need, never):
    b = engine.buildings
    ids = b.near(lon, lat, 25_000)
    named = [r["id"] for r in b.get(ids) if never in f"{r['name']} {r['address']}"]
    assert named and not b.offered[named].any()  # still on the map
    assert not set(named) & set(shortlist.inside(b, None, (lon, lat), 15).tolist())


def test_heavy_ones_are_few(engine):
    b = engine.buildings
    assert 1000 < (~b.offered).sum() < 2500 and 500 < b.data_center.sum() < 1200


def test_a_data_centers_page_says_the_guess_is_not_for_it():
    row = {"name": "Digital Realty ACC5", "address": "", "use": "Industrial", "sqft": 300_000}
    guess = {"amps": 2500, "known": False, "by": "size"}
    assert is_data_center(row) and "looks like a data center" in report.usually(guess, row, 480)
    assert "data center" not in report.usually({**guess, "known": True, "by": "typed"}, row, 480)
    assert "data center" not in report.usually(guess, {**row, "name": "Meta Tool Technologies"}, 480)


@pytest.mark.parametrize("typed", [{}, {"amps": 5000}, {"space": 50_000, "main": 2000}, {"mw": 3}])
def test_easier_ones_run_at_least_as_much_floor_as_the_page_says(engine, typed):
    here = engine.building(**HENDERSON, **typed)
    for other in engine.easier(**HENDERSON, **typed):
        assert other["share"] >= here["service"]["share"]
        assert other["share"] * other["sqft"] >= here["service"]["share"] * here["sqft"]
        assert 0.75 < other["sqft"] / here["sqft"] < 1.5


def test_easier_never_offers_part_of_a_mill(engine):
    b = engine.buildings
    for lon, lat, kind in (-87.49215, 41.59782, "robotics"), (-91.31767, 30.7103, "food"):
        for other in engine.easier(lon, lat, kind):
            assert b.offered[b.at(other["lon"], other["lat"])["id"]]


@pytest.mark.parametrize("kind, need, states", [("coldstore", 150_000, ("PA",)), ("robotics", 300_000, ("IL",))])
def test_all_of_it_means_the_same_in_the_list_and_on_the_page(engine, kind, need, states):
    for pick in engine.find(kind, need, states)["picks"]:
        page = engine._powered(engine.buildings.get([pick["id"]])[0], kind, space=need)
        assert (pick["says"] in ("runs", "just")) == (page["service"]["share"] >= 0.995)


DAY = waits.when("2029-10", date(2026, 12, 24))


@pytest.mark.parametrize("kind, need, near", [("food", 200_000, (-117.65, 34.06)), ("food", 400_000, (-93.6, 41.6))])
def test_a_date_puts_the_ones_that_make_it_first(engine, kind, need, near):
    dated = engine.find(kind, need, None, near, DAY)["picks"]
    whole = [p["says"] in ("runs", "just") for p in dated]
    assert whole == sorted(whole, reverse=True)
    b, poor, floor = engine.buildings, [], []
    for p in dated[sum(whole) :]:
        poor.append((b.factory[p["id"]] and b.named[p["id"]]) or b.height[p["id"]] < shortlist.LOW or b.shop[p["id"]])
        floor.append(round(p["day"]["share"] * min(p["sqft"], need), -4))
    assert poor == sorted(poor)  # a low roof or somebody's plant comes after the rest, with a date too
    for group in (True, False):
        those = [f for f, is_poor in zip(floor, poor) if is_poor == group]
        assert those == sorted(those, reverse=True)


def test_a_list_and_the_page_it_opens_say_the_same_about_a_date(engine):
    for kind, need, near in ("coldstore", 500_000, (-84.39, 33.75)), ("vehicles", 250_000, (-83.0, 39.96)):
        for p in engine.find(kind, need, None, near, DAY)["picks"]:
            space = need if p["sqft"] > need * 1.02 else None  # the same rule as openMatch in web/src/app.tsx
            assert engine.building(p["lon"], p["lat"], kind, space=space, by=DAY)["day"] == p["day"]


def test_a_site_measured_to_its_limit_stays_for_a_bigger_plant(engine):
    biggest = {"acres": 356}
    assert scout.fits(biggest, 5_000_000) and not scout.fits({"acres": 158}, 5_000_000)
    found = engine.scout("cells", 5_000_000, None)
    assert found["room"] > 1000
    site = engine.site("cells", 5_000_000, None, site_id=found["picks"][0]["id"])
    land = next(r for g in site["groups"] for r in g["rows"] if r["label"] == "Open land in one piece")
    assert land["value"].startswith("At least") and "No land past that was measured" in str(land)


@pytest.mark.parametrize("need, near", [(150_000, (-119.8138, 39.5296)), (200_000, (-96.797, 32.7767))])
def test_a_date_keeps_the_ones_a_better_lease_would_do(engine, need, near):
    """A lease takes nothing to build, so those come before the ones that would need a bigger service."""
    ever, then = (engine.find("robotics", need, None, near, by) for by in (None, DAY))
    leased = lambda found: sum(p["says"] == "lease" for p in found["picks"])
    assert leased(ever) and leased(then) >= 0.7 * leased(ever)
    assert ever["lease"] >= leased(ever)  # and the count is never less than the list shows
