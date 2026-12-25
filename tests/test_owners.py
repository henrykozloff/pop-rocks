"""Who owns a building: names and addresses the way people write them, and never a private person's name."""

import json
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from poprocks import api, letters
from poprocks.api import create
from poprocks.owners import TITLE, Owners, owners, plain, whole as whole_mail
from scripts import build_owners as made, landlords, owner_names as written

COMPANIES = (
    "PROLOGIS LP",
    "CITY OF CHARLOTTE",
    "WAKE CNTY BD OF ED",
    "TRUIST BANK",
    "BAYLOR SCOTT & WHITE HEALTH",
    "MIDLAND SOUTHPOINT DEVELOPMENTLLC",
    "WALMART REAL ESTATE BUSINESS TRUST",
    "BR 3020 TUCKER STREET DST",
    "UNITED STATES OF AMERICA",
)
PEOPLE = (
    "SMITH, JOHN A",
    "SMITH JOHN A TRUSTEE",
    "THE SMITH FAMILY TRUST",
    "PARK SUNG HO",
    "JAMES CHURCH",
    "DEV PATEL",
    "JOHN SMITH C/O ACME PROPERTIES LLC",
    "JONES MARY & WF",
    "DOE, JOHN E & DOE, MARGARET M FARM CREDIT SERVICES",
    "DOE GERALD L REV TRUST ACORN REALTY CO",
    "DOE RAYMOND E TR & INDUSTRY AVENUE",
    "DOE JON ROY OF DALLAS CO &",
    "JOSEPH P BANKS",
    "DOE DAVID & VILLAGE",
    "MELVIN S DOE CO-TRS",
)


@pytest.fixture(scope="module")
def web():
    with TestClient(create(), base_url="http://localhost") as client:
        yield client


@pytest.fixture(scope="module")
def book():
    return Owners()


@pytest.mark.parametrize("name", COMPANIES)
def test_companies_and_public_bodies_are_named(name):
    assert written.is_firm(name)


@pytest.mark.parametrize("name", PEOPLE)
def test_a_person_is_not(name):
    assert not written.is_firm(name)


@pytest.mark.parametrize(
    "said, left",
    [
        ("ACORN PROPERTIES, LLC & DOE, LARRY D & CAMILLE", "ACORN PROPERTIES, LLC"),
        ("ACORN PROPERTIES LLC DOE JANE", "ACORN PROPERTIES LLC"),
        ("ACORN PROPERTIES LLC;DOE, DAVID C;OAK LEAF LLC", "ACORN PROPERTIES LLC; OAK LEAF LLC"),
        ("ACORN LP & DOE FAMILY TRUST & ET AL", "ACORN LP"),
        ("ACORN REAL ESTATE BUSINESS DOE ERIC S", "ACORN REAL ESTATE BUSINESS"),
        ("ACORN PROPERTIES/DOE ROBERT/JOHN/BOB", "ACORN PROPERTIES"),
        ("DOE TERRY/ACORN LOGISTICS", "ACORN LOGISTICS"),
        ("ACORN INC C/0 CONTROLLER", "ACORN INC"),
        ("ACORN LLC, A DELAWARE LIMITED LIABILITY COMPANY", "ACORN LLC"),
        ("MOST REVEREND JOE DOE BISHOP OF THE CATHOLIC DIOCESE OF AUSTIN", "CATHOLIC DIOCESE OF AUSTIN"),
        ("DALLAS CITY OF", "CITY OF DALLAS"),
        ("ACORN COMPANY JOHN DOE", "ACORN COMPANY"),
        ("DOE, JOHN H. DOE CONTAINERS INC", "DOE CONTAINERS INC"),
        ("DOE JOHN C AND ACORN MACHINE LLC", "ACORN MACHINE LLC"),
        ("ACORN SUPPLY RYAN LLC", "ACORN SUPPLY"),
        # And these are whole
        ("WASTE MANAGEMENT INC OF FLORIDA", "WASTE MANAGEMENT INC OF FLORIDA"),
        ("LIBERTY PROPERTY LTD PTNSHP", "LIBERTY PROPERTY LTD PTNSHP"),
        ("ACORN FAMILY LIMITED PARTNERSHIP II", "ACORN FAMILY LIMITED PARTNERSHIP II"),
        ("REALTY LLC, ATLANTIC OAK", "REALTY LLC, ATLANTIC OAK"),
        ("THOMAS BROTHERS PROPERTIES", "THOMAS BROTHERS PROPERTIES"),
        ("DOE WILLIAM E & ASSOCIATES", "DOE WILLIAM E & ASSOCIATES"),
        ("WELDON, WILLIAMS & LICK, INC", "WELDON, WILLIAMS & LICK, INC"),
    ],
)
def test_only_the_company_is_named_when_people_share_it(said, left):
    assert written.firm_only(said) == left


