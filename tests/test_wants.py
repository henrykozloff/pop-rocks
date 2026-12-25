"""A client who names the service they need, in amps, instead of leaving it to an estimate."""

import csv
import io

import pytest
from fastapi.testclient import TestClient

from poprocks import service
from poprocks.api import create
from poprocks.engine import part_of

NEAR, KIND, NEED = (-117.6, 34.05), "robotics", 200_000
WANTS = [1000, 2000, 4000, 8000]


@pytest.fixture(scope="module")
def web():
    with TestClient(create(), base_url="http://127.0.0.1:47615") as client:
        yield client


@pytest.mark.parametrize("wants", WANTS)
def test_the_list_and_the_page_agree(engine, wants):
    found = engine.find(KIND, NEED, near=NEAR, wants=wants)
    assert found["takes"] == wants
    for p in found["picks"][:6]:
        page = engine._tried(engine.buildings.get([p["id"]])[0], KIND, space=part_of(p, NEED), wants=wants)["service"]
        assert page["need_amps"] == wants and page["amps"] == pytest.approx(p["amps"], rel=0.002)
        assert (page["share"] >= 0.999) == (p["says"] in ("runs", "just"))


def test_every_building_that_runs_it_has_the_amps(engine):
    for wants in WANTS:
        for p in engine.find(KIND, NEED, near=NEAR, wants=wants)["picks"]:
            if p["says"] in ("runs", "just"):
                assert p["amps"] >= 0.98 * wants
            else:
                assert p["amps"] < wants


def test_more_amps_never_find_more_buildings(engine):
    found = [engine.find(KIND, NEED, near=NEAR, wants=w) for w in WANTS]
    does = [f["does"] + f["poor"] for f in found]
    assert does == sorted(does, reverse=True) and does[0] > does[-1]


@pytest.mark.parametrize("wants", [400, 1200, 1600, 2500, 4000, 10_000])
def test_a_round_number_of_amps_stays_that_number(wants):
    assert round(service.amps_for(service.mw_of(wants))) == wants
    assert service.order(service.mw_of(wants)) in (service.order(service.mw_of(wants * 0.999)), wants)


def test_the_page_names_the_amps_the_client_asked_for(web):
    here = {"lon": -117.74146, "lat": 34.02067, "kind": KIND}
    page = web.get("/api/building", params={**here, "wants": 9000}).json()
    assert page["wants"] == 9000 and "Your client asks for 9,000 amps at 480 volts" in page["answer"]["why"]
    letters = [a["letter"] for a in page["call"]["ask"]]
    assert any("9,000 amps at 480 volts" in t for t in letters)
    low = web.get("/api/building", params={**here, "wants": 9000, "volts": 208}).json()
    assert "9,000 amps at 480 volts, which is about" in low["answer"]["why"]


def test_other_kinds_keep_their_own_estimate(web):
    here = {"lon": -117.74146, "lat": 34.02067, "kind": KIND}
    plain, asked = (web.get("/api/building", params={**here, **w}).json() for w in ({}, {"wants": 9000}))
    amps = [{o["id"]: o["amps"] for o in page["others"]} for page in (plain, asked)]
    assert amps[1].pop(KIND) == 9000 and amps[0].pop(KIND) != 9000
    assert amps[0] == amps[1]


def test_the_spreadsheets_say_what_was_asked(web):
    where = {"lon": NEAR[0], "lat": NEAR[1], "kind": KIND, "need": NEED}
    asks = "Amps your client asks for, at 480 volts"
    row = next(csv.DictReader(io.StringIO(web.get("/api/find.csv", params={**where, "wants": 4000}).text)))
    assert float(row[asks]) == 4000 and int(row["Amps they'd likely get, at 480 volts"]) >= 3900
    assert asks not in web.get("/api/find.csv", params=where).text
    pasted = {"text": "3800 E Philadelphia St, Ontario, CA, 248,738 SF, 2000 amps", "kind": KIND}
    assert asks in web.post("/api/list.csv", json={**pasted, "wants": 4000}).text
    assert asks not in web.post("/api/list.csv", json=pasted).text


@pytest.mark.parametrize("wrong", [0, 49, 400_001, "lots", "nan"])
def test_amps_nobody_would_ask_for_are_refused(web, wrong):
    params = {"lon": NEAR[0], "lat": NEAR[1], "kind": KIND, "need": NEED, "wants": wrong}
    assert web.get("/api/find", params=params).status_code == 422


def test_a_letter_asks_for_the_clients_own_number(engine):
    picks = engine.find(KIND, NEED, near=(-84.39, 33.75), wants=4000)["picks"]
    told = engine.letters(picks, KIND, None, NEED, 4000)
    assert told and all("4,000 amps at 480 volts" in t for t in told)


def test_smaller_buildings_share_what_was_asked(engine):
    """Four of 50,000 square feet were promised once, and then each was held against all of the amps."""
    found = engine.find(KIND, NEED, near=(-96.8067, 32.7831), wants=3000)
    split = found["split"]
    assert found["does"] == 0 and split == {"count": 4, "sqft": 50_000, "wants": 750}
    assert engine.find(KIND, split["sqft"], near=(-96.8067, 32.7831), wants=split["wants"])["does"] > 4


def test_a_client_who_asks_for_a_hundred_times_more(engine):
    """A hundred amps run less than one percent of what they want. The page broke on dividing by the nothing it used."""
    at = engine.find(KIND, NEED, near=NEAR)["picks"][0]
    page = engine.building(at["lon"], at["lat"], KIND, wants=30_000, amps=100, volts=480)
    grid = page["energy"]["cases"]["grid"]
    assert (grid["share"], grid["bought_mwh"], grid["own_share"]) == (0, 0, 0)
