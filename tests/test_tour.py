"""A day of looking at buildings: a drive that makes sense, and plates that mean what the app says elsewhere."""

import itertools
import random

import pytest
from test_saved import HERE, save, web  # noqa: F401

from poprocks import service, tour
from poprocks.atlas import miles_between

ONTARIO, NEXT, FAR_OFF = (-117.60, 34.05), (-117.50, 34.05), (-87.90, 41.96)


def length(way, at):
    return sum(float(miles_between(*at[a], *at[b])) for a, b in zip(way, way[1:]))


def test_the_drive_never_doubles_back():
    """Seven stops can be tried in every order, so the best one is known."""
    rnd, longer = random.Random(7), []
    for _ in range(40):
        at = [(-117 + rnd.random() * 0.6, 34 + rnd.random() * 0.4) for _ in range(7)]
        [way] = tour.drives(at)
        assert sorted(way) == list(range(7)) and way[0] < way[-1]
        longer.append(length(way, at) / min(length(w, at) for w in itertools.permutations(range(7))))
    assert max(longer) < 1.15 and sum(longer) / len(longer) < 1.01


def test_stops_in_a_row_are_taken_in_a_row():
    at = [(-117 + x / 10, 34.0) for x in (3, 0, 4, 1, 2)]
    assert tour.drives(at) == [[1, 3, 4, 0, 2]]


def test_buildings_in_two_states_are_two_drives():
    assert tour.drives([ONTARIO, FAR_OFF, NEXT]) == [[0, 2], [1]]
    assert tour.drives([]) == [] and tour.drives([ONTARIO]) == [[0]]


def test_a_long_list_becomes_several_days_of_about_the_same_size():
    drives = tour.drives([(-117 + i / 50, 34.0) for i in range(23)])
    assert [len(d) for d in drives] == [8, 7, 8]
    assert sorted(itertools.chain(*drives)) == list(range(23))


def test_the_link_opens_the_whole_drive_and_names_a_spot_once():
    link = tour.directions([ONTARIO, ONTARIO, NEXT, FAR_OFF])
    assert "origin=34.050000%2C-117.600000&destination=41.960000%2C-87.900000" in link
    assert "waypoints=34.050000%2C-117.500000&" in link
    assert "origin" not in tour.directions([ONTARIO]) and "destination=34.05" in tour.directions([ONTARIO])


@pytest.mark.parametrize("need, likely", [(1200, 1000), (5700, 4100), (300, 4000), (60_000, 1000), (150, 100)])
def test_a_table_goes_from_what_is_likely_to_what_is_enough(need, likely):
    rows = tour.table(tour.MAINS, lambda n: min(1.0, n / need), likely)
    sizes, shares = [r["size"] for r in rows], [r["share"] for r in rows]
    assert 1 <= len(rows) <= tour.ROWS and sizes == sorted(sizes) and shares == sorted(shares)
    assert [s for s in shares if s >= service.ALL] == shares[-1:] or sizes[-1] == tour.MAINS[-1]


def plan(web, **asked):  # noqa: F811
    return web.get("/api/tour", params={"kind": "robotics", **asked}).json()


def test_a_plate_means_the_same_as_typing_it_in(web):  # noqa: F811
    save(web, note="Ask for the roof's warranty")
    [drive] = plan(web)
    [stop] = drive["stops"]
    assert stop["leg"] is None and drive["miles"] == 0 and stop["note"] == "Ask for the roof's warranty"
    for plate in stop["plates"]["mains"]:
        page = web.get("/api/building", params={**HERE, "kind": "robotics", "amps": plate["size"], "volts": 480}).json()
        assert page["service"]["share"] == plate["share"]
    kva = {p["size"]: p["share"] for p in stop["plates"]["transformers"]}
    asked = web.get("/api/building", params={**HERE, "kind": "robotics", "amps": 2500 * 1.2028, "volts": 480}).json()
    assert abs(kva[2500] - asked["service"]["share"]) <= 0.01


def test_a_tenant_gets_an_even_share_of_the_plates(web):  # noqa: F811
    save(web, space=100_000, suite="Suite B")
    [stop] = plan(web)[0]["stops"]
    for plate in stop["plates"]["mains"]:
        mine = plate["size"] * 100_000 / stop["building"]["sqft"]
        page = web.get("/api/building", params={**HERE, "kind": "robotics", "space": 100_000, "amps": mine}).json()
        assert abs(page["service"]["share"] - plate["share"]) <= 0.01


def test_a_service_at_a_high_voltage_only_has_the_transformer(web):  # noqa: F811
    save(web, amps=60, volts=12_470)
    [stop] = plan(web)[0]["stops"]
    assert stop["plates"]["mains"] == [] and stop["plates"]["transformers"][-1]["share"] >= service.ALL


def test_nothing_saved_is_no_drive(web):  # noqa: F811
    assert plan(web) == []