@pytest.mark.parametrize(
    "said", ["DOE BOB & MARY LF ESTATE DOE BUILDING CO LLC", "DOE JAY I TR 60 OAK RLTY", "DOE, JANE ASSET TRUST"]
)
def test_a_trust_of_someones_own_is_a_person(said):
    assert not written.is_firm(written.firm_only(said))


@pytest.mark.parametrize(
    "said, hidden", [("EAGLE COUNTY PROPERTY OWNER", True), ("CURRENT OWNER", True), ("HOME OWNERS LLC", False)]
)
def test_a_stand_in_for_a_name_is_no_owner(said, hidden):
    assert bool(written.NOBODY.fullmatch(said)) == hidden


def test_a_persons_name_never_leaves_the_first_step():
    source = {"owner": ["o"], "mail": ["m"], "parcel": "p"}
    row = made.read(source, 7, [{"o": "SMITH, JOHN A", "m": "12 ELM ST", "p": "88"}])
    assert row["who"] == "person" and "SMITH" not in json.dumps(row) and "ELM" not in json.dumps(row)


def test_a_condo_has_no_one_owner():
    source = {"owner": ["o"], "mail": ["m"], "parcel": "p"}
    lots = [{"o": f"UNIT {i} LLC", "m": "", "p": str(i)} for i in range(3)]
    row = made.read(source, 7, lots)
    assert row["who"] == "several" and row["owners"] == 3 and "owner" not in row


@pytest.mark.parametrize(
    ("typed", "shown"),
    [
        ("LIBERTY PROPERTY LP", "Liberty Property LP"),
        ("CITY OF CHARLOTTE", "City of Charlotte"),
        ("WAL-MART STORES EAST LP", "Wal-Mart Stores East LP"),
        ("BMW MANUFACTURING CO LLC", "BMW Manufacturing Co LLC"),
        ("AMAZON.COM SERVICES LLC", "Amazon.com Services LLC"),
        ("Already Written LLC", "Already Written LLC"),
    ],
)
def test_names_are_written_as_people_write_them(typed, shown):
    assert written.nice(typed, name=True) == shown


@pytest.mark.parametrize(
    "parts",
    [
        ["1800 WAZEE ST STE 500", "DENVER", "CO", "80202"],
        ["1800 WAZEE ST STE 500 80202", "DENVER", "CO", "80202"],
        ["1800 Wazee Street, Suite 500", "Denver", "Colorado", "80202-1526"],
        ["PROLOGIS LP", "1800 WAZEE ST", "STE 500", "DENVER CO 802021526"],
    ],
)
def test_one_address_is_one_however_a_county_writes_it(parts):
    shown, at = written.address(parts)
    assert meet([("prologis", at)])["prologis", at] == "1800 wazee 500 80202", shown
    assert shown.endswith("CO 80202") and shown.count("80202") == 1


def meet(owners):
    return landlords.meet([(name, at, "") for name, at in owners])


def test_a_tax_advisers_box_makes_nobody_one_owner():
    said, at = written.address(["C/O RYAN LLC", "PO BOX 460049", "HOUSTON", "TX", "77056"])
    desks = landlords.meet([("general electric", at, said), ("amb property", at, said)])
    assert len(set(desks.values())) == 2
    # But one company with two buildings there is still one
    florida, ohio = (
        written.address(["PO BOX 847", "CARLSBAD", "CA", "92018"]),
        written.address(["P O BOX 847", "92018"]),
    )
    desks = landlords.meet([("acme", florida[1], florida[0]), ("acme", ohio[1], ohio[0])])
    assert len(set(desks.values())) == 1


def test_a_box_with_two_zip_codes_is_one_box():
    a, b = (written.address(["PO BOX 8050", "BENTONVILLE", "AR", code])[1] for code in ("72712", "72716"))
    assert len(set(meet([("wal-mart stores", a), ("wal-mart real estate", b)]).values())) == 1
    assert len(set(meet([("wal-mart stores", a), ("acme", b)]).values())) == 2


