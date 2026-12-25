"""What a person saved is never lost without a word, and nothing that breaks speaks to them like a programmer."""

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from poprocks import api, db

HERE = {"lon": -117.28062, "lat": 33.90403}  # 581,500 square feet in Corona, CA
ROW = {"name": "A building", **HERE, "kind": "robotics", "sqft": 581_500, "mw": 2.0, "score": 50, "level": "yes"}


@pytest.fixture
def web(engine, tmp_path, monkeypatch):
    """The app with an empty saved list of its own."""
    monkeypatch.setenv("POP_ROCKS_HOME", str(tmp_path))
    return opened(engine, monkeypatch)


def opened(engine, monkeypatch):
    monkeypatch.setattr(api, "Engine", lambda: engine)  # reading the map once is enough
    return TestClient(api.create(), base_url="http://127.0.0.1", raise_server_exceptions=False)


def save(web, **more):
    return web.post("/api/saved", json={**ROW, "building": True, **more}).json()[0]["id"]


def compare(web):
    return web.get("/api/compare", params={"kind": "robotics"}).json()


# ---------- a saved file that can't be read ----------


def cut_short(home) -> bytes:
    """A real list that lost its second half to a full disk."""
    whole = db.Saved()
    whole.add(**ROW)
    whole.engine.dispose()  # that app is closed by now, and Windows cares
    file = home / "saved.db"
    return file.read_bytes()[: file.stat().st_size - 33_000]


@pytest.mark.parametrize("broken", [lambda home: b"This was a list of buildings once. " * 4, cut_short])
def test_a_broken_list_is_put_aside_and_the_app_opens(engine, tmp_path, monkeypatch, broken):
    monkeypatch.setenv("POP_ROCKS_HOME", str(tmp_path))
    was = broken(tmp_path)
    (tmp_path / "saved.db").write_bytes(was)
    web = opened(engine, monkeypatch)
    [old] = tmp_path.glob("saved-unreadable-*.db")
    assert old.read_bytes() == was and str(old) in web.get("/api/start").json()["trouble"]
    assert web.get("/api/saved").json() == []
    save(web)
    again = opened(engine, monkeypatch)  # tomorrow the new list is there, and so is the word about the old one
    assert len(again.get("/api/saved").json()) == 1 and str(old) in again.get("/api/start").json()["trouble"]


@pytest.mark.parametrize("home", ["a file", "saved.db is a folder"])
def test_a_place_that_cannot_be_used_is_left_alone(engine, tmp_path, monkeypatch, home):
    """The app still opens and saves until it is closed, and says that this is all it does."""
    if home == "a file":
        (tmp_path / "home").write_text("mine")
    else:
        (tmp_path / "home" / "saved.db").mkdir(parents=True)
    monkeypatch.setenv("POP_ROCKS_HOME", str(tmp_path / "home"))
    web = opened(engine, monkeypatch)
    assert "gone when you quit" in web.get("/api/start").json()["trouble"]
    save(web)
    assert len(web.get("/api/saved").json()) == 1 and not list(tmp_path.rglob("saved-unreadable*"))


def test_a_good_list_opens_without_a_word(web, tmp_path):
    save(web)
    assert web.get("/api/start").json()["trouble"] == "" and len(db.Saved().all()) == 1


def test_a_list_that_cannot_be_written_says_so(tmp_path, monkeypatch):
    monkeypatch.setenv("POP_ROCKS_HOME", str(tmp_path))
    saved = db.Saved()
    kept = saved.add(**ROW)
    saved.engine = create_engine(f"sqlite:///file:{tmp_path}/saved.db?mode=ro&uri=true")
    for change in (lambda: saved.add(**ROW), lambda: saved.remove(kept)):
        with pytest.raises(db.Unsaved, match="couldn't change your saved list"):
            change()
    assert len(saved.all()) == 1


def test_a_list_from_an_older_version_keeps_its_rows(tmp_path, monkeypatch):
    monkeypatch.setenv("POP_ROCKS_HOME", str(tmp_path))
    with sqlite3.connect(tmp_path / "saved.db") as old:
        old.execute("CREATE TABLE saved (id INTEGER PRIMARY KEY, saved_at DATETIME, name VARCHAR)")
        old.execute("INSERT INTO saved VALUES (1, '2026-01-02 03:04:05', 'An old one')")
    saved = db.Saved()
    assert [r["name"] for r in saved.all()] == ["An old one"] and not saved.trouble


# ---------- side by side ----------


