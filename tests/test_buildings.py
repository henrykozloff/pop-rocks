"""Real buildings: finding one, and how much of its floor its own power can run."""

import csv
import re

import numpy as np
import pytest
from sqlalchemy import select

from poprocks import energy, report, service
from poprocks.buildings import Buildings, buildings, clash, is_factory, key, matches
from poprocks.db import ROOT
from poprocks.plants import KINDS, STORAGE_WATTS, ask_mw
from poprocks.service import FACTOR, STEADY

AIR = np.full((12, 24), 25.0)
SUN = np.tile(np.maximum(0, 900 * np.sin((np.arange(24) - 6) / 12 * np.pi)), (12, 1))
CORONA = (-117.58144, 33.87937)  # 301 S Lincoln Ave, Corona, California


@pytest.fixture(scope="module")
def known():
    return Buildings()


def test_an_address_reads_the_same_however_it_is_typed():
    assert key("1200 North Main Street") == key("1200 n. main st")
    assert matches(["main", "st"], ["n", "main", "st", "dallas", "tx"])
    assert not matches(["oak", "st", "dallas"], ["n", "main", "st", "dallas", "tx"])  # the street has to be right


def test_a_search_and_a_click_find_the_same_building(known):
    found = known.search("301 S Lincoln Ave Corona")[0]
    row = known.at(*CORONA)
    assert (found["lon"], found["lat"]) == (row["lon"], row["lat"]) and row["address"] == "301 S Lincoln Ave"
    assert known.at(-117.0, 36.5) is None  # Death Valley


def test_every_building_opens_from_its_own_middle(known):
    """On an L the middle is outside the walls, and a neighbor can be closer to it. A few are on the map twice."""
    spots = list(zip(known.lon.tolist(), known.lat.tolist()))
    ids = [known.middles[spot] for spot in spots]
    assert [spots[i] for i in ids] == spots and sum(i != k for i, k in enumerate(ids)) < 100
    assert known.at(-87.26027, 33.18323)["address"] == "1 Mercedes Drive"
    assert known.at(-91.50575, 44.24769)["address"] == "225 West Harrison Street"


def test_what_has_to_be_right_in_an_address():
    town = ["columbus", "oh", "43215"]
    assert matches(["500", "w", "main"][1:], ["main", "st"], town)  # the map leaves out a side
    assert matches(["main", "st", "colu"], ["w", "main", "st"], town)  # half typed
    assert not matches(["main", "st", "dallas"], ["w", "main", "st"], town)
    assert not matches(["dallas", "st"], ["main", "st"], ["dallas", "tx"])  # the street isn't the town
    assert not matches(["n", "campus", "ave"], ["s", "campus", "ave"])
    assert clash(["n", "main", "st"], ["s", "main", "st"]) and not clash(["main", "st"], ["s", "main", "st"])


def test_every_building_is_one_someone_could_automate(known):
    names = [r["name"] for r in known._rows(select(buildings.c.name))]
    assert len(known) > 200_000
    assert 50_000 <= known.sqft.min() and known.sqft.max() < 6_500_000
    # Rented rooms, prisons, malls and ball courts are big too, and nobody would put a robot line in one
    no = r"(?i)\b(self[- ]?storage|mini storage|public storage|cubesmart|storquest|prison|corrections|outlet mall|trampoline)\b"
    assert not [n for n in names if re.search(no, n)]
    # One roof is one building
    assert len({*zip(known.lon.round(5), known.lat.round(5))}) == len(known)


def test_the_outline_is_as_big_as_it_says(known):
    row = known.at(*CORONA)
    assert known.outline(row, *CORONA).area * 10.7639 == pytest.approx(row["sqft"], rel=0.05)


