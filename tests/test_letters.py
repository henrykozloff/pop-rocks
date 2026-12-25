"""A list of buildings becomes one letter for each owner, in a Word file that opens."""

import io
import zipfile
from datetime import date
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from poprocks import api, letters, word

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
PLANT = {"kind": "warehouse", "sqft": 80_000}


TO = {"to": "Acorn", "post": "1 Oak Rd, Dayton, OH 45402"}


def building(place="at 12 Elm Street, Dayton, OH", name="Elm 12 LLC", title=False, **more):
    """One building the way a letter takes it. Nobody has said how much of it the client wants. The map has one at each
    address, and no name for it."""
    owner = {**TO, "name": name, "parcel": "88", "title": title}
    row = {"id": place, "owner": owner, "place": place, "name": "", "spot": "39.75000, -84.19000"}
    row |= {"sqft": 90_000, "suite": "", "floor": None, "plant": PLANT}
    power = {"ask": ["How many amps is it rated for?"], "amps": 400, "volts": 480, "known": False, "more": True}
    return {**row, **power, "part": False, "wants": None, **more}


def letter(*its, to=TO, by=None):
    return letters.to_landlord(to, list(its), by)


def pages(file: bytes) -> list[str]:
    """The text of a Word file, a letter at a time."""
    with zipfile.ZipFile(io.BytesIO(file)) as z:
        for name in z.namelist():
            ElementTree.fromstring(z.read(name))  # Word opens none of it when one part is broken
        body = ElementTree.fromstring(z.read("word/document.xml"))
    out = [""]
    for p in body.iter(f"{W}p"):
        if p.find(f"{W}pPr/{W}pageBreakBefore") is not None:
            out.append("")
        words = {"t": lambda e: e.text or "", "br": lambda e: "\n", "tab": lambda e: " "}
        out[-1] += "".join(words[tag](e) for e in p.iter() if (tag := e.tag.removeprefix(W)) in words) + "\n"
    return out


@pytest.fixture(scope="module")
def web(engine):
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(api, "Engine", lambda: engine)  # reading the map once is enough
        yield TestClient(api.create(), base_url="http://localhost")


def test_two_buildings_of_one_owner_share_a_letter():
    its = [building(floor=80_000), building("on Pine Street, Dayton, OH", name="Pine LLC", floor=80_000, amps=420)]
    sent = letter(*its, by="2027-10")
    assert sent.startswith("Acorn\n1 Oak Rd, Dayton, OH 45402\n\nSubject: 2 of your buildings")
    assert "- 12 Elm Street, Dayton, OH, 90,000 square feet (parcel 88, under the name Elm 12 LLC)" in sent
    assert "- A building on Pine Street" in sent and "under the name Pine LLC" in sent
    assert "in about 80,000 square feet, and" in sent and "by October 2027" in sent
    assert "400 to 420 amps at 480 volts, depending on the weather there" in sent


def test_one_building_gets_the_letter_its_own_page_has():
    assert letter(building()) == letters.to_owner(building(), None)
    assert "your building of about 90,000 square feet at 12 Elm Street" in letter(building())
    assert "The whole floor would take about 400 amps" in letter(building()).replace("the whole", "The whole")


def test_the_client_only_wants_the_floor_that_someone_said():
    """A search for 80,000 square feet asks for that in a building of 90,000 too, and a list without sizes for none."""
    asked, open_ = letter(building(floor=80_000)), letter(building(), building("at 14 Elm Street, Dayton, OH"))
    assert "in about 80,000 square feet, and your building at 12 Elm Street" in asked and "90,000" not in asked
    assert "robot warehouse, and these buildings" in open_ and "amps at 480" not in open_
    part = letter(building(floor=30_000, part=True), building("at 14 Elm Street, Dayton, OH"))
    assert "- 12 Elm Street, Dayton, OH, 30,000 of its 90,000 square feet" in part
    assert "- 14 Elm Street, Dayton, OH, 90,000 square feet" in part


def test_every_suite_is_named():
    suite = {"part": True, "floor": 30_000, "suite": "Suite 2"}
    assert "Suite 2 in your building at 12 Elm Street" in letter(building(**suite))
    two = letter(building(**suite), building(**{**suite, "suite": "Suite 3", "floor": 20_000}))
    assert "Subject: Your building at 12 Elm Street" in two and "these spaces in your building at 12 Elm Street" in two
    assert "- Suite 2, 30,000 square feet\n- Suite 3, 20,000 square feet" in two
    far = letter(building(**suite), building("on Pine Street, Dayton, OH", **suite))
    assert "- Suite 2 at 12 Elm Street" in far and "- Suite 2 in a building on Pine Street" in far
    assert "and your Building 2 at 12 Elm Street" in letter(building(**{**suite, "suite": "Building 2"}))
    floor = letter(building(**{**suite, "suite": "Second floor, west side"}))
    assert "and a part of your building (Second floor, west side) at 12 Elm Street" in floor


def test_two_buildings_at_one_address_can_be_told_apart():
    named, other = building(id=1, name="Elm 12 LLC"), building(id=2, spot="39.75100, -84.19200")
    two = letter({**named, "name": "Building 803"}, {**other, "name": "Building 804"})
    assert "Subject: 2 of your buildings" in two and "these buildings of yours" in two
    assert "- 12 Elm Street, Dayton, OH (Building 803), 90,000" in two and "OH (Building 804), 90,000" in two
    assert "OH (at 39.75000, -84.19000), 90,000" in letter(named, other)
    four = letter(*({**b, "suite": suite} for b in (named, other) for suite in ("Suite 1", "Suite 2")))
    assert "2 of your buildings" in four and "- Suite 2 at 12 Elm Street, Dayton, OH (at 39.75100, -84.19200)" in four


