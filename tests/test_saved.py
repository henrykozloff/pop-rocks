"""What a person saved is never lost without a word, and nothing that breaks speaks to them like a programmer."""

import csv
import io
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from poprocks import api, db, roster

HERE = {"lon": -117.28062, "lat": 33.90403}  # 581,500 square feet in Corona, CA
ROW = {"name": "A building", **HERE, "kind": "robotics", "sqft": 581_500, "mw": 2.0, "score": 50, "level": "yes"}


@pytest.fixture
def web(engine, tmp_path, monkeypatch):
    """The app with an empty saved list of its own."""
    monkeypatch.setenv("POP_ROCKS_HOME", str(tmp_path))
    yield opened(engine, monkeypatch)
    engine.learn({})  # the other tests go by the public records alone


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


# ---------- notes ----------


def test_a_note_stays_with_its_building(web):
    first, second = save(web), save(web, amps=2000)
    told = web.post("/api/saved/note", json={"ids": [first, second], "note": " Free in March \n"}).json()
    assert {s["note"] for s in told} == {"Free in March"}
    [row] = compare(web)
    assert row["note"] == "Free in March" and set(row["ids"]) == {first, second}
    web.post("/api/saved/note", json={"ids": [second], "note": ""})
    assert compare(web)[0]["note"] == "Free in March"  # the other one still says so
    assert web.post("/api/saved/note", json={"ids": [], "note": "x"}).status_code == 422


def test_the_saved_buildings_download_with_their_notes(web):
    save(web, amps=1000, volts=208, note='=2+2 "maybe"')
    save(web, space=100_000, main=4000, suite="Suite B")
    head, *rows = csv.reader(io.StringIO(web.get("/api/compare.csv").content.decode("utf-8-sig")))
    whole, part = sorted((dict(zip(head, r)) for r in rows), key=lambda r: "Suite" in r["Building"])
    assert whole["Note"].startswith("'=2+2") and whole["Volts"] == "208" and whole["Amps it has"] == "1000"
    assert whole["Where those amps come from"] == "You typed them"
    assert part["Square feet they'd take"] == "100000" and "you typed" in part["Where those amps come from"]


def test_nothing_saved_still_downloads(web):
    assert "Nothing saved yet" in web.get("/api/compare.csv").text
    assert web.get("/api/compare/letters.docx").status_code == 404


def test_a_note_is_in_the_spreadsheet_even_where_there_are_no_numbers(web):
    save(web, note="Ask again in May")
    save(web, name="Gone Rd", lon=-117.0, lat=36.5, note="Lost one")
    web.post("/api/saved", json={**ROW, "name": "A field", "note": "Too wet"})
    read = lambda: list(csv.DictReader(io.StringIO(web.get("/api/compare.csv").content.decode("utf-8-sig"))))
    rows = {r["Note"]: r for r in read()}
    assert list(rows) == ["Ask again in May", "Lost one", "Too wet"]
    assert rows["Lost one"]["Floor its power could run"] == "No longer on the map" and not rows["Lost one"]["Rank"]
    assert rows["Too wet"]["Building"] == "A field" and rows["Too wet"]["Floor its power could run"] == "Open land"
    first = rows["Ask again in May"]
    assert float(first["Miles to it"]) > 0 and first["Closest substation or line"] and first["Roof height in feet"]


# ---------- our own spreadsheets, pasted back ----------

ROW_1 = {"lat": 33.75, "lon": -84.39, "need": 150_000}  # Atlanta


def table(answer) -> str:
    return answer.content.decode("utf-8-sig")


def ranked(web, text) -> list[dict]:
    rows = web.post("/api/list", json={"text": text, "kind": "robotics"}).json()["rows"]
    return sorted(rows, key=lambda r: r["at"])


def test_the_buildings_it_found_read_back_as_the_same_ones(web):
    """Each of its rows has a link to its spot on the map, and none of its guesses comes back as something known."""
    text = table(web.get("/api/find.csv", params=ROW_1))
    want = [*csv.DictReader(io.StringIO(text))]
    rows = ranked(web, text)
    assert len(rows) == len(want) > 10 and {r["how"] for r in rows} == {"address"}
    assert [(r["name"], r["building"]["sqft"]) for r in rows] == [(r["Building"], int(r["Square feet"])) for r in want]
    assert not any(r["service"]["known"] or r["amps"] for r in rows)
    assert {r["space"] for r in rows if r["building"]["sqft"] > 200_000} == {150_000}
    again = ranked(web, "\n".join("\t".join(r) for r in csv.reader(io.StringIO(text))))  # copied out of Excel
    assert [r["name"] for r in again] == [r["name"] for r in rows]


def test_the_saved_buildings_read_back_with_what_was_typed(web):
    save(web, amps=1000, volts=208, note="Has 2 docks")
    save(web, space=100_000)
    save(web, name="A lost one", lon=-117.0, lat=36.5)
    part, whole, lost = ranked(web, table(web.get("/api/compare.csv")))
    assert lost["how"] == "lost" and lost["street"] == "A lost one"  # named, and not left out without a word
    assert (whole["amps"], whole["volts"], whole["service"]["known"]) == (1000, 208, True)
    assert (part["space"], part["amps"], part["service"]["known"]) == (100_000, None, False)


def test_a_ranked_list_reads_back_as_it_was(web):
    text = web.get("/api/list/example").json()["text"]
    keep = lambda text: {(r["name"], r["space"], r["amps"], r["how"]) for r in ranked(web, text)}
    assert keep(table(web.post("/api/list.csv", json={"text": text, "kind": "robotics"}))) == keep(text)