def test_an_owner_with_two_offices_is_one_owner():
    names = ["duke realty", "liberty property", "prologis"]
    rows = [(name, desk, 2) for name in names for desk in ("60 state", "1800 wazee")] + [("acme", "1800 wazee", 1)]
    assert landlords.moved(rows) == {"60 state": "1800 wazee", "1800 wazee": "1800 wazee"}
    # Two names are not enough, unless one of them is big and has most of what is there
    assert len(set(landlords.moved(rows[:4]).values())) == 2
    assert len(set(landlords.moved([("target", "box", 12), ("target", "mall", 2), ("shop", "mall", 1)]).values())) == 1
    assert len(set(landlords.moved([("target", "box", 12), ("target", "mall", 2), ("shop", "mall", 9)]).values())) == 2
    assert len(set(landlords.moved([("board of education", "a", 12), ("board of education", "b", 2)]).values())) == 2


@pytest.mark.parametrize(
    "said, left",
    [
        ("Tyson Foods Robert Doe", "Tyson Foods"),
        ("Mark Doe Ryan LLC", "Ryan LLC"),
        ("Mapletree US Mgmt LLC-Kate Doe-Roe", "Mapletree US Mgmt LLC"),
        ("JOHN DOE TAX DEPARTME", ""),
        ("Doe Jeffrey P Partner", ""),
        ("The Peter Lawrence Co Inc", "The Peter Lawrence Co Inc"),
        ("St John Properties", "St John Properties"),
        ("Steven Scott Management", "Steven Scott Management"),
        ("Ryan LLC", "Ryan LLC"),
    ],
)
def test_the_person_who_opens_the_mail_stays_out(said, left):
    assert written.no_contact(said) == left


def test_a_name_on_the_line_of_the_address_stays_out():
    assert written.address(["JIM DOE, PO BOX 4268, PARKERSBURG, WV 26104"])[0] == "PO Box 4268, Parkersburg, WV 26104"


@pytest.mark.parametrize(
    "lines, shown",
    [
        (["JANE DOE 12 ELM ST"], "12 Elm St"),
        (["ACORN GROUP T DOE", "12 ELM ST"], "Acorn Group, 12 Elm St"),
        (["ACORN REIT, INC/JANE DOE", "12 ELM ST"], "Acorn REIT, Inc, 12 Elm St"),
        (["JOHN DOE TAX DEPARTMENT", "12 ELM ST"], "Tax Department, 12 Elm St"),
        (["TWO ELM PLACE", "12 ELM ST"], "12 Elm St"),
        (["ACORN CORPORATION", "J DOE", "12 ELM ST"], "Acorn Corporation, 12 Elm St"),
        (["12 ELM ST STE 500", "J DOE"], "12 Elm St Ste 500"),
        (["PO BOX 546ATTN. MR JOHN DOE"], "PO Box 546"),
        (["PO BOX 4079 ATT JANE O'DOE"], "PO Box 4079"),
        (["12 ELM ST *EXEMPT*", "EXPIRES 2027"], "12 Elm St"),
        (["SUITE 210 12 ELM CT"], "Suite 210 12 Elm Ct"),
        (["ONE FEDERAL ST"], "One Federal St"),
    ],
)
def test_an_address_keeps_the_street_and_drops_the_person(lines, shown):
    assert written.address([*lines, "DALLAS", "TX", "75201"])[0] == f"{shown}, Dallas, TX 75201"


TOWNS = {"45402": "Dayton, OH", "10019": "New York, NY", "19428": "Conshohocken, PA", "11211": "Brooklyn, NY"}


@pytest.mark.parametrize(
    "said, whole",
    [
        ("12 Elm St, Dayton, 45402", "12 Elm St, Dayton, OH 45402"),
        ("12 Elm St Ste 4 Dayton, OH 45402", "12 Elm St Ste 4, Dayton, OH 45402"),
        ("PO Box 744 Dayton, OH 45402", "PO Box 744, Dayton, OH 45402"),
        ("12 Elm St, Dayton, OK 45402", "12 Elm St, Dayton, OH 45402"),
        ("12 Elm St, 45402", "12 Elm St, Dayton, OH 45402"),
        ("9 W 57 St 33 Flr, NY 10019", "9 W 57 St 33 Flr, New York, NY 10019"),
        ("100 Front St Ste 350, Pennslyvania, 19428", "100 Front St Ste 350, Conshohocken, PA 19428"),
    ],
)
def test_the_zip_code_fills_in_the_town_and_the_state(said, whole):
    assert written.completed(said, TOWNS) == whole