def test_a_letter_only_asks_what_nobody_knows_yet():
    here, there = {}, {"place": "at 14 Elm Street, Dayton, OH"}
    told = letter(*(building(known=True, more=False, **at) for at in (here, there)))
    assert "main switchgear" not in told and "highest demand" in told
    part = letter(*(building(part=True, floor=30_000, **at) for at in (here, there)))
    assert "How many amps can the lease promise" in part and "rated for" not in part
    assert all("free, or when" in text for text in (told, part))


def test_a_missing_address_is_a_blank_to_fill_in():
    nowhere = {"to": "Acorn", "post": ""}
    for its in ([building()], [building(), building("at 14 Elm Street, Dayton, OH")]):
        assert letter(*its, to=nowhere).startswith("Acorn\n[Their address]\n\n")


def test_an_authority_is_asked_who_has_the_lease():
    name = "Development Authority of Elm County"
    known = letter(building(name=name))
    assert known.startswith("Acorn\n") and f"under the name {name}" in known and "has the lease" not in known
    itself, two = {**TO, "to": name}, building("at 14 Elm Street, Dayton, OH", name=name, title=True)
    assert "which company has the lease, and who" in letter(building(name=name, title=True), to=itself)
    assert "which company has the lease in each one" in letter(building(name=name, title=True), two, to=itself)
    assert "Where you only hold the title" in letter(building(name=name), two, to=itself)
    named = letter(building(name="City of Elm (Acorn Corp)", title=True), to={"to": "City of Elm", "post": ""})
    assert "the map names Acorn Corp beside it. Do they have the lease" in named


def test_the_word_file_holds_any_name():
    odd = 'Smith & <Sons> "Ñandú"'
    file = word.document([f"{odd}\x07\ud83d\n\nSubject: One\n\n- a\n- b", "Second"], date(2026, 12, 5))
    assert pages(file) == [f"December 5, 2026\n{odd}\nOne\n- a\n- b\n", "December 5, 2026\nSecond\n"]


def test_a_search_becomes_a_letter_for_each_owner(web):
    ask = {"kind": "robotics", "need": 200_000, "states": "GA", "by": "2027-10"}
    owners = [p["owner"] for p in web.get("/api/find", params=ask).json()["picks"] if p["owner"]]
    got = web.get("/api/find/letters.docx", params=ask)
    assert got.headers["content-type"] == word.MIME and "pop-rocks-letters.docx" in got.headers["content-disposition"]
    sent = pages(got.content)
    assert len(sent) == len({o["one"] for o in owners}) > 3
    assert all("[Your name]" in page and "October 2027" in page for page in sent)
    assert all("in about 200,000 square feet" in page for page in sent)


def test_a_landlord_gets_one_letter_about_ten(web):
    hit = next(h for h in web.get("/api/search", params={"q": "prologis"}).json() if h["kind"] == "owner")
    [sent] = pages(web.get(f"/api/owner/{hit['owner']}/letter.docx").content)
    assert "Prologis\n1800 Wazee St" in sent and "10 of your buildings" in sent
    assert sent.count("square feet (parcel") == 10


def test_a_landlords_letter_has_the_floor_and_the_building_someone_came_from(web, engine):
    hit = next(h for h in web.get("/api/search", params={"q": "prologis"}).json() if h["kind"] == "owner")
    asked = {"need": 300_000, "kind": "robotics"}
    held = web.get(f"/api/owner/{hit['owner']}", params=asked).json()
    assert (
        all(r["building"]["sqft"] >= 285_000 for r in held["rows"]) and held["fit"] == len(held["all"]) < held["count"]
    )
    assert all(r["space"] == 300_000 for r in held["rows"] if r["building"]["sqft"] > 306_000)
    last = max(held["all"], key=lambda b: (b["id"] not in [r["id"] for r in held["rows"]], b["id"]))
    [sent] = pages(web.get(f"/api/owner/{hit['owner']}/letter.docx", params={**asked, "also": last["id"]}).content)
    first = sent.partition("\n- ")[2].partition("\n")[0]
    assert last["name"] in first and "in about 300,000 square feet" in sent and sent.count("\n- ") > 10
    other = web.get(f"/api/owner/{hit['owner']}/letter.docx", params={**asked, "also": 1})
    assert engine.owners.of(1)["name"] not in pages(other.content)[0]


def test_a_pasted_list_only_writes_about_buildings_it_is_sure_of(web):
    text = "7951 Zionsville Road, Indianapolis, IN\n5850 West 80th Street, Indianapolis, IN\n1 Nowhere Lane, Dayton, OH, 90,000 SF"
    [letter] = pages(web.post("/api/list/letters.docx", json={"text": text}).content)
    assert "7951 Zionsville Road" in letter and "5850 West 80th Street" in letter
    none = web.post("/api/list/letters.docx", json={"text": "1 Nowhere Lane, Dayton, OH, 90,000 SF"})
    assert none.status_code == 404 and "company on file" in none.json()["detail"]


def test_a_pasted_lists_letters_have_the_clients_size(web):
    """And nobody is asked about a building that is too small for the client."""
    text = "3370 Panthersville Road, Decatur, GA\n3930 Pleasantdale Road, Doraville, GA\n7951 Zionsville Road, Indianapolis, IN"
    sent = pages(web.post("/api/list/letters.docx", json={"text": text, "need": 150_000}).content)
    assert len(sent) == 2 and all("in about 150,000 square feet" in page for page in sent)
    assert not any("Zionsville" in page for page in sent)
    sent = pages(web.post("/api/list/letters.docx", json={"text": text}).content)
    assert len(sent) == 3 and not any("in about" in page for page in sent)
