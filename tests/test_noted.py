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
    [kept] = note(web, source="listing").json()
    assert (kept["amps"], kept["volts"], kept["city"]) == (6000, 480, "March Air Reserve Base")
    got = page(web)
    assert (got["service"]["by"], got["service"]["amps"], got["service"]["ifs"]) == ("noted", 6000, [])
    assert got["answer"]["why"].startswith("This building has 6,000 amps at 480 volts, noted on ")
    assert got["record"]["rows"][0]["detail"] == "From its listing or flyer"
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
    assert got["service"]["amps"] == 520 and got["service"]["paper"] == " of 1,200 amps at 208 volts"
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
    note(web, 1200, volts=208)
    sheet = web.get("/api/noted.csv").text
    web.delete("/api/noted", params=HERE)
    assert next(csv.DictReader(io.StringIO(sheet.lstrip("\ufeff"))))["Amps it has"] == "1200"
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


def bigger(web):
    return next(f["text"] for f in page(web)["fixes"] if f["id"] == "service")


@pytest.mark.parametrize(
    "amps, volts, says",
    [
        (1200, 480, "in place of the 1,200 amps at 480 volts it has."),
        (1200, 208, "in place of the 520 amps at 480 volts it has by a note of 1,200 amps at 208 volts."),
    ],
)
def test_a_client_reads_it_as_a_number_and_not_a_guess(web, amps, volts, says):
    note(web, amps, volts=volts)
    assert says in bigger(web) and "likely has" not in bigger(web)


def test_nothing_but_where_it_was_read_is_kept(web):
    """A list says "2,000 amps, call the owner" in one cell, and a building's page goes to clients."""
    assert web.post("/api/noted", json={"rows": [{**HERE, "amps": 2000, "source": "DOE, 555-0100"}]}).status_code == 422
    note(web, 2000, source="list")
    assert page(web)["record"]["rows"][0]["detail"] == "From a list of buildings"


def test_a_small_service_at_a_high_voltage_comes_along_too(web):
    note(web, 93, volts=12_470)
    sheet = web.get("/api/noted.csv").text
    web.delete("/api/noted", params=HERE)
    [row] = web.post("/api/list", json={"text": sheet}).json()["rows"]
    assert row["service"]["known"] and (row["amps"], row["volts"]) == (93, 12_470)


ROW = {"name": "A building", **HERE, "kind": "robotics", "sqft": 581_500, "mw": 2.0, "score": 50, "level": "yes"}
compared = lambda web: web.get("/api/compare", params={"kind": "robotics"}).json()[0]


def test_the_newest_number_wins_in_the_saved_list(web):
    web.post("/api/saved", json={**ROW, "building": True, "amps": 2500, "note": "Free in March"})
    assert compared(web)["service"]["amps"] == 2500
    note(web, 6000)
    got = compared(web)
    assert (got["service"]["amps"], got["service"]["by"], got["note"]) == (6000, "noted", "Free in March")


def test_the_amps_of_a_suite_stay_its_own(web):
    web.post("/api/saved", json={**ROW, "building": True, "amps": 400, "suite": "Suite 200"})
    note(web, 6000)
    assert compared(web)["service"]["amps"] == 400
    web.post("/api/saved/power", json={"ids": [compared(web)["ids"][0]], "amps": 600})
    assert compared(web)["service"]["amps"] == 600 and page(web)["service"]["amps"] == 6000


def test_a_list_never_calls_it_a_guess(web):
    note(web)
    text = "Address\tCity\tState\tBuilding SF\tPower\n14600 Innovation Dr\tMoreno Valley\tCA\t581,500\tup to 4,000 amps"
    [row] = web.post("/api/list", json={"text": text}).json()["rows"]
    assert row["service"]["by"] == "noted" and "guess" not in " ".join(row["notes"])


def test_it_counts_like_a_typed_one_in_a_ranking(web):
    rows = lambda first: (
        f"Address\tCity\tState\tPower\n14600 Innovation Dr\tMoreno Valley\tCA\t{first}\n25300 Globe St\tMoreno Valley\tCA\t8000 amps"
    )
    order = lambda text: [r["at"] for r in web.post("/api/list", json={"text": text}).json()["rows"]]
    typed = order(rows("12,000 amps"))
    note(web, 12_000)
    assert order(rows("")) == typed


def test_a_search_that_runs_meanwhile_is_not_given_again(engine, web, monkeypatch):
    look, noted = engine.atlas.grid_facts, []

    def slow(*at):
        if not noted:  # somebody notes a number right in the middle of the search
            noted.append(note(web, 20_000).status_code)
        return look(*at)

    monkeypatch.setattr(engine.atlas, "grid_facts", slow)
    ask = {**NEAR, "need": 501_000}
    web.get("/api/find", params=ask)
    [mine] = [p for p in web.get("/api/find", params=ask).json()["picks"] if p["lon"] == HERE["lon"]]
    assert noted == [200] and mine["says"] == "runs"


def test_a_damaged_page_of_notes_never_keeps_the_app_shut(web, engine, tmp_path, monkeypatch):
    note(web)
    mine = db.Saved()
    with mine.engine.connect() as conn:
        root = conn.exec_driver_sql("SELECT rootpage FROM sqlite_master WHERE name = 'noted'").scalar()
        size = conn.exec_driver_sql("PRAGMA page_size").scalar()
    mine.engine.dispose()
    raw = bytearray((tmp_path / "saved.db").read_bytes())
    raw[(root - 1) * size : root * size] = bytes(size)
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "saved.db").write_bytes(raw)
    monkeypatch.setenv("POP_ROCKS_HOME", str(tmp_path / "broken"))
    again = TestClient(api.create(), base_url="http://127.0.0.1")
    assert "saved-unreadable" in again.get("/api/start").json()["trouble"] and again.get("/api/noted").json() == []


def test_the_newest_comes_first(web):
    others = [{"lon": p["lon"], "lat": p["lat"]} for p in web.get("/api/find", params=NEAR).json()["picks"][:4]]
    for at in others:
        web.post("/api/noted", json={"rows": [{**at, "amps": 2000}]})
    assert [(r["lon"], r["lat"]) for r in web.get("/api/noted").json()] == [(p["lon"], p["lat"]) for p in others[::-1]]


def test_a_search_can_leave_out_the_guesses(web):
    ask = {"kind": "robotics", "need": 100_000, "lon": -118.2, "lat": 34.0}
    every, sure = (web.get("/api/find", params={**ask, "filed": filed}).json() for filed in (False, True))
    assert 0 < every["known"] == sure["fit"] < every["fit"] and sure["picks"]
    assert all(p["by"] != "size" for p in sure["picks"]) and sure["split"] is None
