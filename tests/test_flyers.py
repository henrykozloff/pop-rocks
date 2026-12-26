"""A broker's PDF read like the listing in it. Every file here is made by the test, with invented companies and
people."""

import io

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from poprocks import flyers
from poprocks.api import create

OFFICE = ["Acorn Industrial Partners", "J. Doe, 555-010-0199", "200 Birch Avenue, Suite 900", "Dayton, OH 45402"]
HEAD = "6207 Cajon Boulevard, San Bernardino, CA 92407"


def pdf(*pages, **locked):
    """A PDF of pages, each a list of lines. A line is its words, or where they stand from the left and what they say:
    [(40, "Address"), (300, "SF")]."""
    out = PdfWriter()
    for lines in pages:
        page = out.add_blank_page(792, 612)
        font = {"/Type": "/Font", "/Subtype": "/Type1", "/BaseFont": "/Helvetica", "/Encoding": "/WinAnsiEncoding"}
        font = DictionaryObject({NameObject(k): NameObject(v) for k, v in font.items()})
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        said = []
        for i, line in enumerate(lines):
            for x, words in [(40, line)] if isinstance(line, str) else line:
                words = words.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
                said.append(f"BT /F1 9 Tf {x} {570 - 12 * i} Td ({words}) Tj ET")
        stream = DecodedStreamObject()
        stream.set_data("\n".join(said).encode("cp1252"))
        page[NameObject("/Contents")] = out._add_object(stream)
    if locked:
        out.encrypt(**locked)
    file = io.BytesIO()
    out.write(file)
    return file.getvalue()


FLYER = [
    ["FOR LEASE", HEAD],
    [HEAD + " PROPERTY DETAILS", "Available: 830,750 SF", "Power: 4,000 amps, 277/480 volts", "Clear height: 36'"],
    [HEAD + " FLOOR PLAN", "830,750 SF"],
    [HEAD, *OFFICE],
]


@pytest.fixture(scope="module")
def web():
    with TestClient(create(), base_url="http://127.0.0.1:47615") as client:
        yield client


@pytest.fixture(scope="module")
def read(web):
    return lambda *pages, **locked: web.post("/api/flyer", content=pdf(*pages, **locked)).json()


def test_a_flyer_opens_its_building_with_the_amps_it_says(read):
    got = read(*FLYER)
    assert got["by"] == "address" and [b["label"] for b in got["buildings"]] == ["6207 Cajon Blvd, San Bernardino, CA"]
    assert (got["amps"], got["volts"]) == (4000, 480) and "4,000 amps" in got["quote"]
    assert got["lines"] == ["6207 Cajon Blvd, San Bernardino, CA, 830,750 SF, 4,000 amps at 480 volts"]


def test_the_line_it_makes_finds_the_same_building_in_a_list(web, read):
    row = web.post("/api/list", json={"text": read(*FLYER)["lines"][0]}).json()["rows"][0]
    assert (row["how"], row["amps"], row["volts"], row["building"]["sqft"]) == ("address", 4000, None, 826_000)


def test_a_suite_is_the_same_alone_and_in_a_list(web, read):
    at = ["FOR LEASE", "14600 Innovation Dr, Suite 200", "March Air Reserve Base, CA 92518"]
    got = read([*at, "Available: 60,000 SF", "Building Size: 581,500 SF", "Power: 6,000 amps, 277/480V"])
    alone = [got[k] for k in ("amps", "main", "space")]
    [row] = web.post("/api/list", json={"text": got["lines"][0]}).json()["rows"]
    assert alone == [row[k] for k in ("amps", "main", "space")] == [None, 6000, 60_000]


def test_a_suite_keeps_the_size_of_the_building(read):
    got = read([HEAD, "Available: 200,000 SF", "Building size: 830,750 SF", "Power: 4,000 amps at 480 volts"])
    assert got["lines"] == ["6207 Cajon Blvd, San Bernardino, CA, 200,000 of 830,750 SF, 4,000 amps at 480 volts"]


def test_an_address_that_is_not_on_the_map_is_still_a_line(read):
    got = read(["12 Nowhere Lane, Dayton, OH", "61,000 SF", "800 amps at 208 volts"])
    assert got["lines"] == ["12 Nowhere Lane, Dayton, OH, 61,000 SF, 800 amps at 208 volts"]
    assert read(["Our team wishes you a happy new year and a lot of deals to close together."])["lines"] == []