@pytest.mark.parametrize("building_id", [77330, 192817])
def test_an_outline_that_crosses_itself_still_opens(engine, building_id):
    """The first crosses itself, and the second is two halves that only touch at a corner."""
    row = engine.buildings.get([building_id])[0]
    walls = engine.buildings.outline(row, row["lon"], row["lat"])
    assert walls.is_valid and walls.area * 10.7639 == pytest.approx(row["sqft"], rel=0.05)
    assert engine.building(row["lon"], row["lat"], "vehicles", amps=40_000, volts=208)["answer"]


def run(kind, sqft, amps, helped=False):
    return energy.running(kind, sqft, SUN, AIR, ask_mw(kind, sqft), service.mw_of(amps), helped)


@pytest.mark.parametrize("kind", KINDS)
def test_more_amps_never_run_less_floor(kind):
    got = [run(kind, 400_000, a) for a in (600, 1200, 2000, 4000, 40_000)]
    assert got == sorted(got) and got[-1] == 1


@pytest.mark.parametrize("kind", KINDS)
def test_a_roof_and_a_battery_never_hurt(kind):
    assert run(kind, 300_000, 2000, True) >= run(kind, 300_000, 2000)


def test_the_map_and_the_report_agree():
    sqft, amps = np.array([60_000, 250_000, 900_000.0]), np.array([1200, 2000, 4000])
    fast = energy.shares("electronics", sqft, np.zeros(3, int), AIR.reshape(1, -1), service.mw_of(1) * amps)
    slow = [run("electronics", s, a) for s, a in zip(sqft, amps)]
    assert np.allclose(fast, slow, atol=0.011)


def test_the_day_never_draws_past_the_service():
    cap = service.mw_of(2000)
    plan = energy.plan("electronics", 300_000, SUN, AIR, 10, ask_mw("electronics", 300_000), cap)
    for name, case in plan["cases"].items():
        assert 0 < case["share"] < 1 and np.max(case["grid"]) <= cap * 1.02, name


def test_switchgear_comes_in_the_sizes_it_is_sold_in():
    assert service.order(1100) == (1, 1200)
    assert service.order(9000) == (3, 4000)
    assert service.mw_of(service.amps_for(1.5)) == pytest.approx(1.5)


def test_another_voltage_keeps_the_guessed_power():
    """The guess is about 480 volts. At any other voltage it's the amps that change, not what the building can carry."""
    for volts in (208, 240, 4160, 12_470):
        assert service.mw_of(service.usual_amps(300_000, volts=volts), volts) == pytest.approx(
            service.mw_of(service.usual_amps(300_000)), rel=0.08
        )


def test_a_usual_service_always_carries_a_plain_warehouse():
    sqft = np.arange(50_000, 6_000_000, 50_000)
    assert (service.mw_of(1) * service.usual_all(sqft) > sqft * STORAGE_WATTS / 1e6 * 1.1).all()


def test_nothing_passes_through_more_than_the_service_carries():
    """Not in, and not back out when the roof makes more than the floor uses. That sun is counted as wasted."""
    for amps in (100, 800, 2000):
        cap = service.mw_of(amps)
        got = energy.plan("robotics", 500_000, SUN, AIR, 9, ask_mw("robotics", 500_000), cap)
        for case in got["cases"].values():
            assert np.abs(case["grid"]).max() <= cap + 0.011
        assert got["cases"]["solar"]["wasted_mwh"] > 0 and got["cases"]["grid"]["wasted_mwh"] == 0
        assert got["starved"] == (amps < 1000)


def test_factories_start_from_what_factories_use(known):
    """The middle one of the real listings is within a third of the guess, for warehouses and factories alike."""
    off = {"Warehouse": [], "Factory": []}
    for r in csv.DictReader((ROOT / "data" / "truth" / "services.csv").open(encoding="utf-8")):
        has = float(r["amps"]) if r["amps"] else service.amps_for(1) * STEADY * FACTOR * float(r["mw"])
        off[r["use"]].append(service.usual_amps(float(r["sqft"]), factory=r["use"] == "Factory") / has)
    assert all(2 / 3 < np.median(v) < 4 / 3 for v in off.values()), off
    assert 1000 < known.factory.sum() < 1300


