"""A client who names the service they need, in amps, instead of leaving it to an estimate."""

import csv
import io

import pytest
from fastapi.testclient import TestClient

from poprocks import service
from poprocks.api import create
from poprocks.engine import part_of
from poprocks.service import Asked, asked

NEAR, KIND, NEED = (-117.6, 34.05), "robotics", 200_000
WANTS = [Asked(1000), Asked(2000), Asked(4000), Asked(8000)]


@pytest.fixture(scope="module")
def web():
    with TestClient(create(), base_url="http://127.0.0.1:47615") as client:
        yield client


@pytest.mark.parametrize("wants", WANTS, ids=str)
def test_the_list_and_the_page_agree(engine, wants):
    found = engine.find(KIND, NEED, near=NEAR, wants=wants)
    assert found["takes"] == wants.amps
    for p in found["picks"][:6]:
        page = engine._tried(engine.buildings.get([p["id"]])[0], KIND, space=part_of(p, NEED), wants=wants)["service"]
        assert page["need_amps"] == wants.amps and page["amps"] == pytest.approx(p["amps"], rel=0.002)
        assert (page["share"] >= 0.999) == (p["says"] in ("runs", "just"))


def test_every_building_that_runs_it_has_the_amps(engine):
    for wants in WANTS:
        for p in engine.find(KIND, NEED, near=NEAR, wants=wants)["picks"]:
            if p["says"] in ("runs", "just"):
                assert p["amps"] >= 0.98 * wants.amps
            else:
                assert p["amps"] < wants.amps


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
    assert page["wants"] == "9,000 amps" and "Your client asks for 9,000 amps at 480 volts" in page["answer"]["why"]
    letters = [a["letter"] for a in page["call"]["ask"]]
    assert any("9,000 amps at 480 volts" in t for t in letters)
    low = web.get("/api/building", params={**here, "wants": 9000, "volts": 208}).json()
    assert "9,000 amps at 480 volts, which is 20,769 amps at 208 volts" in low["answer"]["why"]


def test_other_kinds_keep_their_own_estimate(web):
    here = {"lon": -117.74146, "lat": 34.02067, "kind": KIND}
    plain, asked = (web.get("/api/building", params={**here, **w}).json() for w in ({}, {"wants": 9000}))
    amps = [{o["id"]: o["amps"] for o in page["others"]} for page in (plain, asked)]
    assert amps[1].pop(KIND) == 9000 and amps[0].pop(KIND) != 9000
    assert amps[0] == amps[1]


def test_the_spreadsheets_say_what_was_asked(web):
    where = {"lon": NEAR[0], "lat": NEAR[1], "kind": KIND, "need": NEED}
    asks, rows = "Your client asks for", lambda got: list(csv.DictReader(io.StringIO(got.text)))
    row = rows(web.get("/api/find.csv", params={**where, "wants": 4000}))[0]
    assert row[asks] == "4,000 amps at 480 volts" and row["In amps at 480 volts"] == "4000"
    assert int(row["Amps they'd likely get, at 480 volts"]) >= 3900
    assert asks not in web.get("/api/find.csv", params=where).text
    # In a list each building has its own volts, so what they ask for is in amps at those
    pasted = {"text": "3800 E Philadelphia St, Ontario, CA, 248,738 SF, 2000 amps at 208 volts", "kind": KIND}
    row = rows(web.post("/api/list.csv", json={**pasted, "wants": "1,200 amps at 208 volts"}))[0]
    assert (row["Amps it has"], row["Volts"]) == ("2000", "208")
    assert (row[asks], row["In amps at the volts it has"]) == ("1,200 amps at 208 volts", "1200")
    assert asks not in web.post("/api/list.csv", json=pasted).text