def test_a_page_for_each_building_is_a_list(read):
    """What two of them have in common is said about both."""
    page = lambda street: [street, "Dayton, OH 45402", "Available 120,000 SF", "Power 2,000 amps at 480 volts"]
    got = read(page("1200 Birch Street"), page("900 Acorn Road"), page("77 Cedar Avenue"))
    assert got["by"] == "list" and got["lines"] == [
        f"{street}, Dayton, OH, 120,000 SF, 2,000 amps at 480 volts"
        for street in ("1200 Birch Street", "900 Acorn Road", "77 Cedar Avenue")
    ]


def test_a_building_named_on_several_pages_is_one_line(read):
    cover = ["AVAILABLE BUILDINGS", "1 1200 Birch Street, Dayton, OH", "2 900 Acorn Road, Dayton, OH"]
    page = lambda street, size: [
        street,
        "Dayton, OH 45402",
        f"Available {size} SF",
        "Industrial",
        "Power 1,200a/480v 3p",
    ]
    # The suites, the way a listing service prints them
    page_two = [*page("900 Acorn Road", "88,000"), "912 Industrial Direct 23,600/100 Office 23,600 $9.50 MG Vacant"]
    got = read(cover, page("1200 Birch Street", "120,000"), page_two)
    assert got["lines"] == [
        "1200 Birch Street, Dayton, OH, 120,000 SF, 1,200 amps at 480 volts",
        "900 Acorn Road, Dayton, OH, 88,000 SF, 1,200 amps at 480 volts",
    ]


AT = 40, 220, 330, 420  # where the columns of a table stand
NAMES = [
    [(AT[0], "LOCATION /"), (AT[1], "AVAIL"), (AT[2], "OFFICE"), (AT[3], "COMMENTS")],
    [(AT[0], "CONTACT"), (AT[1], "SF/ACRES"), (AT[2], "SF")],
]
ROWS = [
    [(AT[0], "Birch Logistics Park"), (AT[1], "120,000"), (AT[2], "3,000"), (AT[3], "Heavy power,")],
    [(AT[0], "1200 Birch"), (AT[1], "Divisible to"), (AT[3], "2,000 amps at")],
    [(AT[0], "Street"), (AT[1], "40,000"), (AT[3], "480 volts")],
    "Dayton, OH 45402",
    "J. Doe (555) 010-0199",
    "",
    [(AT[0], "900 Acorn Road"), (AT[1], "88,000"), (AT[2], "2,100"), (AT[3], "New roof")],
    [(AT[0], "Toledo, OH 43604"), (AT[3], "6 docks")],
    "",
]


def test_a_table_whose_cells_take_several_lines(read):
    more = [[(AT[0], "77 Cedar Avenue"), (AT[1], "61,500"), (AT[2], "N/A")], "Akron, OH 44304", ""]
    cover = ["AVAILABLE PROPERTIES", *OFFICE]
    lines = [
        "1200 Birch Street, Dayton, OH, 120,000 SF, 2,000 amps at 480 volts",
        "900 Acorn Road, Toledo, OH, 88,000 SF",
        "77 Cedar Avenue, Akron, OH, 61,500 SF",
    ]
    assert read(cover, [*NAMES, *ROWS], [*NAMES, *more, *ROWS[6:]])["lines"] == lines
    # and without the names on its second page
    assert read(cover, [*NAMES, *ROWS], [*more, *ROWS[6:]])["lines"] == lines


def test_a_file_that_cannot_be_read_says_why(web, read):
    sent = lambda file: web.post("/api/flyer", content=file)
    assert sent(pdf([], ["2"])).json()["detail"] == flyers.SCAN and sent(pdf([])).status_code == 422
    assert sent(b"%PDF-1.7 and then nothing").json()["detail"] == sent(b"").json()["detail"] == flyers.BROKEN
    assert read(*FLYER, user_password="secret", algorithm="AES-256")["detail"] == flyers.LOCKED


@pytest.mark.parametrize("how", ["RC4-128", "AES-128", "AES-256"])
def test_a_file_that_only_asks_not_to_be_changed_can_be_read(read, how):
    assert read(*FLYER, user_password="", owner_password="secret", algorithm=how)["amps"] == 4000


def test_a_file_that_is_too_big_is_turned_away(web, monkeypatch):
    monkeypatch.setattr(flyers, "LARGEST", 500)
    got = web.post("/api/flyer", content=pdf(*FLYER))
    assert got.status_code == 413 and got.json()["detail"].startswith("That file is too big.")


