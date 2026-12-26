"""The amps somebody notes for a building count everywhere from then on, and are gone again when they take them back."""

import csv
import io

import pytest
from fastapi.testclient import TestClient

from poprocks import api, db

HERE = {"lon": -117.28062, "lat": 33.90403}  # 581,500 square feet in Corona, CA
NEAR = {"kind": "robotics", "need": 500_000, "lon": -117.28, "lat": 33.90}


@pytest.fixture
def web(engine, tmp_path, monkeypatch):
    monkeypatch.setenv("POP_ROCKS_HOME", str(tmp_path))
    monkeypatch.setattr(api, "Engine", lambda: engine)
    yield TestClient(api.create(), base_url="http://127.0.0.1")
    engine.learn({})  # the other tests go by the public records alone


def note(web, amps=6000, **more):
    return web.post("/api/noted", json={"rows": [{**HERE, "amps": amps, **more}]})


def page(web, **more):
    return web.get("/api/building", params={**HERE, "kind": "robotics", **more}).json()


def match(web):
    picks = web.get("/api/find", params=NEAR).json()["picks"]
    return next((p for p in picks if (p["lon"], p["lat"]) == (HERE["lon"], HERE["lat"])), None)


def test_a_noted_number_starts_every_answer(web):
    before = page(web)["service"]
    assert before["by"] == "size"
    [kept] = note(web, words="Power: 6,000 amps").json()
    assert (kept["amps"], kept["volts"], kept["city"]) == (6000, 480, "March Air Reserve Base")
    got = page(web)
    assert (got["service"]["by"], got["service"]["amps"], got["service"]["ifs"]) == ("noted", 6000, [])
    assert got["answer"]["why"].startswith("This building has 6,000 amps at 480 volts, noted on ")
    assert got["record"]["rows"][0]["detail"] == "“Power: 6,000 amps”"
    [mine] = [p for p in [match(web)] if p]
    assert (mine["by"], mine["main"]) == ("noted", 6000)
    sheet = f"Address\tCity\tState\n{kept['name']}\tMoreno Valley\tCA"
    [row] = web.post("/api/list", json={"text": sheet}).json()["rows"]
    assert (row["service"]["by"], row["service"]["amps"]) == ("noted", 6000)
    web.delete("/api/noted", params=HERE)
    assert page(web)["service"] == before


def test_typed_amps_still_come_first(web):
    note(web)
    got = page(web, amps=3000)["service"]
    assert (got["by"], got["amps"], got["usual"], got["usual_by"]) == ("typed", 3000, 6000, "noted")


def test_other_volts_keep_their_own_numbers(web):
    note(web, 1200, volts=208)
    got = page(web)
    assert got["service"]["amps"] == 520 and got["service"]["paper"] == " for 1,200 amps at 208 volts"
    assert "1,200 amps at 208 volts" in got["answer"]["why"] and "520 amps at 480 volts" in got["answer"]["why"]


def test_a_part_of_it_gets_an_even_share(web):
    note(web)
    got = page(web, space=290_750)["service"]
    assert (got["by"], round(got["amps"]), got["main"]["amps"]) == ("noted", 3000, 6000)


def test_they_are_there_the_next_day(web, engine):
    note(web)
    engine.learn({})
    TestClient(api.create(), base_url="http://127.0.0.1")
    assert engine.records.noted["-117.28062,33.90403"]["amps"] == 6000 and page(web)["service"]["amps"] == 6000


def test_a_list_from_before_there_were_notes_opens(tmp_path, monkeypatch):
    monkeypatch.setenv("POP_ROCKS_HOME", str(tmp_path))
    old = db.Saved()
    with old.engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE noted")
    old.engine.dispose()
    assert db.Saved().noted() == {}


def test_a_plate_in_the_saved_list_is_noted_too(web):
    row = {"name": "A building", **HERE, "kind": "robotics", "sqft": 581_500, "mw": 2.0, "score": 50, "level": "yes"}
    [saved] = web.post("/api/saved", json={**row, "building": True}).json()
    web.post("/api/saved/power", json={"ids": [saved["id"]], "amps": 2500})
    assert page(web)["service"]["amps"] == 2500
    web.post("/api/saved/power", json={"ids": [saved["id"]]})
    assert web.get("/api/noted").json() == [] and page(web)["service"]["by"] == "size"


def test_a_colleague_can_open_them_as_a_list(web):
    note(web, 1200, volts=208, words="1,200A, 120/208V")
    sheet = web.get("/api/noted.csv").text
    web.delete("/api/noted", params=HERE)
    assert next(csv.DictReader(io.StringIO(sheet.lstrip("\ufeff"))))["Amps"] == "1200"
    [row] = web.post("/api/list", json={"text": sheet}).json()["rows"]
    assert row["how"] == "address" and (row["lon"], row["lat"]) == (HERE["lon"], HERE["lat"])
    assert row["service"]["known"] and (row["service"]["amps"], row["service"]["volts"]) == (1200, 208)


def test_only_real_buildings_and_real_amps(web):
    assert web.post("/api/noted", json={"rows": [{"lon": -100.0, "lat": 40.0, "amps": 2000}]}).status_code == 404
    assert note(web, 0).status_code == note(web, 1e9).status_code == 422


@pytest.mark.parametrize("space", [None, 200_000])
def test_a_spreadsheet_of_ours_keeps_them_as_known(web, space):
    """And the ones Pop Rocks only guessed stay a guess, so nobody notes those as a fact."""
    row = {"name": "A building", **HERE, "kind": "robotics", "sqft": 581_500, "mw": 2.0, "score": 50, "level": "yes"}
    web.post("/api/saved", json={**row, "building": True, "space": space})
    again = lambda: web.post("/api/list", json={"text": web.get("/api/compare.csv?kind=robotics").text}).json()["rows"]
    [guess] = again()
    assert not guess["service"]["known"] and guess["main"] is None
    note(web)
    [known] = again()
    assert known["service"]["known"] and round(known["service"]["amps"]) == round(
        6000 * (space or 581_500) / 581_500, -1
    )


def test_only_the_words_that_say_the_number_are_kept(web):
    assert note(web, 4000, words="2 x 2,000 amps").status_code == 200
    assert page(web)["record"]["rows"][0]["detail"] == "“2 x 2,000 amps”"
    note(web, 3000, words="2,000 amps, and the owner is in a hurry")
    assert page(web)["record"]["rows"][0]["detail"] == ""