@pytest.mark.parametrize(
    "said",
    [
        "PO Box 45402",  # the number of the box
        "PO Box 145402",
        "12 Elm St, Reno, NV 45402",  # nobody knows which of the two is wrong
        "1 Gran Tower, South Korea, 45402",
        "12 Elm St Oakwood, OH 45402",  # a suburb with a name of its own
        "267 Broadway, New York, NY 11211",
    ],
)
def test_nothing_is_filled_in_where_it_could_be_wrong(said):
    assert written.completed(said, TOWNS) == said


def test_a_name_that_runs_on_into_the_address_is_whole_again():
    tail = "1 Elm St, Dayton, OH 45402"
    whole = lambda name, line: written.spilled(name, f"{line}, {tail}")
    assert whole("Acorn Automotive Service", "Solutions LLC") == ("Acorn Automotive Service Solutions LLC", tail)
    assert whole("Acorn Medical Management", "Of Batesville LLC")[0] == "Acorn Medical Management of Batesville LLC"
    assert written.spilled("Acorn, LLC", f"LLC {tail}") == ("Acorn, LLC", tail)
    for name, line in (
        ("Acorn LP", "Holdings LLC"),
        ("Acorn Partners", "C/O Holdings LLC"),
        ("Acorn Group", "Birch LLC"),
    ):
        assert whole(name, line) == (name, f"{line}, {tail}")


def test_a_box_number_is_no_zip_code():
    assert whole_mail("PO Box 14627") == "" and whole_mail("PO Box 14627, Dayton, OH") and whole_mail("1 Elm St, 45402")


def test_a_town_alone_is_no_address():
    assert written.address(["JANE DOE", "MILWAUKEE", "WI", "53219"])[0] == ""


def test_the_landlord_people_know():
    link = [
        ("a", "B9", f"C/O Link Logistics{end}, PO Box 2980, Chicago, IL 60690", 2) for end in ("", " Attn: Tax", " Inc")
    ]
    waste = [("b", "Dump", f"Waste {end}, PO Box 1450, Chicago, IL 60690", 3) for end in ("Mgmt Taxes", "Management")]
    taxes = [("c", "Acme", "C/O Ryan LLC, 100 Main St, Dallas, TX 75201", 5)] * 2
    broker = [("d", "Acme", "C/O Colliers International, 1600 Utica Ave, Minneapolis, MN 55416", 5)] * 2
    once = [("e", "Acme", "C/O Acme Logistics, 1 Main St, Dallas, TX 75201", 1)]
    names = [
        ("f", f"Exeter {where} LLC", "101 Elm St, Conshohocken, PA 19428", 1) for where in ("1 Shearer", "4 G", "K")
    ]
    town = [
        ("g", f"City of Dallas {what}", "1500 Marilla St, Dallas, TX 75201", 3) for what in ("Water", "Police", "Fire")
    ]
    person = [("h", f"John A Doe {what} LLC", "9 Elm St, Dallas, TX 75201", 3) for what in ("One", "Two", "Three")]
    common = [("i", f"First {what} LLC", "8 Elm St, Dallas, TX 75201", 1) for what in ("Oak", "Elm", "Ash")]
    common += [(f"j{n}", f"First {n} LLC", f"{n} Oak St, Dallas, TX 75201", 1) for n in ("Bank", "Mall", "Hill", "Bay")]
    everyone = [*link, *waste, *taxes, *broker, *once, *names, *town, *person, *common]
    assert landlords.known_as(everyone) == {
        "a": "Link Logistics",
        "b": "Waste Mgmt",
        "f": "Exeter",
    }


def test_one_landlord_at_an_address_written_six_ways():
    six = ["100 federal 29 02110", "100 federal 02110", "1 federal 23 02110"]
    rows = [(f"stag {n}", at, 2) for at in six for n in ("chippewa", "industrial", "madison")]
    rows += [("stag houston", "1 fed 02111", 1), ("stagecoach", "9 elm 02111", 1), ("stag party", "1 main 75201", 1)]
    goes = landlords.one_brand(rows)
    assert {goes.get(at, at) for at in [*six, "1 fed 02111"]} == {six[0]} and len(goes) == 3
    assert landlords.one_brand(rows, {("02", "stag")}) == {}