def test_every_column_it_writes_is_known_when_it_comes_back(web):
    """A new column is either an answer of its own or something to read again."""
    save(web)
    text = web.get("/api/list/example").json()["text"]
    owner = web.get("/api/find", params=ROW_1).json()["picks"]
    owner = next(p["owner"]["id"] for p in owner if p["owner"])
    client = {"by": "2028-03", "wants": 4000}
    files = [
        web.get("/api/find.csv", params={**ROW_1, **client}),
        web.get("/api/compare.csv", params=client),
        web.get(f"/api/owner/{owner}/list.csv", params=client),
        web.post("/api/list.csv", json={"text": text, "kind": "robotics", **client}),
    ]
    read = {"Building", "Town", "Note", "Notes", "Latitude", "Longitude", "Volts", "Square feet"}
    read |= {"Square feet they'd take", "Square feet to automate", *text.splitlines()[0].split("\t")}
    for file in files:
        head = next(csv.reader(io.StringIO(table(file))))
        assert not [name for name in head if name not in read and not roster.ANSWERS.fullmatch(name)]


# ---------- our own spreadsheet of a list of plain lines ----------

PLAIN_LINES = """3800 E Philadelphia St, Ontario, CA, 3,000 amps
6207 Cajon Blvd, San Bernardino, CA, 5,000 amps
Victory Packaging, Austell, GA, 334,300 SF
Building on Kennedy Road, Forest Park, GA, 322,300 SF, 4,000 amps
4810 Eisenhauer Road, San Antonio, TX, 200,000 SF
999 Nowhere Lane, Dallas, TX, 200,000 SF, 2,000 amps"""


@pytest.mark.parametrize("without", [(), ("Map",)], ids=["whole", "no links"])
@pytest.mark.parametrize("mark", [",", "\t"], ids=["file", "copied"])
def test_a_ranked_list_of_lines_reads_back_as_it_was(web, without, mark):
    """With what the broker typed and what was only guessed told apart, also when somebody cut the links out."""
    told = lambda text: {
        (r["name"], r["how"], r["amps"], r["service"]["known"], r["building"]["sqft"] if r["building"] else None)
        for r in ranked(web, text)
    }
    out = web.post("/api/list.csv", json={"text": PLAIN_LINES, "kind": "robotics"}).content.decode("utf-8-sig")
    rows = [*csv.DictReader(io.StringIO(out))]
    into = io.StringIO()
    file = csv.DictWriter(into, [c for c in rows[0] if c not in without], extrasaction="ignore", delimiter=mark)
    file.writeheader()
    file.writerows(rows)
    assert told(into.getvalue()) == told(PLAIN_LINES)


def test_rows_copied_without_the_names_of_their_columns(web):
    """Each has a link to its spot, so the owner's own address is never taken for the building."""
    out = web.get("/api/find.csv", params={"lat": 25.85, "lon": -80.35, "need": 100_000}).content.decode("utf-8-sig")
    head, *rows = csv.reader(io.StringIO(out))
    got = ranked(web, "\n".join("\t".join(r) for r in rows))
    assert len(got) == len(rows) > 5 and {r["how"] for r in got} == {"address"}
    assert sorted(r["name"] for r in got) == sorted(r[head.index("Building")] for r in rows)


@pytest.mark.parametrize(
    "note", ["Owner says 2,000 amps. Free in March.", "Neighbor has 800 amps free", "Free in March"]
)
def test_a_number_in_a_note_never_replaces_the_amps_that_were_typed(web, note):
    """Also after the saved spreadsheet was ranked, downloaded and opened once more."""
    save(web, amps=12_000, note=note)
    text = table(web.get("/api/compare.csv"))
    for _ in range(3):
        row = ranked(web, text)[0]
        assert (row["amps"], row["service"]["known"]) == (12_000, True)
        text = table(web.post("/api/list.csv", json={"text": text, "kind": "robotics"}))


# ---------- what a plate said ----------


def test_the_amps_off_a_plate_go_right_into_the_list(web):
    ids = [save(web, note="Ask about the roof")]
    [before] = compare(web)
    now = web.post("/api/saved/power", json={"ids": ids, "amps": 9000, "volts": 480}).json()
    assert [s["note"] for s in now] == ["Ask about the roof"]
    [after] = compare(web)
    assert (after["service"]["by"], after["service"]["amps"]) == ("noted", 9000)
    assert after["service"]["share"] >= before["service"]["share"]
    web.post("/api/saved/power", json={"ids": ids})  # and back to the guess
    assert compare(web) == [before]


def test_a_tenant_gets_a_share_of_what_the_plate_says(web):
    ids = [save(web, space=100_000, suite="Suite B")]
    web.post("/api/saved/power", json={"ids": ids, "main": 4000})
    [row] = compare(web)
    assert row["service"]["main"]["amps"] == 4000 and row["service"]["by"] == "noted"
    assert row["service"]["amps"] == pytest.approx(4000 * 100_000 / row["building"]["sqft"], abs=10)


@pytest.mark.parametrize("said", [{"amps": 5}, {"amps": -1}, {"main": 1e9}, {"amps": 100, "volts": 3}])
def test_no_plate_says_that(web, said):
    ids = [save(web)]
    assert web.post("/api/saved/power", json={"ids": ids, **said}).status_code == 422
    assert web.get("/api/saved").json()[0]["amps"] is None