@pytest.mark.parametrize(
    "name, use, yes",
    [
        ("Benton Foundry, Inc", "Industrial", True),
        ("", "Factory", True),
        ("Niles Public Works", "Industrial", False),
        ("Factory Direct Furniture", "", False),
        ("The Factory at Franklin", "", False),
    ],
)
def test_what_counts_as_a_factory(name, use, yes):
    assert is_factory({"name": name, "use": use}) is yes


def test_solar_is_sized_for_a_dull_day():
    """A roof and a battery reach further on an average day than on the dull one the answer is given for."""
    from poprocks.climate import Climate

    dull = Climate().dull(-117.65, 34.06)
    assert dull.shape == (12,) and (dull > 0).all() and (dull <= 1).all()
    assert dull[6] > dull[0]  # a July day in Ontario, California is steadier than a January one


def test_big_services_are_counted_at_a_higher_voltage():
    has = {"amps": 700, "volts": 12_470, "known": True}
    said = report.bigger(has, {"need_mw": 20})
    assert "12,470 volts" in said and "raise" in said


def test_every_town_is_put_where_its_buildings_are(known):
    """Two averages without names came back as one, so 6,002 towns sat at 40 east instead of 80 west."""
    towns = known.towns()
    assert all(-125 < lon < -66 and 24 < lat < 50 for _, _, lon, lat, _ in towns)
    medley = next(t for t in towns if t[:2] == ("Medley", "FL"))
    assert medley[2:4] == pytest.approx((-80.35, 25.86), abs=0.05)


def test_every_address_starts_with_a_number_and_every_town_has_a_name(engine):
    """ "(14741) Ave" and "Hwy 11 N Highway 11 North" were titles once, and "03" was a town in Iowa."""
    b = engine.buildings
    with b.engine.connect() as conn:
        rows = conn.exec_driver_sql("select address, city from buildings where address != ''").all()
    assert not [a for a, _ in rows if not re.match(r"[NSEW]?\d", a)]
    assert not [
        a for a, _ in rows if re.search(r"\d(?:ST|ND|RD|TH|St|Nd|Rd|Th)\b|^\d+ 0 ", a)
    ]  # "209TH Ave", "750 0 Main St"
    towns = {c or "" for _, c in rows}
    assert not [c for c in towns if re.search(r"\d|\(", c)]
    assert not towns & {"Baton Rouge City", "Leesburg Town", "District Four", "Uninc Doug", "Rural"}
    assert towns >= {"Baton Rouge", "Leesburg", "Salt Lake City", "Culver City", "Kansas City"}


def test_names_are_spelled_the_way_people_there_do(known):
    with known.engine.connect() as conn:
        rows = [(r.address or "", f"{r.city}, {r.state}") for r in conn.execute(select(buildings))]
    towns = {t for _, t in rows}
    assert towns >= {"Winston-Salem, NC", "McKinney, TX", "St. Louis, MO", "O'Fallon, MO", "Lee's Summit, MO"}
    assert towns >= {"Croton-on-Hudson, NY", "DFW Airport, TX", "Fair Lawn, NJ", "St. George, LA", "McLean, VA"}
    assert not [t for t in towns if re.search(r"\bMc [A-Z]|\bMc[a-z]{3}|\bO (?!Lakes)|O'[a-z]| City City", t)]
    assert not towns & {"Sarpy, NE", "Natrona, WY", "North Metro, GA", "Wmat, AZ", "Elizabethport, NJ"}
    streets = {a.partition(" ")[2] for a, _ in rows}
    assert streets >= {"West McDowell Road", "McCart Avenue", "Mark IV Parkway"}
    assert ("17-01 Pollitt Drive", "Fair Lawn, NJ") in rows