@pytest.mark.parametrize(
    "street, same",
    [
        ("One Federal Street 23rd Floor", ("1", "federal", "23")),
        ("One Federal St Fl 23rd", ("1", "federal", "23")),
        ("1 FEDERAL ST FLOOR 23", ("1", "federal", "23")),
        ("N61W23044 Harrys Way", ("n61w23044", "harrys", "")),
        ("PO Drawer 2909", ("2909", "box", "")),
        ("1101 W 23rd St", ("1101", "23", "")),
        ("575 Fifth Avenue, Floor 38", ("575", "5", "38")),
        ("575 5TH AVE FL 38", ("575", "5", "38")),
        ("100 Matsonford Rd Bldg 5 Ste 250", ("100", "matsonford", "250")),
        ("100 Matsonford Rd #5 Ste 250", ("100", "matsonford", "250")),
        ("100 Matsonford Rd Ste 5-250", ("100", "matsonford", "250")),
    ],
)
def test_floors_and_numbers_are_spelled_many_ways(street, same):
    assert written.desk(street, "Boston", "02110")[:3] == same


def test_everyone_is_in_exactly_one_group():
    rows = [
        (("duke", "a", "OH"), "wazee", 30),
        (("duke", "", "OH"), "", 5),  # Ohio leaves the address out
        (("duke", "b", "OH"), "own box", 3),  # its own box
        (("duke", "c", "OH"), "agent", 1),  # and one at an agent's with a dozen others
        (("others", "c", "OH"), "agent", 12),
        (("city of akron", "d", "OH"), "hall", 9),
        (("city of akron", "a", "OH"), "wazee", 1),  # Duke pays the taxes on this one
        (("fulton development authority", "e", "GA"), "microsoft", 1),
        (("microsoft", "e", "GA"), "microsoft", 3),
        (("fulton development authority", "", "GA"), "", 40),
        (("nobody else", "", "GA"), "", 1),
    ]
    group = landlords.one_each(rows)
    assert len(group) == len(rows)
    assert [group[who] for who, *_ in rows[:5]] == ["wazee", "wazee", "wazee", "agent", "agent"]
    assert [group[who] for who, *_ in rows[5:7]] == ["hall", "wazee"]
    assert [group[who] for who, *_ in rows[7:]] == [
        "microsoft",
        "microsoft",
        "fulton development authority, GA",
        "nobody else, GA",
    ]


def test_a_landlord_named_by_hand_is_named_on_a_bill(book):
    """scripts/landlords.json says whose office an address is. Somebody's tax bill there has to say so too."""
    from sqlalchemy import select

    from poprocks.owners import owners

    said = {}
    for r in book._rows(select(owners)):
        said.setdefault(r["desk"], []).append(plain(f"{r['name']} {r['mail']}"))
    for name, its in landlords.LANDLORDS.items():
        words = [plain(name).split()[0], *map(plain, its.get("as", []))]
        assert any(re.search(rf"\b{re.escape(w)}", line) for w in words for line in said[its["at"][0]]), name


def test_a_name_without_an_address_finds_the_one_it_has_elsewhere():
    at = ("1800", "wazee", "", "80202", "denver")
    names = {("duke realty", at, "NC"): 0, ("duke realty", at, "FL"): 0, ("acme", at, "FL"): 0}
    desks = {(name, at): "1800 wazee 80202" for name, *_ in names}
    assert landlords.known_desks(names, desks) == {"duke realty": "1800 wazee 80202"}


def test_an_address_without_its_suite_or_zip_code_finds_the_whole_one():
    whole = written.address(["1800 WAZEE ST STE 500", "DENVER", "CO", "80202"])[1]
    bare = written.address(["1800 WAZEE ST", "DENVER", "CO", ""])[1]
    desks = meet([("prologis", whole), ("prologis targeted", bare)])
    assert len(set(desks.values())) == 1
    # Two firms in one tower stay apart
    other = written.address(["1800 WAZEE ST STE 200", "DENVER", "CO", "80202"])[1]
    desks = meet([("prologis", whole), ("prologis targeted", bare), ("acme", other)])
    assert desks["prologis", whole] == desks["prologis targeted", bare] != desks["acme", other]