def test_words_with_a_shadow_and_joined_letters_are_said_once():
    assert flyers.typed("BUILDING 9BUILDING 9\n1200 Birch St  1200 Birch St\n\ufb01ber and o\ufb03ce") == [
        "BUILDING 9",
        "1200 Birch St",
        "fiber and office",
    ]


# ---------- what real flyers get up to, with invented addresses ----------

SAYS = ["61,000 SF for lease", "800 amps at 480 volts"]
LINE = "1200 Birch Street, Dayton, OH, 61,000 SF, 800 amps at 480 volts"


@pytest.mark.parametrize(
    "office",
    [
        ["Acorn Industrial Partners", "90 Cedar Avenue, Suite 900", "Dayton, OH 45402", "555.010.0199"],
        ["90 Cedar Avenue, #350, Dayton, OH 45402 | License #0199", "555.010.0199"],
        ["90 Cedar Avenue, Dayton, OH 45402", "555.010.0199 fax 555.010.0198 www.acornbirch.example.com"],
        ["For information, please contact:", "90 Cedar Avenue", "Dayton, OH 45402", "J. Doe 555-010-0199"],
    ],
)
def test_the_office_of_the_broker_is_not_the_building(read, office):
    building = ["1200 Birch Street", "Dayton, OH 45402", *SAYS]
    assert read([*office, "", *building])["lines"] == read([*building], office)["lines"] == [LINE]


def test_two_ways_to_write_an_address_are_one_building(read):
    others = ["Nearby", "77 Oak Road, Dayton, OH, 90,000 SF", "78 Elm Road, Dayton, OH, 95,000 SF"]
    got = read(["1200 BIRCH ST, DAYTON, OH 45402"], ["1200 Birch Street, Dayton, OH", *SAYS], others)["lines"]
    assert got[0].lower() == LINE.lower().replace("street", "st") and len(got) == 3


def test_an_address_can_be_in_the_name_of_the_file_only(web):
    file = pdf(["Industrial building for lease in Dayton, OH", *SAYS])
    got = web.post("/api/flyer?name=1200-BirchStreet_Flyer.pdf", content=file).json()
    assert got["lines"] == ["1200 Birch Street, Dayton, OH, 61,000 SF, 800 amps at 480 volts"]


@pytest.mark.parametrize(
    "words",
    [
        "3 drive in doors",
        "25 minute drive",
        "15 .5 mile drive to Interstate 85",
        "INTERSTATE 17 FRONTAGE ROAD",
        "US Highway #2 US Highway 280",
        "Unnamed 39 Rd",
        "30 ST. S.E.",
    ],
)
def test_what_only_looks_like_an_address(read, words):
    assert read(["1200 Birch Street, Dayton, OH 45402", *SAYS, words, "Clear height 24 feet"])["lines"] == [LINE]


@pytest.mark.parametrize("street", ["1490 N. 2200 W", "1376 OH 598", "N4365 Wisconsin 73", "3900 State Highway 13"])
def test_streets_with_a_number_for_a_name(read, street):
    assert read([f"{street}, Dayton, OH 45402", *SAYS])["lines"][0].startswith(f"{street}, Dayton, OH, 61,000 SF")


def test_lines_that_go_on_on_the_next_one():
    typed = lambda *lines: flyers.typed("\n".join(lines))
    assert typed("a former ware-", "house with drive-", "in doors") == ["a former warehouse with drive-in doors"]
    assert typed("Total building of 120,000", "SF") == ["Total building of 120,000 SF"]
    assert typed("1004 E Blue", "Lick Road") == ["1004 E Blue Lick Road"]
    assert typed("Building 1-3614 Birch Highway") == ["3614 Birch Highway, Building 1"]
    assert typed("office building for lease in", "Dayton, OH") == ["office building for lease in Dayton, OH"]
    assert typed("7 3 8 N B I R C H L A N E , D A Y T O N , O H 4 5 4 0 2") == ["738 N BIRCH LANE, DAYTON, OH 45402"]


def test_names_over_the_numbers_of_a_building(read):
    card = lambda street, size: [street, "TOTAL SF OFFICE SF DOCK DOORS CLEAR HEIGHT", "Suite E", f"{size} 1,100 5 24'"]
    got = read([*card("1200 Birch Street", "21,877"), *card("900 Acorn Road", "44,687"), "In Dayton, OH"])
    assert [line.partition(", ")[2].rpartition(", ")[2] for line in got["lines"]] == ["21,877 SF", "44,687 SF"]