def test_amps_typed_for_the_whole_building_beat_a_later_guess(web):
    typed, guess = save(web, space=100_000, main=8000), save(web, space=100_000)
    [row] = compare(web)
    assert (row["main"], row["ids"]) == (8000, [guess, typed]) and row["service"]["main"]["known"]


def test_two_spaces_in_one_building_stay_two(web):
    """And so does the whole of it, so removing one leaves the others."""
    ids = {None: save(web), 100_000: save(web, space=100_000, main=8000), 250_000: save(web, space=250_000)}
    rows = compare(web)
    assert {r["space"]: r["ids"] for r in rows} == {space: [i] for space, i in ids.items()}
    web.delete(f"/api/saved/{ids[100_000]}")
    assert {r["space"] for r in compare(web)} == {None, 250_000}


def test_a_building_the_map_has_lost_still_shows(web):
    lost, kept = save(web, name="Gone Rd", lon=-117.0, lat=36.5), save(web)
    rows = compare(web)
    assert rows[0]["ids"] == [kept] and rows[1:] == [{"ids": [lost], "name": "Gone Rd", "gone": True}]


# ---------- typed amps ----------


@pytest.mark.parametrize(
    "volts, amps, ok",
    [(None, 50, True), (None, 49, False), (208, 50, True), (13_800, 40, True), (13_800, 2, True), (13_800, 1, False)],
)
def test_the_least_amps_follow_the_power(web, volts, amps, ok):
    """40 amps at 13,800 volts bring what 1,150 do at 480."""
    asked = {k: v for k, v in {**HERE, "kind": "robotics", "amps": amps, "volts": volts}.items() if v}
    got = web.get("/api/building", params=asked)
    assert got.status_code == (200 if ok else 422)
    assert ok or got.json()["detail"].startswith("Type a number of amps from ")
    assert web.post("/api/saved", json={**ROW, "main": amps, "volts": volts}).status_code == got.status_code


# ---------- spots between the counties ----------


def test_a_spot_between_two_counties_is_still_in_texas(web):
    """Simplified one by one, the county outlines leave gaps, and a spot in one used to be outside the country."""
    spot = {"lon": -98.80637, "lat": 29.41298}
    assert web.get("/api/place", params=spot).json()["name"].endswith("Castroville, TX")
    assert web.get("/api/site", params=spot).json()["county"] == "Medina County, TX"


@pytest.mark.parametrize(
    "spot", [(-117.0, 32.5), (-106.48, 31.7), (-83.03, 42.3), (-79.9, 25.77), (-124.9, 40.4)]
)  # Tijuana, Juarez, Windsor, and the sea off Miami and California
def test_a_spot_over_the_border_or_offshore_is_not(web, spot):
    at = dict(zip(("lon", "lat"), spot))
    assert web.get("/api/place", params=at).json()["name"] is None
    assert web.get("/api/site", params=at).status_code == 404


# ---------- when something breaks ----------


def test_what_breaks_inside_is_told_in_plain_words(web, engine, monkeypatch):
    def broken(_kind):
        raise ValueError("axis 1 is out of bounds for array of dimension 1")

    monkeypatch.setattr(engine, "skyline", broken)
    got = web.get("/api/skyline")
    assert got.status_code == 500 and got.json()["detail"] == api.BROKE


@pytest.mark.parametrize("gone", ["missing", "broken"])
def test_an_app_without_its_buildings_stops_and_names_them(tmp_path, monkeypatch, gone):
    monkeypatch.setattr(api, "BUILDINGS_DB", tmp_path / "buildings.db")
    if gone == "broken":
        (tmp_path / "buildings.db").write_text("cut")

        def read():
            sqlite3.connect(tmp_path / "buildings.db").execute("SELECT 1 FROM buildings")

        monkeypatch.setattr(api, "Engine", lambda: create_engine("sqlite://", creator=read).connect())
    with pytest.raises(SystemExit, match=r"buildings\.db, is missing or broken"):
        api.create()


@pytest.mark.parametrize("path, more", [("/api/read", {}), ("/api/list", {"kind": "robotics"}), ("/api/saved", ROW)])
def test_half_an_emoji_is_no_trouble(web, path, more):
    body = json.dumps({**more, "text": "4000 Hamner Ave, Eastvale, CA \ud83d", "name": "Hamner \ud83d"})
    assert web.post(path, content=body, headers={"content-type": "application/json"}).status_code == 200


def test_every_refusal_is_a_sentence(web):
    for path in (
        "/api/building?lon=-117&lat=500",
        "/api/find?need=-1",
        "/api/lit.bin?kind=rockets",
        "/api/compare?kind=",
    ):
        got = web.get(path)
        assert got.status_code == 422 and got.json()["detail"].endswith("."), path