@pytest.mark.parametrize("wrong", [0, 49, 400_001, "lots", "nan", "3 GW", "1,200 amps at 20 volts", "-3 MW"])
def test_amps_nobody_would_ask_for_are_refused(web, wrong):
    params = {"lon": NEAR[0], "lat": NEAR[1], "kind": KIND, "need": NEED, "wants": wrong}
    assert web.get("/api/find", params=params).status_code == 422


def test_a_letter_asks_for_the_clients_own_number(engine):
    picks = engine.find(KIND, NEED, near=(-84.39, 33.75), wants=Asked(4000))["picks"]
    told = engine.letters(picks, KIND, None, NEED, Asked(4000))
    assert told and all("4,000 amps at 480 volts" in t for t in told)


def test_smaller_buildings_share_what_was_asked(engine):
    """Four of 50,000 square feet were promised once, and then each was held against all of the amps."""
    found = engine.find(KIND, NEED, near=(-96.8067, 32.7831), wants=Asked(3000))
    split = found["split"]
    assert found["does"] == 0 and split == {"count": 4, "sqft": 50_000, "wants": "750 amps"}
    assert engine.find(KIND, split["sqft"], near=(-96.8067, 32.7831), wants=asked(split["wants"]))["does"] > 4


def test_a_client_who_asks_for_a_hundred_times_more(engine):
    """A hundred amps run less than one percent of what they want. The page broke on dividing by the nothing it used."""
    at = engine.find(KIND, NEED, near=NEAR)["picks"][0]
    page = engine.building(at["lon"], at["lat"], KIND, wants=Asked(30_000), amps=100, volts=480)
    grid = page["energy"]["cases"]["grid"]
    assert (grid["share"], grid["bought_mwh"], grid["own_share"]) == (0, 0, 0)


@pytest.mark.parametrize(
    "said,amps",
    [
        ("3,000 amps", 3000),
        ("1,200 amps at 208 volts", 520),
        ("100 amps at 12,470 volts", 2598),
        ("3 MW", 5012),
        ("750 kW", 1253),
        ("2,500 kVA", 3007),
        ("2.5 MVA", 3007),
    ],
)
def test_a_service_stays_in_the_clients_own_words(web, said, amps):
    """A client whose gear is all 208 volts was quoted to the utility as asking for 520 amps at 480."""
    assert str(asked(said)) == said and round(asked(said).amps) == amps
    here = {"lon": -117.74146, "lat": 34.02067, "kind": KIND, "wants": said}
    page = web.get("/api/building", params=here).json()
    full = said if "volts" in said or "amps" not in said else f"{said} at 480 volts"
    assert page["wants"] == said and f"Your client asks for {full}" in page["answer"]["why"]
    letters = {a["who"]: a["letter"] for a in page["call"]["ask"]}
    drawn = said.endswith("W")
    says = f"draw up to {said}, which is what they asked for." if drawn else f"They asked for a service of {full}."
    assert says in letters["utility"]
    assert page["service"]["need_amps"] == amps


def test_a_building_on_the_clients_own_voltage_needs_no_other_number(web):
    here = {"lon": -117.74146, "lat": 34.02067, "kind": KIND, "wants": "1,200 amps at 208 volts", "volts": 208}
    page = web.get("/api/building", params=here).json()
    assert page["answer"]["why"].endswith("asks for 1,200 amps at 208 volts.")
    assert page["service"]["need_amps"] == 1200
    short = web.get("/api/building", params={**here, "amps": 800}).json()
    assert short["answer"]["why"].startswith(
        "It has 800 amps at 208 volts. Your client asks for 1,200 amps at 208 volts."
    )
    assert "down to the 208 volts they use" in next(f["text"] for f in short["fixes"] if f["id"] == "service")


def test_the_same_power_said_two_ways_is_not_mixed_up(engine):
    """Answers are remembered, and 1,200 amps at 208 volts are exactly as much as 520 at 480."""
    ways = [Asked(1200, volts=208), Asked(520)]
    assert [engine.find(KIND, NEED, near=NEAR, wants=w)["wants"] for w in ways] == [str(w) for w in ways]