def test_each_building_of_a_list_keeps_its_own_town(read):
    page = lambda street, town: [street, "Birch County", "61,000 SF", "Freestanding building for sale", f"In {town}"]
    got = read(
        page("1200 Birch Street", "Dayton, OH"), page("900 Acorn Road", "Toledo, OH"), page("77 Oak Road", "Akron, OH")
    )
    assert got["lines"] == [
        "1200 Birch Street, Dayton, OH, 61,000 SF",
        "900 Acorn Road, Toledo, OH, 61,000 SF",
        "77 Oak Road, Akron, OH, 61,000 SF",
    ]


def test_a_table_with_several_names_over_each_other(read):
    """The way the listing services of many cities print one: each row begins with its place in the list."""
    names = [
        [(60, "Property Location"), (220, "Available SF"), (330, "Const Status"), (420, "Clear Height")],
        [(220, "Office SF"), (330, "Listing Status"), (420, "Amps"), (500, "Listing Notes")],
        [(220, "Bldg SF"), (330, "Possession"), (420, "Parking")],
    ]
    row = lambda n, street, town, sizes, amps: [
        [(40, n), (60, "Birch Center"), (220, f"{sizes[0]} SF"), (330, "Existing"), (420, "30'")],
        [(60, street), (220, f"{sizes[1]} SF"), (330, "Available"), (420, amps), (500, "New roof")],
        [(60, town), (220, f"{sizes[2]} SF"), (330, "Now"), (420, "1.1:1/51"), (500, "7 docks")],
        "",
    ]
    rows = [
        *row("1", "1200 Birch Street", "Dayton, OH 45402", ("47,056", "7,650", "294,544"), "800"),
        *row("2", "900 Acorn Road", "Toledo, OH 43604", ("88,000", "1,000", "88,000"), "2000"),
    ]
    assert read([*names, *rows])["lines"] == [
        "1200 Birch Street, Dayton, OH, 47,056 of 294,544 SF, 800 amps at 480 volts",
        "900 Acorn Road, Toledo, OH, 88,000 SF, 2,000 amps at 480 volts",
    ]


def test_a_table_can_go_on_with_another_margin(read):
    """The first page has the brokers beside it, and the next ones don't."""
    moved = [[(x + 80, words) for x, words in line] if isinstance(line, list) else line for line in [*NAMES, *ROWS]]
    rest = [[(AT[0], "77 Cedar Avenue"), (AT[1], "61,500"), (AT[2], "900")], "Akron, OH 44304", "", *ROWS[6:]]
    assert len(read(moved, rest)["lines"]) == 3


def test_sizes_that_are_not_the_building(read):
    said = lambda *lines: read(["1200 Birch Street", *lines])["lines"][0].partition("OH")[2]
    town = "Dayton, OH 45402"
    assert said(f"{town} Square Feet: 34,500") == ", 34,500 SF"
    assert said(town, "61,000 SF", "The site allows expansion of up to 90,000 square feet") == ", 61,000 SF"
    assert said(town, "61,000 SF", "It can easily be expanded to 90,000 square feet") == ", 61,000 SF"
    assert said(town, "> Building Size: 61,000 SF", "Unit 1 J. Doe Co. (30,500 SF)").endswith("61,000 SF")


def test_power_that_is_not_the_main_service(read):
    said = lambda *lines: read(["1200 Birch Street, Dayton, OH 45402", "61,000 SF", *lines])["lines"][0]
    assert "200 amps" not in said("40 amps, 480 volt main panel", "200 amps, 120/240 volts on sub-panel")
    assert "0 amps" not in said("License #RB024320A")


def test_words_that_stick_to_an_address(read):
    got = read(["FOR LEASE", "SITE PLAN1200 BIRCH STREET", "Dayton, OH 45402", "Building Size: 61,000 SF"])
    assert got["lines"] == ["1200 BIRCH STREET, Dayton, OH, 61,000 SF"]


@pytest.mark.parametrize(
    "not_a_street", ["25 minute drive", "4 mile radius", "68 auto parking positions", "3.5 mile drive to I-75"]
)
def test_a_drive_is_not_a_street(read, not_a_street):
    got = read(["1200 Birch Street", "Dayton, OH 45402", "61,000 SF", not_a_street])
    assert got["lines"] == ["1200 Birch Street, Dayton, OH, 61,000 SF"]


def test_a_mile_road_is_a_street(read):
    assert read(["8080 5 Mile Rd", "Northville, MI 48167", "61,000 SF"])["lines"][0].startswith("8080 5 Mile Rd")