def test_a_person_in_the_address_stays_out_too():
    shown, _ = written.address(["ATTN: JOHN SMITH", "12 ELM ST", "DALLAS", "TX", "75201"])
    assert shown == "12 Elm St, Dallas, TX 75201"


@pytest.mark.parametrize(
    "line",
    [
        "12 ELM ST ATTN JANE DOE",
        "12 ELM ST C/O JANE DOE",
        "ATTN JANE DOE, CFO 12 ELM ST",
        "C/O JANE DOE 12 ELM ST",
        "ATTN: TAX DEPT-JANE DOE 12 ELM ST",
        "% JANE DOE, VICE PRESIDENT, 12 ELM ST",
    ],
)
def test_nor_does_one_in_the_middle_of_a_line(line):
    assert written.address([line, "DALLAS", "TX", "75201"])[0] == "12 Elm St, Dallas, TX 75201"


def test_nor_one_on_a_line_of_its_own():
    assert written.address(["12 ELM ST", "JANE DOE", "DALLAS", "TX", "75201"])[0] == "12 Elm St, Dallas, TX 75201"
    said = written.address(["C/O ACME GROUP ATTN: JANE DOE, SVP-ASSETS, 12 ELM ST", "DALLAS", "TX", "75201"])[0]
    assert said == "C/O Acme Group, 12 Elm St, Dallas, TX 75201"


def test_a_company_or_a_tax_desk_may_stay():
    said = written.address(["C/O PROLOGIS LP ATTN TAX DEPT", "12 ELM ST", "DALLAS", "TX", "75201"])[0]
    assert said == "C/O Prologis LP Attn Tax Dept, 12 Elm St, Dallas, TX 75201"


def test_the_kind_of_company_is_not_its_name():
    assert plain("Prologis, L.P.") == plain("PROLOGIS LP") == "prologis"


def test_no_person_is_in_the_apps_file(book):
    from sqlalchemy import select

    from poprocks.owners import lots, owners

    assert not book._rows(select(lots).where(lots.c.who != "firm", lots.c.owner.isnot(None)))
    names = [r["name"] for r in book._rows(select(owners.c.name))]
    assert len(names) > 5000 and all(written.is_firm(n) for n in names)
    assert not [n for n in names if written.OWN.search(n) and not written.SURE.search(n)]


@pytest.mark.parametrize(
    "name, title",
    [
        ("Development Authority of Fulton County", True),
        ("Savannah Economic Development Authority", True),
        ("Town of Islip IDA", True),
        ("Industrial Dev Board Chatt City of", True),
        ("Butler County Port Authority", True),
        ("Green Industrial Development Group LLC", False),
        ("Ida Grove Holdings LLC", False),
        ("NorthPoint Development LLC", False),
    ],
)
def test_an_authority_that_holds_the_title_for_someone(name, title):
    assert bool(TITLE.search(name)) == title


def test_an_authority_gets_its_own_mail(book):
    """The Atlanta Development Authority shares a tower with Georgia-Pacific, and pays the taxes on seven buildings from
    there. The one of Fulton County sits on Pryor Street, whatever tenant its other tax bills go to."""
    rows = book._rows(select(owners).where(owners.c.name.contains("Development Authority")))
    post = lambda name, mail: book.post(next(r for r in rows if r["name"] == name and r["mail"].startswith(mail)))
    assert post("The Atlanta Development Authority", "133 Peachtree")["to"] == "The Atlanta Development Authority"
    fulton = [
        post("Development Authority of Fulton County", at) for at in ("141 Pryor", "7250 Graham", "3520 Piedmont")
    ]
    assert len({p["one"] for p in fulton}) == 1 and all(p["post"].startswith("141 Pryor St") for p in fulton)
    west = post("West Virginia Economic Development Authority", "% Northgate")
    assert west["to"].startswith("West Virginia") and "180 Association Dr" in west["post"]


def test_a_landlord_is_found_by_the_name_people_know(web, book):
    hit = web.get("/api/search?q=link logistics").json()[0]
    assert hit["kind"] == "owner" and hit["label"] == "Link Logistics" and int(hit["sub"].split()[0]) > 300
    held = web.get(f"/api/owner/{hit['owner']}?kind=robotics").json()
    assert held["name"] == held["known"] == "Link Logistics" and len(held["names"]) > 100
    owner = book.of(held["all"][0]["id"])
    assert owner["known"] == "Link Logistics" != owner["name"]
    assert held["mail"].startswith("PO Box 2980") or "PO Box 2980" in held["mail"] and held["mailed"] > 0.9


@pytest.mark.parametrize("typed", ["microsoft", "prologis", "general electric"])
def test_the_count_is_the_same_from_every_building(book, typed):
    """An authority holds the title of one Microsoft building in Atlanta, and Microsoft has nothing to do with the
    other 66 that it holds."""
    top = book.search(typed)[0]
    ids = book.holds(top)[0]
    assert {book.of(i)["more"] for i in ids[:: len(ids) // 9]} == {len(ids) - 1}


def test_a_landlord_is_one_across_its_names(web, book):
    top = book.search("prologis")[0]
    held = web.get(f"/api/owner/{top['id']}", params={"kind": "warehouse"}).json()
    assert held["count"] == len(held["all"]) == top["n"] > 100
    assert (
        any("Liberty" in n["name"] for n in held["names"]) and sum(n["count"] for n in held["names"]) == held["count"]
    )
    first = held["rows"][0]
    shares = [r["service"]["share"] >= 0.995 for r in held["rows"]]
    assert shares == sorted(shares, reverse=True)
    page = web.get("/api/building", params={"lon": first["lon"], "lat": first["lat"], "kind": "warehouse"}).json()
    who = page["call"]["owner"]
    assert who["name"] == first["owner"]["name"] and who["more"] == held["count"] - 1
    assert page["service"]["share"] == first["service"]["share"]
    assert who["source"]["name"] in [s["name"] for s in page["sources"]]


def test_the_spreadsheet_has_the_owner_on_every_row(web, book):
    top = book.search("eastgroup")[0]
    rows = web.get(f"/api/owner/{top['id']}/list.csv", params={"by": "2027-10"}).text.splitlines()
    assert "Parcel" in rows[0] and "By October 2027" in rows[0] and len(rows) - 1 == top["n"] > 200
    assert all("Eastgroup" in r or "East" in r or "EGP" in r or "Road 1031" in r for r in rows[1:4])


def test_every_list_says_who_to_write_to(web, book):
    around = {"lon": -80.93, "lat": 35.13, "kind": "robotics", "need": 100_000}
    picks = web.get("/api/find", params=around).json()["picks"]
    assert sum(bool(p["owner"]) for p in picks) > len(picks) / 2
    assert all(book.of(p["id"])["name"] == p["owner"]["name"] for p in picks if p["owner"])
    sheet = web.get("/api/find.csv", params=around).text.splitlines()
    assert "Where its tax bill goes" in sheet[0]
    assert all(p["owner"]["parcel"] in row for p, row in zip(picks, sheet[1:]) if p["owner"])
    pasted = {"text": "3315 Faith Church Road, Lake Park, NC\nSomewhere in Durham, NC, 200,000 SF", "kind": "robotics"}
    rows = web.post("/api/list", json=pasted).json()["rows"]
    assert [r["owner"] and r["owner"]["name"] for r in rows if r["how"] == "address"] == ["Neuse River Corporation"]
    assert all(r["owner"] is None for r in rows if r["how"] == "town")
    assert "Neuse River Corporation" in web.post("/api/list.csv", json=pasted).text


def test_excel_keeps_a_parcel_number_whole():
    assert api.as_text(api.exact("0759104140")) == '="0759104140"'
    assert api.exact("20310203E") == "20310203E"
    assert api.as_text(api.exact("2645252000000E000")) == '="2645252000000E000"'  # Excel would make it a number
    assert api.as_text('=HYPERLINK("http://x")').startswith("'") and api.as_text('="1"&A1').startswith("'")


def test_an_owner_nobody_knows(web):
    assert web.get("/api/owner/99999999").status_code == 404


def test_the_search_box_finds_owners(web):
    find = lambda q: web.get("/api/search", params={"q": q}).json()
    assert find("prologis")[0]["kind"] == "owner" and find("prologis")[0]["owner"]
    assert find("Ontario, CA")[0]["kind"] == "town"
    assert all(h["kind"] != "owner" for h in find("1800 Main St") + find("Dallas"))
    assert find("stag")[0]["label"] == "STAG Industrial" and find("3M Company")[0]["kind"] == "owner"
    exeter = find("exeter")
    assert exeter[0]["kind"] == "town" and exeter[-1]["label"] == "Exeter Property Group"
    assert find("duke realty")[0]["sub"].startswith("Prologis")  # it bought them
    assert [h["label"] for h in find("city of dallas")] == ["City of Dallas"]
    labels = [(h["label"], h["sub"]) for h in find("first industrial")]
    assert len(labels) == len(set(labels))


def test_letters_say_what_the_page_says(web):
    at = {"lon": -117.28062, "lat": 33.90403, "kind": "robotics", "by": "2027-10"}
    call = web.get("/api/building", params=at).json()["call"]
    sent = {a["who"]: a["letter"] for a in call["ask"]}
    assert all(q in sent["utility"] for q in call["ask"][0]["ask"]) and "by October 2027" in sent["utility"]
    assert "[Your name]" in sent["landlord"] and sent["electrician"] == ""


def letters_for(web, **at):
    call = web.get("/api/building", params={"kind": "robotics", **at}).json()["call"]
    return {a["who"]: a["letter"] for a in call["ask"]}


@pytest.mark.parametrize(
    "at, says",
    [
        # A listing says 3,000 amps for the whole building, and the client takes a part of it
        (
            {"lon": -85.70523, "lat": 38.1202, "space": 50_000},
            "The building has 3,000 amps at 480 volts by its listing.",
        ),
        (
            {"lon": -117.28062, "lat": 33.90403, "space": 50_000, "main": 3000},
            "The building has 3,000 amps at 480 volts.",
        ),
        ({"lon": -117.28062, "lat": 33.90403, "space": 50_000, "amps": 400}, "That space has 400 amps at 480 volts."),
        ({"lon": -117.28062, "lat": 33.90403, "amps": 400}, "It has 400 amps at 480 volts."),
        ({"lon": -121.19078, "lat": 37.91416}, "Its meter records point to a service of about 10,500 amps"),
        ({"lon": -73.59276, "lat": 43.26944}, "Its power contract points to a service of at least 13,400 amps"),
        ({"lon": -84.61346, "lat": 33.59964}, "Buildings like it usually have about 5,300 amps"),
    ],
)
def test_the_utility_hears_what_the_whole_building_has(web, at, says):
    sent = letters_for(web, **at)["utility"]
    assert says in sent
    assert ("My client would take a part of the building." in sent) == ("space" in at and "amps" not in at)


def test_a_letter_about_a_building_without_an_address(web):
    sent = letters_for(web, lon=-84.61346, lat=33.59964)
    assert (
        "Subject: Your building 0.4 miles west of Campbellton Fairburn Road, Fairburn, GA (33.59964" in sent["landlord"]
    )
    assert "Power for a building 0.4 miles west of" in sent["utility"]
    known = letters_for(web, lon=-121.19078, lat=37.91416)
    assert "square feet known as Gatorade Distribution Center, Stockton, CA" in known["landlord"]
    assert "Subject: Power for Gatorade Distribution Center, Stockton, CA" in known["utility"]
    # A development authority holds the title of the first one, and Prologis gets its tax bill
    assert sent["landlord"].startswith("Prologis\n1800 Wazee St")
    assert "under the name Development Authority of Fulton County" in sent["landlord"]


def test_a_letter_to_someone_who_isnt_named():
    person = {"who": "person", "name": "", "mail": "", "parcel": "88", "aside": ""}
    its = {"owner": person, "place": "at 12 Elm St, Dallas, TX", "sqft": 80_000, "suite": "", "floor": None}
    its |= {"plant": {"kind": "warehouse", "sqft": 80_000}, "part": False, "wants": None, "amps": 200, "volts": 480}
    letter = letters.to_owner({**its, "ask": ["How many amps is it rated for?"]}, None)
    assert letter.startswith("[The owner's name and address]") and "(parcel 88)" in letter
    assert "80,000 square feet at 12 Elm St" in letter and "A photo of the label" in letter
    assert "A photo" not in letters.to_owner({**its, "ask": ["How many can the lease promise?"]}, None)


def test_no_comma_is_left_on_its_own():
    shown, _ = written.address(["685 OAK PKWY, , KOHLER, WI 53044"])
    assert shown == "685 Oak Pkwy, Kohler, WI 53044"
    assert written.address(["60882 DEER RD , ASHLAND, WI 54806"])[0] == "60882 Deer Rd, Ashland, WI 54806"
