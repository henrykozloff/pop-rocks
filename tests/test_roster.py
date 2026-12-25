import csv
import io
import time
import zipfile
from pathlib import Path

import numpy as np
import pytest

from poprocks import comps, listing, roster
from poprocks.api import roster_csv, whose
from poprocks.places import abroad
from poprocks.placing import core, halves

REAL = list(csv.DictReader(open(Path(__file__).parents[1] / "data" / "truth" / "services.csv", encoding="utf-8")))
SHEET = "Property Name\tAddress\tCity\tState\tAvailable SF\tBuilding SF\tAsking Rent/SF\tAmps\tVolts\n"


def test_a_table_is_read_by_the_names_of_its_columns():
    got = roster.read(SHEET + "Mission Center\t1300 S Campus Ave\tOntario\tCA\t50,000\t200,000\t$1.25\t2,000\t277/480")
    row = got["rows"][0]
    assert (row["street"], row["towns"]) == ("1300 S Campus Ave", ["Ontario CA"])
    assert (row["space"], row["sqft"], row["amps"], row["volts"]) == (50_000, 200_000, 2000, 480)
    assert len(got["head"]) == len(row["cells"]) == 9


def test_words_above_a_table_and_other_marks_between_cells():
    text = 'Inland Empire, December\n\nAddress,Size (SF),Power (kVA)\n"1300 S Campus Ave, Ontario, CA 91761","200,000",1500\n'
    row = roster.read(text)["rows"][0]
    assert row["towns"][0].startswith("Ontario, CA") and row["sqft"] == 200_000
    assert row["amps"] == listing.power("1500 kva")["amps"]


def test_an_email_with_details_under_each_address():
    text = """Hi, here is what is open near Ontario, CA:

    1. 1300 S Campus Ave, Ontario, CA 91761
       200,000 SF, 32' clear, 24 dock doors
       2,000 amps at 480V, 3 miles to Highway 60
    2) 3800 E Philadelphia St, Ontario CA
       50,000 SF available of 248,738 SF
    • 2500 N Plaza Drive, Visalia, CA - 632k"""
    rows = roster.read(text)["rows"]
    assert [r["street"] for r in rows] == ["1300 S Campus Ave", "3800 E Philadelphia St", "2500 N Plaza Drive"]
    assert (rows[0]["sqft"], rows[0]["amps"]) == (200_000, 2000)
    assert (rows[1]["sqft"], rows[1]["space"], rows[1]["amps"]) == (248_738, 50_000, None)


def test_cells_copied_without_the_row_that_names_them():
    row = roster.read("3800 E Philadelphia St\tOntario\tCA\t248,738\t2,000 amps\n1 Main St\tOntario\tCA\t99,000\t")[
        "rows"
    ][0]
    assert (row["sqft"], row["amps"]) == (248_738, 2000)


@pytest.mark.parametrize(
    "cell, sqft", [("200k", 200_000), ("50,000 - 200,000", 200_000), ("1.2M SF", 1_200_000), ("TBD", None)]
)
def test_sizes(cell, sqft):
    assert roster.size(cell) == sqft


def test_one_listing_is_not_a_list():
    flyer = """FOR LEASE: 1300 S Campus Ave, Ontario, CA
    200,000 SF distribution building
    2,000 amps, 277/480 volts
    30 dock high doors
    5 miles from Ontario Airport Way
    Exclusively listed by Somebody Realty
    4141 Inland Empire Blvd, Suite 100"""
    assert roster.is_one(flyer) and roster.is_one("1300 S Campus Ave, Ontario, CA, 200,000 SF, 2,000 amps")
    assert not roster.is_one("1300 S Campus Ave, Ontario, CA\n3800 E Philadelphia St, Ontario, CA")
    assert not roster.is_one(comps.example())


def test_a_workbook():
    def cell(at, v):
        kind = {"A": "s", "B": "inlineStr"}.get(at[0], "n")
        inner = f"<is><t>{v}</t></is>" if kind == "inlineStr" else f"<v>{v}</v>"
        return f'<c r="{at}" t="{kind}">{inner}</c>'

    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as z:
        z.writestr(
            "xl/sharedStrings.xml",
            f"<sst {ns}><si><t>Address</t></si><si><r><t>1 Main </t></r><r><t>St</t></r></si></sst>",
        )
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData/></worksheet>")
        rows = f"<row>{cell('A1', 0)}{cell('B1', 'City')}{cell('D1', '7')}</row><row>{cell('A2', 1)}{cell('D2', '200000.0')}</row>"
        z.writestr("xl/worksheets/sheet2.xml", f"<worksheet {ns}><sheetData>{rows}</sheetData></worksheet>")
    assert roster.from_sheet(file.getvalue())["text"] == "Address\tCity\t\t7\n1 Main St\t\t\t200000\n"
    with pytest.raises(ValueError, match="couldn't be opened"):
        roster.from_sheet(b"not a workbook")


@pytest.mark.parametrize(
    "a, b",
    [
        ("West 12th St.", "W 12 Street"),
        ("SD Highway 169", "Hwy 169"),
        ("Highway 11W", "Highway 11 W"),
        ("West Ave", "W Avenue"),
    ],
)
def test_streets_spelled_two_ways(a, b):
    assert core(a) == core(b)


def as_list(rows):
    return "\n".join(f"{r['address']}, {r['city']}, {r['state']}, {int(r['sqft']):,} SF, {r['quote']}" for r in rows)


@pytest.mark.parametrize("some", [REAL[:105], REAL[105:]], ids=["first half", "second half"])
def test_real_listings_all_get_an_answer(engine, some):
    got = engine.roster(as_list(some), "robotics")["rows"]
    how = [r["how"] for r in got]
    assert len(got) == len(some) and how.count("lost") == 0
    assert how.count("address") + how.count("street") >= 31
    for r in got:  # the amps in the listing are the ones used, or this roof's or this space's share of them
        assert r["service"]["known"] or r["service"]["main"]["known"]


def test_a_street_and_a_size_find_the_right_roof(engine):
    """With the house number hidden it has to find the same building, or say nothing."""
    b, rng = engine.buildings, np.random.default_rng(7)
    right = wrong = 0
    for r in b.get(rng.choice(len(b), 500)):
        if r["address"] and r["city"]:
            found = engine.placing._beside(halves(r["address"])[1], r, r["sqft"] * np.exp(rng.normal(0, 0.02)))
            right += bool(found and found["id"] == r["id"])
            wrong += bool(found and found["id"] != r["id"])
    assert right > 60 and wrong <= 0.06 * right


def test_the_list_and_the_page_agree(engine):
    text = SHEET + "\n".join(
        [
            "\t3800 E Philadelphia St\tOntario\tCA\t50,000\t248,738\t\t400\t480",
            "\t6207 Cajon Blvd\tSan Bernardino\tCA\t50,000\t830,750\t\t4,000\t480",
            "\t2500 N Plaza Drive\tVisalia\tCA\t\t632,234\t\t\t",
        ]
    )
    rows = {r["at"]: r for r in engine.roster(text, "cells")["rows"]}
    assert (rows[0]["main"], rows[0]["space"]) == (400, 50_000)
    assert (rows[1]["amps"], rows[1]["main"]) == (None, 4000)
    assert not rows[2]["service"]["known"]
    for r in rows.values():
        page = engine.building(r["lon"], r["lat"], "cells", None, r["amps"], r["volts"], r["space"], r["main"])
        for k in ("share", "helped", "amps", "need_amps"):
            assert page["service"][k] == r["service"][k]


def test_a_row_without_a_town_is_near_the_others(engine):
    text = "Address\tSF\n3800 E Philadelphia St, Ontario, CA\t248,738\n6207 Cajon Blvd\t830,750"
    rows = {r["at"]: r for r in engine.roster(text, "robotics")["rows"]}
    assert rows[1]["how"] == "address" and rows[1]["place"] == "San Bernardino, CA"


def test_what_it_cannot_answer(engine):
    text = "Address\tCity\tState\tSF\n3 Nowhere Lane\t\t\t90,000\n1 Nowhere Lane\tOntario\tCA\t\n2 Nowhere Lane\tOntario\tCA\t12,000"
    got = engine.roster(text, "robotics")["rows"]
    assert [r["how"] for r in got] == ["lost"] * 3
    assert "town" in got[0]["notes"][0] and "how big" in got[1]["notes"][0] and "50,000" in got[2]["notes"][0]


def test_the_spreadsheet_keeps_what_came_in(engine):
    text = comps.example()
    out = roster_csv(engine.roster(text, "robotics"))
    rows = list(csv.reader(io.StringIO(out)))
    mine = [line.split("\t") for line in text.split("\n")]
    assert rows[0][:5] == mine[0] and sorted(r[:5] for r in rows) == sorted(mine)
    assert [int(r[5]) for r in rows[1:]] == list(range(1, len(mine)))
    shares = [int(r[6].strip("%")) for r in rows[1:]]
    assert shares == sorted(shares, reverse=True)


# ---------- what four people tripped over ----------


def table(head, *rows):
    return roster.read("\n".join(["\t".join(head.split("|")), *("\t".join(r.split("|")) for r in rows)]))


@pytest.mark.parametrize(
    "head, row",
    [
        ("Address|Address 2|City|State", "6207 Cajon Blvd||San Bernardino|CA"),
        ("Address|City|State|Owner Address", "6207 Cajon Blvd|San Bernardino|CA|100 Main St, Dallas, TX"),
        ("Address|City|State|Broker Email Address", "6207 Cajon Blvd|San Bernardino|CA|bob@example.com"),
        ("Property Name|Street|City|State", "Cajon Logistics Center|6207 Cajon Blvd|San Bernardino|CA"),
        ("Property Type|Location|City|State", "Industrial|6207 Cajon Blvd|San Bernardino|CA"),
        ("Building|City|St.|Property Address", "Cajon Center|San Bernardino|CA|6207 Cajon Blvd"),
        ("Property Address|City|Property State|Notes", "6207 Cajon Blvd|San Bernardino|California|near 1 Main St"),
    ],
)
def test_the_address_is_the_column_with_addresses_in_it(head, row):
    (r,) = table(head, row)["rows"]
    assert (r["street"], r["towns"]) == ("6207 Cajon Blvd", ["San Bernardino CA"])


@pytest.mark.parametrize(
    "head, cells, amps",
    [
        ("Amps", "4,000+", 4000),
        ("Amps", "±4,000", 4000),
        ("Power", "4000/480V", 4000),
        ("Power", "4000 - 480V - 3P", 4000),
        ("Power", "2 x 2000", 4000),
        ("Amps", "4k", 4000),
        ("Power", "2,000A + 2,600A", 4600),
        ("Current Amps", "4000", 4000),
        ("Power (amps/kVA)", "4000", 4000),
        ("Service Type|Amps", "NNN|4,000", 4000),
        ("Electric Utility|Rail Service|Amps", "SCE|Yes|4,000", 4000),
        ("Amps|kVA", "|3000", 3610),
        ("Suite|Amps", "Suite 200A|", None),
    ],
)
def test_the_amps_in_a_table(head, cells, amps):
    (r,) = table(f"Address|Building SF|{head}", f"1200 A Street|248,738|{cells}")["rows"]
    assert r["amps"] == amps


def test_a_number_nobody_can_read_is_said_out_loud():
    (r,) = table("Address|Building SF|Power", "1 Main St|200,000|call re 4000ish")["rows"]
    assert r["amps"] is None and r["unread"] == "call re 4000ish"


@pytest.mark.parametrize(
    "other", ["Site Area (SF)", "Parcel Size (SF)", "Yard SF", "Mezzanine SF", "Bay Size", "Office SF"]
)
def test_the_size_is_the_buildings(other):
    (r,) = table(f"Address|{other}|Building SF", "1 Main St|540,000|248,738")["rows"]
    assert (r["sqft"], r["space"]) == (248_738, None)
    (r,) = table("Address|Rentable SF", "1 Main St|248,738")["rows"]
    assert r["sqft"] == 248_738


@pytest.mark.parametrize(
    "line, street, sqft, amps",
    [
        ("1200 A Street, Hayward, CA, 248,738 SF", "1200 A Street", 248_738, None),
        ("3800 E Philadelphia St, Unit 400A, Ontario, CA, 248,738 SF", "3800 E Philadelphia St", 248_738, None),
        ("2260 S Haven Ave 166,300 SF, Ontario, CA, 1,000+ amps", "2260 S Haven Ave", 166_300, 1000),
        ("Austin, TX - 3206 Industrial Terrace - 59,000 SF", "3206 Industrial Terrace", 59_000, None),
        ("1 Main St, Dallas, TX, 200,000 SF building 2,000 amps", "1 Main St", 200_000, 2000),
    ],
)
def test_one_line(line, street, sqft, amps):
    (r,) = roster.read(line)["rows"]
    assert (r["street"], r["sqft"], r["amps"]) == (street, sqft, amps)


def test_doors_and_a_signature_are_not_buildings():
    text = """6207 Cajon Blvd, San Bernardino, CA
    830,750 SF, 185 foot truck court
    120 dock doors, 4 drive-in doors
    4,000 amps
    3800 E Philadelphia St, Ontario, CA
    248,738 SF
    2 drive-in doors
    2,000 amps at 480V

    Thanks,
    Bob
    3501 Jamboree Road, Newport Beach, CA
    (949) 555-0100"""
    rows = roster.read(text)["rows"]
    assert [(r["street"], r["sqft"], r["amps"]) for r in rows] == [
        ("6207 Cajon Blvd", 830_750, 4000),
        ("3800 E Philadelphia St", 248_738, 2000),
    ]


def test_a_heading_belongs_to_the_address_under_it():
    apart = """Here is what is open:

    Haven Center, 166,300 SF
    2260 S Haven Ave, Ontario, CA

    Philadelphia Building, 248,738 SF
    3800 E Philadelphia St, Ontario, CA"""
    for text in apart, "\n".join(line for line in apart.splitlines()[2:] if line.strip()):
        rows = roster.read(text)["rows"]
        assert [(r["street"][:4], r["sqft"]) for r in rows] == [("2260", 166_300), ("3800", 248_738)]


@pytest.mark.parametrize(
    "opening",
    [
        "Here are the properties, with square footage and power",
        "Please see available buildings, all sizes approximate:",
        "Available sites, location, size",
    ],
)
def test_a_sentence_is_not_the_top_of_a_table(opening):
    text = f"{opening}\n6207 Cajon Blvd, San Bernardino, CA, 830,750 SF, 4,000 amps\n1 Main St, Ontario, CA, 99,000 SF, 800 amps"
    assert [(r["street"], r["amps"]) for r in roster.read(text)["rows"]] == [
        ("6207 Cajon Blvd", 4000),
        ("1 Main St", 800),
    ]


def test_no_row_goes_missing():
    head = "Address\tSuite\tAvailable SF\tAmps\tNotes\n"
    got = roster.read(
        head
        + '6207 Cajon Blvd\tA\t400,000\t1,500\t"Class A\n\tB\t430,750\t2,500\t\n1 Main St\t\t99,000\t\t\nTotal\t\t929,750\t\t\n'
    )
    assert [(r["street"], r["suite"], r["space"]) for r in got["rows"]] == [
        ("6207 Cajon Blvd", "Suite A", 400_000),
        ("6207 Cajon Blvd", "Suite B", 430_750),
        ("1 Main St", "", 99_000),
    ]
    assert [r["cells"][0] for r in got["aside"]] == ["Total"]


def test_names_far_down_and_a_column_far_right():
    above = "\n".join(f"Disclaimer line {i}" for i in range(14))
    wide = "\t".join(f"Extra {'x' * (i % 5)}" for i in range(60))
    text = f"{above}\nAddress\tCity\t{wide}\tAmps\n1 Main St\tOntario\t" + "\t" * 60 + "2,000"
    assert roster.read(text)["rows"][0]["amps"] == 2000


def test_whose_amps_they_are():
    roof = {"sqft": 200_000, "use": "Warehouse", "name": ""}
    row = {"sqft": 200_000, "space": 50_000, "amps": 2000.0, "volts": 480, "own": False}
    fit, _ = roster.terms(row, roof, "address")
    assert (fit["main"], fit["amps"], fit["space"]) == (2000, None, 50_000)
    fit, notes = roster.terms({**row, "own": True}, roof, "address")
    assert (fit["main"], fit["amps"]) == (None, 2000) and "even share is 500" in notes[0]
    # The list's own size decides the share when the roof on the map is only a part of the building
    fit, _ = roster.terms({**row, "sqft": 400_000}, roof, "address")
    assert (fit["amps"], fit["share_of"]) == (250, 2000)
    # A small share is never under 50 amps at 480 volts, and a higher voltage needs fewer amps for the same power
    small = lambda volts: roster.terms({**row, "sqft": 400_000, "amps": 100.0, "volts": volts}, roof, "address")[0]
    assert (small(480)["amps"], small(None)["amps"], small(208)["amps"], small(12_470)["amps"]) == (50, 50, 50, 10)
    # More amps can never make the answer worse
    share = [roster.terms({**row, "amps": float(a)}, roof, "address")[0]["main"] for a in range(400, 4000, 100)]
    assert share == sorted(share)


def test_suites_with_their_own_amps():
    head = "Address|Suite|Building SF|Available SF|Amps"
    own = lambda *amps: [
        r["own"] for r in table(head, *(f"1 Main St|{i}|200,000|50,000|{a}" for i, a in enumerate(amps, 100)))["rows"]
    ]
    assert own(400, 600) == [True, True]
    assert own(2000, 2000) == [False, False]


@pytest.mark.parametrize(
    "words, label",
    [
        ("Ontario, CA 91761, 2,000 amps", "Ontario, CA"),
        ("New York, New York", "New York City, NY"),
        ("Kansas City, MO", "Kansas City, MO"),
        ("South Austin, Texas", "Austin, TX"),
        ("Newark, CA", "Newark, CA"),
        ("McCook IL", "McCook, IL"),
    ],
)
def test_the_state_someone_typed_is_kept(engine, words, label):
    assert engine.placing.where(words)["spots"][0]["label"].lower() == label.lower()


def test_one_bad_row_never_costs_the_others(engine):
    text = "Address\tCity\tState\tBuilding SF\n" + "\n".join(
        [
            "6207 Cajon Boulevard\tSan Bernardino\tCA\t830,750",
            "999 Zebra Rd\tWest Haven\tCT\t200,000",
            "12 Unknown Rd\t\tMI\t200,000",
            "500 Nowhere Rd\tSmall Place\tFL\t200,000",
            "90 East 5th St\tBayonne\tNJ\t200,000",
        ]
    )
    rows = engine.roster(text, "robotics")["rows"]
    assert len(rows) == 5 and not [r for r in rows if r["how"] == "lost"]
    assert {r["place"][-2:] for r in rows} == {"CA", "CT", "MI", "FL", "NJ"}


@pytest.mark.parametrize(
    "row, place, how",
    [
        ("100 Passaic Ave\tFairfield\tNJ\t07004\t", "Fairfield, NJ", "address"),  # Kearny has one too
        (
            "30 Commerce Way\tTewksbury\tMA\t01876\t59,484",
            "Tewksbury, MA",
            "street",
        ),  # and Woburn, and it has two owners
        ("4400 North Sam Houston Pkwy W\tHouston\tTX\t77086\t95,000", "Houston, TX", "address"),
        ("12540 Taylor Road\tHouston\tTX\t\t55,600", "Houston, TX", "address"),  # 20 miles from downtown
        ("6207 Cajon Raod\tSan Bernardino\tCA\t\t830,750", "San Bernardino, CA", "address"),
    ],
)
def test_the_right_one_of_two(engine, row, place, how):
    (r,) = engine.roster("Address\tCity\tState\tZip\tBuilding SF\n" + row, "robotics")["rows"]
    assert (r["how"], r["place"]) == (how, place) and r["name"].split()[0] == row.split()[0]


def test_a_town_without_its_state_is_the_one_near_the_others(engine):
    text = "Address\tCity\tBuilding SF\n1 Nowhere Rd\tBloomington\t150,000\n2 Nowhere Rd\tCarmel, IN\t100,000"
    rows = {r["at"]: r for r in engine.roster(text, "robotics")["rows"]}
    assert rows[0]["place"] == "Bloomington, IN" and "state" in rows[0]["notes"][-1]


def test_the_spreadsheet_names_whose_amps_and_every_row_left_out(engine):
    text = "Address\tCity\tState\tBuilding SF\tAvailable SF\tAmps\n6207 Cajon Blvd\tSan Bernardino\tCA\t830,750\t100,000\t4,000\nTotal\t\t\t830,750\t\t"
    rows = list(csv.DictReader(io.StringIO(roster_csv(engine.roster(text, "robotics")))))
    assert rows[0]["Where those amps come from"] == "Even share of the 4,000 amps in your list"
    assert rows[1]["Address"] == "Total" and "no address" in rows[1]["Notes"]


def test_the_sheet_with_the_buildings_wins():
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    text = lambda at, v: f'<c r="{at}" t="inlineStr"><is><t>{v}</t></is></c>'
    sheet = lambda *rows: (
        f"<worksheet {ns}><sheetData>"
        + "".join(f"<row>{''.join(text(f'{c}{i}', v) for c, v in zip('ABC', r))}</row>" for i, r in enumerate(rows, 1))
        + "</sheetData></worksheet>"
    )
    head = ("Address", "City", "Amps")
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as z:
        names = [("Old", "hidden"), ("Cover", "visible"), ("Data", "visible")]
        tabs = "".join(f'<sheet name="{n}" state="{s}" r:id="r{i}"/>' for i, (n, s) in enumerate(names, 1))
        links = "".join(f'<Relationship Id="r{i}" Target="worksheets/sheet{i}.xml"/>' for i in (1, 2, 3))
        z.writestr("xl/workbook.xml", f"<workbook {ns} {rel}><sheets>{tabs}</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", f"<Relationships>{links}</Relationships>")
        z.writestr("xl/worksheets/sheet1.xml", sheet(head, ("9 Old Rd", "Reno", "1")))
        z.writestr("xl/worksheets/sheet2.xml", sheet(("Availability Report",), ("December",)))
        z.writestr("xl/worksheets/sheet3.xml", sheet(head, ("1 Main St", "Ontario", "2,000")))
    got = roster.from_sheet(file.getvalue())
    assert got["sheet"] == "Data" and "1 Main St" in got["text"]


# ---------- what the second three tripped over ----------


def seen(text: str) -> list[tuple]:
    return [(r["street"], r["towns"][-1:], r["sqft"], r["space"], r["amps"]) for r in roster.read(text)["rows"]]


def test_a_town_on_its_own_line_is_for_everything_under_it():
    text = """Dallas, TX
    10202 Miller Road - 119,800 SF - 2,500 amps
    4666 Duncanville Rd - 165,900 SF - 1,000 amps
    Memphis, TN
    4650 Quality Dr - 367,800 SF - 3,000 amps"""
    assert [r[1] for r in seen(text)] == [["Dallas, TX"], ["Dallas, TX"], ["Memphis, TN"]]
    text = "Hi\n\nDallas:\n1 Oak Rd - 90,000 SF\n\nMemphis:\n2 Elm Rd - 90,000 SF"
    assert [g["under"][0] for g in roster.groups(text, roster.nobody)[0]] == ["Dallas", "Memphis"]
    rows = (
        "Address\tBuilding SF\nONTARIO, CA\t\n1383 S Cucamonga Ave\t93,000\nTOLEDO, OH\t\n830 N Westwood Ave\t150,000"
    )
    assert [r[1] for r in seen(rows)] == [["ONTARIO, CA"], ["TOLEDO, OH"]]
    assert seen("Market\tAddress\tSF\nToledo, OH\t830 N Westwood Ave\t150,000")[0][1] == ["Toledo, OH"]


def test_a_town_under_an_address_is_for_that_address():
    text = "4650 Quality Dr\nMemphis, TN 38118\n367,800 SF\n10202 Miller Road\nDallas, TX 75238\n119,800 SF"
    rows = roster.read(text)["rows"]
    assert [r["towns"][0] for r in rows] == ["Memphis, TN 38118", "Dallas, TX 75238"]


@pytest.mark.parametrize(
    "cell, amps, volts",
    [
        ("480/277V, 2000A", 2000, 480),
        ("1,200a/277-480v 3p 4w", 1200, 480),
        ("800a/120-208v 3p", 800, 208),
        ("277/480V, heavy power", None, 480),
        ("120/208V 3PH", None, 208),
        ("480", None, 480),
        ("600/480V", 600, 480),
        ("2 services @ 2,000 amps", 4000, 480),
        ("2,000A x 2", 4000, 480),
        ("2,000A existing / 4,000A proposed", 2000, 480),
        ("800 amps, can go to 3,000 amps", 800, 480),
        ("4K amps", 4000, 480),
        ("2,000 amps, 480V, LED lighting", 2000, 480),
        ("up to 4,000 amps", None, None),
    ],
)
def test_volts_are_never_amps(cell, amps, volts):
    row = roster.read(f"Address\tCity\tSF\tPower\n1 Oak Rd\tOntario\t90,000\t{cell}")["rows"][0]
    assert (row["amps"], row["volts"]) == (amps, volts)
    assert bool(row["unread"]) == (cell == "up to 4,000 amps")


@pytest.mark.parametrize(
    "head, cells",
    [
        ("Building Size\tSpace Available\tService Size", "164,100 SF\t52,000 SF\t2,000 Amps"),
        ("Total Building Size\tSize\tPanel Size", "164,100 SF\t52,000 SF\t2,000 Amps"),
        ("RBA\tSpace Size\tElectrical Service Size", "164,100\t52000\t2,000"),
    ],
)
def test_sizes_go_where_they_belong(head, cells):
    row = seen(f"Address\tCity\t{head}\n4375 E Lowell St\tOntario\t{cells}")[0]
    assert row[2:] == (164_100, 52_000, 2000)


def test_suites_under_one_address_are_a_row_each():
    text = "1600 Rock Creek Blvd, Joliet, IL 60431\n138,400 SF building\nSuite 100: 48,400 SF, 400 amps\nSuite 200: 45,000 SF, 2,000 amps"
    rows = roster.read(text)["rows"]
    assert [(r["suite"], r["sqft"], r["space"], r["amps"]) for r in rows] == [
        ("Suite 100", 138_400, 48_400, 400),
        ("Suite 200", 138_400, 45_000, 2000),
    ]


def test_rows_without_the_names_of_their_columns():
    text = "1301 Morse Ave\tElk Grove Village\tIL\t60007\t80,000\t80,000\t1,200\t480\t22\t$8.25\n"
    text += "950 W Thorndale Ave\tElk Grove Village\tIL\t60007\t95,900\t30,000\t2,000\t480\t24\t$8.50"
    got = roster.read(text)
    assert [r[2:] for r in seen(text)] == [(80_000, 80_000, 1200), (95_900, 30_000, 2000)]
    assert got["guessed"].startswith("Address, City, State, Zip, Building SF, Available SF, Amps, Volts")
    assert seen("950 W Thorndale Ave\tElk Grove Village\tIL\t95900\t2000")[0][2:] == (95_900, None, 2000)


def test_sums_without_a_name_are_left_out():
    text = "Property\tUnit\tSF\n1600 Rock Creek Blvd, Joliet, IL\tA\t48,400\n\tB\t90,000\n\t\t138,400\n"
    text += "1951 Terminal Ct, Joliet, IL\t1\t70,000\n\t2\t63,400\n\t\t133,400\n\t\t271,800"
    got = roster.read(text)
    assert [r["sqft"] for r in got["rows"]] == [48_400, 90_000, 70_000, 63_400] and len(got["aside"]) == 3


def test_an_office_under_a_phone_number_is_not_for_lease():
    flyer = (
        "{} \n80,000 SF, 1,200 amps\n\nA Broker\n(310) 555-0100\nLic. 01234567\n19700 Figueroa St, Carson, CA 90745\n\n"
    )
    got = roster.read(
        flyer.format("1301 Morse Ave, Elk Grove Village, IL") + flyer.format("5310 Airways Blvd, Memphis, TN")
    )
    assert [r["street"] for r in got["rows"]] == ["1301 Morse Ave", "5310 Airways Blvd"] and len(got["aside"]) == 2


def test_no_line_gives_its_amps_to_the_building_above():
    text = """3800 E Philadelphia St, Ontario, CA - 248,738 SF - 1,000 amps
    100 Minuteman Rd, Andover, MA - 248,300 SF - 3,000 amps
    Airport Center, Memphis, TN - 200,000 SF - 2,000 amps
    13010 Bay Industrial Dr, Gibsonton, FL - 100k SF"""
    rows = roster.read(text)["rows"]
    assert [r["amps"] for r in rows] == [1000, 3000, 2000, None]
    assert [r["street"] for r in rows] == ["3800 E Philadelphia St", "100 Minuteman Rd", "", "13010 Bay Industrial Dr"]


def test_two_tables_in_one_paste():
    one = "Address\tCity\tBuilding SF\tAmps\n6207 Cajon Blvd\tSan Bernardino\t830,750\t4,000\n\n"
    two = "Property\tAddress\tCity\tAmps\tBuilding SF\nWest\t3800 E Philadelphia St\tOntario\t2,000\t248,738"
    got = roster.read(one + two)
    assert [r[2:] for r in seen(one + two)] == [(830_750, None, 4000), (248_738, None, 2000)]
    assert got["head"] == ["Address", "City", "Building SF", "Amps", "Property"]
    assert got["rows"][1]["cells"] == ["3800 E Philadelphia St", "Ontario", "248,738", "2,000", "West"]


def test_a_merged_address_keeps_its_town_and_its_size():
    text = "Address\tCity\tState\tSuite\tAvailable SF\tBuilding SF\n6207 Cajon Blvd\tSan Bernardino\tCA\tA\t200,000\t830,750\n\t\t\tB\t300,000\t"
    row = roster.read(text)["rows"][1]
    assert (row["street"], row["towns"], row["sqft"]) == ("6207 Cajon Blvd", ["San Bernardino CA"], 830_750)


@pytest.mark.parametrize(
    "street",
    ["5200 Dr Martin Luther King Jr Blvd", "13565 Freeway Dr", "1024 Avenue M", "3512 FM 2148 N", "W5759 Prospect Rd"]
    + ["500 St. Louis Ave", "16725 West Park Circle Drive", "2408 Texas Avenue South", "237 Highway 79 Bypass South"],
)
def test_a_street_is_read_up_to_its_end(street):
    assert roster.street(f"{street}, Somewhere, TX - 100,000 SF") == street


def test_a_street_is_not_an_avenue(engine):
    rows = "300 South 55th St\tPhoenix\tAZ\t2,000\n300 South 55th Ave\tPhoenix\tAZ\t2,000"
    got = {r["at"]: r for r in engine.roster(f"Address\tCity\tState\tAmps\n{rows}", "robotics")["rows"]}
    assert (got[0]["how"], got[1]["how"]) == ("lost", "address")


def test_short_names_of_rural_roads():
    assert core("CR 2321") == core("Co. Rd. 2321") == core("County Road 2321") != core("FM 2321")
    assert core("SH 36") == core("State Highway 36")
    assert halves("W5759 Prospect Road") == ("w5759", "Prospect Road")


@pytest.mark.parametrize("typed", ["16300 1/2 Bratton Lane", "16300 Bratton Lane"])
def test_half_numbers_like_the_ones_in_austin(engine, typed):
    row = engine.roster(f"Address\tCity\tState\n{typed}\tAustin\tTX\n100 Congress Ave\tAustin\tTX", "robotics")["rows"][
        0
    ]
    assert row["how"] == "address" and row["sqft"] == 101_100


def test_a_whole_buildings_amps_stay_as_typed(engine):
    row = {"sqft": 198_900}
    fit, _ = roster.terms({"sqft": 236_228, "space": None, "amps": 2500.0, "volts": 480, "own": False}, row, "address")
    assert fit["amps"] == 2500 and fit["share_of"] is None


# ---------- what a close reading turned up ----------

CAJON, PHILADELPHIA = "6207 Cajon Blvd|San Bernardino|CA", "3800 E Philadelphia St|Ontario|CA"


@pytest.mark.parametrize(
    "head, cells, amps",
    [
        ("Electric Use (kWh/mo)", "84,000", None),
        ("Proposed Amps|Existing Amps", "10,000|2,000", 2000),
        ("Amps|Generator (kVA)", "|2,000", None),
        ("Amps|Generator", "|2,000 kVA", None),
        ("Electric Meter #", "44100", None),
        ("Year in Service|Amps", "2019|", None),
        ("# of Amps", "2,000", 2000),
        ("Additional Notes", "2,000 amps at 480V", 2000),
    ],
)
def test_only_the_service_it_has_today_is_its_amps(head, cells, amps):
    (r,) = table(f"Address|City|State|SF|{head}", f"{CAJON}|830,750|{cells}")["rows"]
    assert (r["amps"], r["sqft"], r["unread"]) == (amps, 830_750, "")


def test_planned_amps_are_quoted_and_not_used(engine):
    text = f"Address|City|State|SF|Proposed Amps\n{CAJON}|830,750|10,000".replace("|", "\t")
    (r,) = engine.roster(text, "robotics")["rows"]
    assert not r["service"]["known"] and r["notes"][0].startswith('"Proposed Amps: 10,000" doesn\'t say')


def workbook(rows: list[str], styles: str) -> bytes:
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as z:
        z.writestr("xl/styles.xml", f"<styleSheet {ns}>{styles}</styleSheet>")
        body = "".join(f"<row>{r}</row>" for r in rows)
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{body}</sheetData></worksheet>")
    return file.getvalue()


def test_a_date_in_a_workbook_is_not_a_size():
    text = lambda v: f'<c t="inlineStr"><is><t>{v}</t></is></c>'
    head = "".join(map(text, ["Address", "City", "State", "Building SF", "Available", "Vacant", "Amps"]))
    spot = "".join(map(text, CAJON.split("|")))
    row = f'{spot}<c s="1"><v>830750</v></c><c s="2"><v>46388</v></c><c s="3"><v>46388.5</v></c><c><v>4000</v></c>'
    styles = (
        '<numFmts><numFmt numFmtId="164" formatCode="[$-409]mmm\\-yy"/>'
        '<numFmt numFmtId="165" formatCode="#,##0 &quot;sq yd&quot;"/></numFmts>'
        '<cellXfs><xf numFmtId="0"/><xf numFmtId="165"/><xf numFmtId="14"/><xf numFmtId="164"/></cellXfs>'
    )
    got = roster.from_sheet(workbook([head, row], styles))["text"]
    assert got.splitlines()[1].split("\t")[3:] == ["830750", "1/1/2027", "1/1/2027", "4000"]
    assert seen(got)[0][2:] == (830_750, None, 4000)


@pytest.mark.parametrize("name", ["Date Available", "Vacant As Of"])
def test_a_column_of_dates_is_not_the_space(name):
    (r,) = table(f"Address|City|State|Building SF|{name}|Amps", f"{CAJON}|830750|46388|4000")["rows"]
    assert (r["sqft"], r["space"], r["amps"]) == (830_750, None, 4000)


@pytest.mark.parametrize(
    "name, cell", [("Size (sqm)", "77,179"), ("Building m2", "77,179"), ("Size", "77,179 sqm"), ("Size", "77,179 m²")]
)
def test_square_meters_become_feet(name, cell):
    (r,) = table(f"Address|City|State|{name}|Amps", f"{CAJON}|{cell}|2,000")["rows"]
    assert (r["sqft"], r["space"], r["amps"]) == (830_747, None, 2000)


def test_a_heading_with_a_size_stays_over_its_own_building():
    text = """Cajon Logistics Center - 830,750 SF
    6207 Cajon Blvd, San Bernardino, CA
    4,000 amps
    Philadelphia Building - 248,738 SF
    3800 E Philadelphia St, Ontario, CA
    400 amps"""
    assert [r[2:] for r in seen(text)] == [(830_750, None, 4000), (248_738, None, 400)]


@pytest.mark.parametrize("last", ["\n248,738 SF", ""])
def test_an_opening_with_a_size_is_not_a_heading(last):
    text = f"""Two over 100,000 SF:
    6207 Cajon Blvd, San Bernardino, CA
    4,000 amps
    830,750 SF
    3800 E Philadelphia St, Ontario, CA
    400 amps{last}"""
    assert [r[2:] for r in seen(text)] == [(830_750, None, 4000), (248_738 if last else None, None, 400)]


def test_a_short_email_with_many_details_is_a_list():
    text = """6207 Cajon Blvd, San Bernardino, CA
    830,750 SF
    40' clear
    4,000 amps

    3800 E Philadelphia St, Ontario, CA
    248,738 SF
    30' clear
    400 amps"""
    assert not roster.is_one(text)
    labeled = "Address: {}\nBuilding Size: {} SF\nPower: {} amps\nClear: 32'\n"
    four = [
        ("6207 Cajon Blvd, San Bernardino, CA", "830,750", "4,000"),
        ("3800 E Philadelphia St, Ontario, CA", "248,738", "400"),
        ("1301 Morse Ave, Elk Grove Village, IL", "80,000", "1,200"),
        ("2500 N Plaza Drive, Visalia, CA", "632,234", "2,000"),
    ]
    assert not roster.is_one("".join(labeled.format(*b) for b in four))
    assert roster.is_one(labeled.format(*four[0]) + "\n" + labeled.format(*four[0]))  # one flyer, two pages


def test_a_total_in_the_notes_is_not_a_sum():
    got = table(
        "Address|City|State|Suite|Available SF|Amps|Notes",
        f"{CAJON}|A|400,000|1,500|",
        "|||B|430,750|2,500|Total HVAC",
        "Haven Center|Ontario|CA||248,738|400|140 dock doors total",
        "|||Total|1,079,488|4,400|",
        "Portfolio total||||1,079,488||",
    )
    assert [(r["street"][:4], r["space"], r["amps"]) for r in got["rows"]] == [
        ("6207", 400_000, 1500),
        ("6207", 430_750, 2500),
        ("", 248_738, 400),
    ]
    assert len(got["aside"]) == 2


def test_a_table_out_of_a_pdf():
    text = """Address                 City               State       SF    Amps
6207 Cajon Blvd         San Bernardino     CA     830,750     400
3800 E Philadelphia St  Ontario            CA     248,738   4,000
1301 Morse Ave          Elk Grove Village  IL               1,200
Total                                           1,079,488"""
    got = roster.read(text)
    assert [r[2:] for r in seen(text)] == [(830_750, None, 400), (248_738, None, 4000), (None, None, 1200)]
    assert [r["towns"] for r in got["rows"]][2] == ["Elk Grove Village IL"] and len(got["aside"]) == 1


def test_numbers_without_a_name_are_said_out_loud():
    text = (
        "Address City State SF Amps\n6207 Cajon Blvd San Bernardino CA 92407 830,750 400\n1 Main St, Ontario, CA 91761"
    )
    assert [(r["amps"], r["unread"]) for r in roster.read(text)["rows"]] == [(None, "830,750 400"), (None, "")]


def test_a_name_before_its_number():
    lines = "Address: 6207 Cajon Blvd, San Bernardino, CA 92407\nSize (SF): 830,750\nAmps: 4,000\nVolts: 480"
    for text in lines, "6207 Cajon Blvd, San Bernardino, CA - Size: 830,750 SF - Amps: 4,000":
        (r,) = roster.read(text)["rows"]
        assert (r["sqft"], r["amps"], r["unread"]) == (830_750, 4000, "")


def test_land_is_not_the_building(engine):
    text = """99 Nowhere Rd, Ontario, CA - 100,000 SF building, 230,000 SF of land, 1,000 amps
    6207 Cajon Blvd, San Bernardino, CA - 830,750 SF building on 1,700,000 SF of land - 100,000 SF available - 4,000 amps"""
    assert [r[2:] for r in seen(text)] == [(100_000, None, 1000), (830_750, 100_000, 4000)]
    rows = {r["at"]: r for r in engine.roster(text, "robotics")["rows"]}
    assert (rows[1]["main"], rows[1]["space"], rows[1]["notes"]) == (4000, 100_000, [])


@pytest.mark.parametrize("mark", ["", "#", "  "])
def test_row_numbers_are_not_house_numbers(engine, mark):
    text = f"""{mark}1 6207 Cajon Blvd, San Bernardino, CA
    {mark}2 3800 E Philadelphia St, Ontario, CA
    {mark}3 1301 Morse Ave, Elk Grove Village, IL"""
    assert [r["how"] for r in engine.roster(text, "robotics")["rows"]] == ["address"] * 3
    assert roster.street("8080 5 Mile Rd, Detroit, MI") == "8080 5 Mile Rd"


def rows_of(*lines: str) -> list[tuple]:
    """The start of each row's street with its size and amps."""
    return [((r["street"] or "").split(",")[0], r["sqft"], r["amps"]) for r in roster.read("\n".join(lines))["rows"]]


def test_a_named_building_among_addresses_keeps_its_own_numbers():
    first, last = "3800 E Philadelphia St, Ontario, CA", "2500 N Plaza Dr, Visalia, CA"
    got = rows_of(first, "Gateway Center, Fontana, CA, 60,000 SF, 6,000 amps", last)
    assert got == [
        ("3800 E Philadelphia St", None, None),
        ("", 60000, 6000),
        ("2500 N Plaza Dr", None, None),
    ]
    got = rows_of(f"{first}, 249,700 SF", "Gateway Center, Fontana, CA, 6,000 amps", f"{last}, 632,234 SF")
    assert got == [
        ("3800 E Philadelphia St", 249700, None),
        ("", None, 6000),
        ("2500 N Plaza Dr", 632234, None),
    ]


@pytest.mark.parametrize("name", ["Gateway Building 3", "The Property at Fontana", "Slover Ave Industrial Building"])
def test_a_name_with_building_in_it_is_no_table_header(name):
    lines = [
        "3800 E Philadelphia St, Ontario, CA, 249,700 SF",
        f"{name}, Fontana, CA, 60,000 SF",
        "2500 N Plaza Dr, Visalia, CA, 632,234 SF",
        "400 Maple Street, Commerce, TX, 306,300 SF",
    ]
    assert [r[1] for r in rows_of(*lines)] == [249700, 60000, 632234, 306300]
    assert [r[1] for r in rows_of(lines[1], lines[0], *lines[2:])] == [60000, 249700, 632234, 306300]


@pytest.mark.parametrize(
    "lines",
    [
        # The rest of the address, a line about it, a name over it and a name under it all stay with the address
        (
            "4000 Airport Rd",
            "Memphis, TN, 200,000 SF, 2,000 amps",
            "5000 Main St",
            "Dallas, TX, 100,000 SF, 1,000 amps",
        ),
        (
            "4000 Airport Rd, Irving, TX",
            "200,000 SF, near Dallas, TX, 2,000 amps",
            "5000 Main St, Dallas, TX",
            "100,000 SF, 1,000 amps",
        ),
        (
            "4000 AIRPORT RD, MEMPHIS, TN",
            "200,000 SF AVAILABLE IN MAY, 2,000 AMPS",
            "5000 MAIN ST, DALLAS, TX",
            "100,000 SF, 1,000 AMPS",
        ),
        (
            "Airport Center, Memphis, TN, 200,000 SF, 2,000 amps",
            "4000 Airport Rd",
            "Gateway, Dallas, TX, 100,000 SF, 1,000 amps",
            "5000 Main St",
        ),
        (
            "4000 Airport Rd",
            "Airport Center, Memphis, TN, 200,000 SF, 2,000 amps",
            "5000 Main St",
            "Gateway, Dallas, TX, 100,000 SF, 1,000 amps",
        ),
    ],
)
def test_two_lines_about_one_building(lines):
    assert [r[1:] for r in rows_of(*lines)] == [(200000, 2000), (100000, 1000)]


def test_an_address_over_the_table_is_a_row_too():
    text = "3800 E Philadelphia St, Ontario, CA, 249,700 SF\nAddress,City,State,SF\n2500 N Plaza Dr,Visalia,CA,632234\n400 Maple St,Commerce,TX,306300"
    assert [(r["street"], r["sqft"]) for r in roster.read(text)["rows"]] == [
        ("3800 E Philadelphia St", 249700),
        ("2500 N Plaza Dr", 632234),
        ("400 Maple St", 306300),
    ]


def test_a_province_in_the_state_column_is_not_a_town_of_ours():
    head = "Address|City|State|SF"
    towns = lambda row: table(head, row, "2500 N Plaza Dr|Visalia|CA|632,234")["rows"][0]["towns"][0]
    assert abroad(towns("50 King St|Hamilton|ON|100,000")) and abroad(towns("50 King St|Hamilton|Ontario|100,000"))
    assert towns("3800 E Philadelphia St|Ontario|CA|249,700") == "Ontario CA"


def test_a_greeting_or_on_site_parking_loses_nothing(engine):
    text = "Hi,\n\nSee our Dallas, TX openings below:\n4441 Logistics Drive - 194,700 SF, on-site parking\n4747 Leston Avenue - 193,800 SF, hi-bay"
    found = engine.roster(text, "robotics")["rows"]
    assert len(found) == 2 and all(r["how"] in ("address", "street") and r["place"] == "Dallas, TX" for r in found)


def test_a_tenants_row_names_the_record_its_share_comes_from():
    row = {"share_of": None}
    says = lambda by, paper="": whose(
        row, {"known": False, "main": {"known": False, "amps": 4000}, "by": by, "paper": paper}
    )
    assert says("permit") == "Even share of the amps on a city permit"
    quoted = says("permit", " for 2,400 amps at 208 volts")
    assert quoted == "Even share of the amps on a city permit for 2,400 amps at 208 volts"
    assert says("size") == "Guessed from its size"


@pytest.mark.parametrize(
    "line",
    [
        "3534 Broadway",
        "4495 Dallas Ft Worth Turnpike",
        "1765 Cochrane Causeway",
        "13604 Interstate 35",
        "2701 W I H 20",
        "5247 Camino Ruiz",
        "42322 Avenida Alvarado",
        "150R Andover Street",
        "8201 Broadway Street",
        "1616 West Interstate 65 Service Road South",
        "201 Plaza Real, Boca Raton, FL",
    ],
)
def test_streets_without_a_usual_ending(line):
    assert roster.lead(line) == line.split(",")[0]


def test_a_street_no_rule_knows_is_read_with_the_town_under_it():
    lines = [
        "221 South Brooklyn",
        "Monroe, UT",
        "53,600 SF, 1,200 amps",
        "",
        "5350 C Ave NE",
        "Cedar Rapids, IA",
        "68,000 SF",
    ]
    assert rows_of(*lines) == [("221 South Brooklyn", 53600, 1200), ("5350 C Ave NE", 68000, None)]
    # and the year over a list stays a heading
    assert (
        len(
            rows_of(
                "2027 Availability", "Dallas, TX", "", "4441 Logistics Dr, 194,700 SF", "4747 Leston Ave, 193,800 SF"
            )
        )
        == 2
    )


def test_an_avenue_in_the_northeast_is_not_in_nebraska():
    lines = ["5350 C Ave NE", "Airport Logistics Park, Cedar Rapids, IA 52402, 121,500 SF, 3,000 amps"]
    assert rows_of(*lines, "", "4810 Fite Ct", "Building C, Stockton, CA, 117,400 SF, 2,000 amps") == [
        ("5350 C Ave NE", 121500, 3000),
        ("4810 Fite Ct", 117400, 2000),
    ]


@pytest.mark.parametrize(
    "head",
    [
        "ID\tAddress\tCity\tState\tSF\tAmps",
        "1\tAddress\tCity\tState\tSF\tAmps",
        "2026\tAddress\tCity\tState\tSF\tAmps",
        "OK\tAddress\tCity\tState\tSF\tAmps",
    ],
)
def test_a_name_that_looks_like_a_state_or_a_number(head):
    lines = ["7\t6207 Cajon Blvd\tSan Bernardino\tCA\t830,750\t4,000", "9\t42 Main St\tDallas\tTX\t248,738\t2,000"]
    assert rows_of(head, *lines) == [("6207 Cajon Blvd", 830750, 4000), ("42 Main St", 248738, 2000)]


def test_a_city_column_can_hold_the_whole_town():
    head, row = "Address\tCity\tSF\tAmps", "9201 Oakdale Ave\tChatsworth, CA 91311\t200,000\t2,000"
    found = roster.read(f"{head}\n{row}\n2500 N Plaza Dr\tVisalia, CA 93291\t632,234\t4,600")["rows"]
    assert [r["towns"][0] for r in found] == ["Chatsworth, CA 91311", "Visalia, CA 93291"]


@pytest.mark.parametrize(
    "said",
    [
        "For Lease - Memphis, TN - 200,000 SF, 2,000 amps",
        "Freestanding warehouse, Memphis, TN. 200,000 SF, 2,000 amps",
        "Miller Distribution Center | Memphis, TN | 200,000 SF | 2,000 amps",
        "Owner: Prologis, San Francisco, CA; 200,000 SF; 2,000 amps",
        "Sublease from Walmart, Bentonville, AR - 200,000 SF, 2,000 amps",
    ],
)
def test_the_line_under_a_bare_address_is_about_it(said):
    lines = ["4000 Airport Rd, Memphis, TN", said, "42 Main St, Dallas, TX", "100,000 SF, 1,000 amps"]
    assert rows_of(*lines) == [("4000 Airport Rd", 200000, 2000), ("42 Main St", 100000, 1000)]


def test_words_over_a_table_are_not_a_row():
    table = [
        "Address\tCity\tState\tSF",
        "6207 Cajon Blvd\tSan Bernardino\tCA\t830,750",
        "42 Main St\tDallas\tTX\t248,738",
    ]
    for said in (
        "2026 Industrial Availabilities, Inland Empire, CA, 100,000+ SF",
        "100 Largest Industrial Buildings, Dallas, TX - 100,000 SF and up",
        "2027 deliveries over 100,000 SF, Ontario, CA",
        "CBRE Industrial | 2100 McKinney Ave, Dallas, TX",
    ):
        assert len(rows_of(said, "", *table)) == 2, said
    # but an address with its size over one is
    assert rows_of("400 Maple Street, Commerce, TX, 306,300 SF", *table)[0] == ("400 Maple Street", 306300, None)


@pytest.mark.parametrize(
    "over", ["2024 Construction", "36 clear height", "2027 Availability", "12 Industrial Properties"]
)
def test_a_number_and_a_word_over_a_town_are_not_an_address(over):
    found = roster.read(
        f"{over}\nDallas, TX\nUpdated December 20\n4441 Logistics Dr, 194,700 SF\n42 Main St, 100,000 SF"
    )
    assert [r["street"] for r in found["rows"]] == ["4441 Logistics Dr", "42 Main St"]


def test_a_long_list_of_names_is_quick():
    lines = [f"Airport Center {i}, Memphis, TN, {200 + i},000 SF, 2,000 amps" for i in range(400)]
    began = time.perf_counter()
    assert len(roster.read("\n".join(lines))["rows"]) == 200 and time.perf_counter() - began < 5  # the most it takes


# ---------- what fresh eyes found ----------

TWO = [("6207 Cajon Blvd", 830750, 4000), ("42 Main St", 100000, 1000)]


@pytest.mark.parametrize(
    "head",
    [
        "ID\tProperty\tSq Ft\tPower",
        "ID\tBuilding\tRBA\tElectrical",
        "ID\tStreet\tBldg SF\tAmps",
        "ID\tProperty Address & City\tBuilding SF (approx)\tMain Power (Amps)",
    ],
)
def test_a_column_called_id_is_not_idaho(head):
    assert rows_of(head, "1\t6207 Cajon Blvd\t830,750\t4,000", "2\t42 Main St\t100,000\t1,000") == TWO


@pytest.mark.parametrize(
    "said",
    [
        "2026 Site Survey, Dallas, TX\n100,000+ SF",
        "12 Warehouses, Dallas, TX, 100,000 SF and up",
        "2323 Victory Ave, Dallas, TX\nNeeds 200,000 SF",
        "4550 Industrial Pkwy is the best one, 250,000 SF.",
        "9000 Harry Hines Blvd (180,000 SF) is sold, the rest are open",
        "42 Main St, Dallas, TX, 100,000 SF",
    ],
)
def test_a_title_over_a_table_is_not_a_building(said):
    table = ["Address\tCity\tState\tSF\tAmps", "6207 Cajon Blvd\tDallas\tTX\t830,750\t4,000"]
    assert rows_of(said, "", *table, "42 Main St\tDallas\tTX\t100,000\t1,000") == TWO


@pytest.mark.parametrize("zip", ["", " 33132"])
def test_a_column_of_whole_addresses_is_not_the_town(zip):
    name = "Address, City, State, Zip" if zip else "Address, City, State"
    found = roster.read(f"{name}\tSF\tAmps\n1230 NE 5th Ave, Miami, FL{zip}\t120,000\t2,000")["rows"]
    assert [(r["street"], r["towns"][0]) for r in found] == [("1230 NE 5th Ave", f"Miami, FL{zip}")]


def test_a_town_beside_its_street_joins_its_state():
    found = roster.read("Address & City\tState\tSF\tAmps\n42 Main St, Dallas\tTX\t100,000\t1,000")["rows"]
    assert found[0]["towns"] == ["Dallas TX"]


def test_a_row_over_the_names_of_the_columns_keeps_its_cells():
    first = "1200 Commerce Dr\tDallas\tTX\t2,000\t120,000 SF"
    head, row = "Address\tCity\tState\tAmps\tSF", "880 Logistics Way\tMemphis\tTN\t1,600\t96,500"
    assert rows_of(first, head, row) == [("1200 Commerce Dr", 120000, None), ("880 Logistics Way", 96500, 1600)]


@pytest.mark.parametrize(
    "note",
    [
        "Requirement: 100,000 SF, 2,000 amps",
        "Note: 100,000 SF minimum, 2,000 amps preferred",
        "Buildings total 930,750 SF, 5,000 amps",
        "Note: sizes are approximate, power not verified",
    ],
)
def test_a_note_under_a_table_is_kept_aside(note):
    table = 'Address,City,SF,Amps\n6207 Cajon Blvd,Dallas,"830,750","4,000"\n42 Main St,Dallas,"100,000","1,000"'
    found = roster.read(f"{table}\n{note}")
    assert [(r["street"], r["sqft"], r["amps"]) for r in found["rows"]] == TWO and len(found["aside"]) == 1


def test_a_name_and_a_number_between_tabs():
    lines = ["Lot Size\t357,192 SF", "Building Size\t120,000 SF", "Amps\t2,000"]
    assert rows_of("1200 Commerce Dr, Dallas, TX", *lines) == [("1200 Commerce Dr", 120000, 2000)]


def test_a_table_in_markdown():
    lines = ["| Address | SF | Amps |", "|---|:---:|---|", "| 6207 Cajon Blvd | 830,750 | 4,000 |"]
    found = roster.read("\n".join([*lines, "| 42 Main St | 100,000 | 1,000 |"]))
    assert [(r["street"], r["sqft"], r["amps"]) for r in found["rows"]] == TWO and not found["aside"]


@pytest.mark.parametrize("between", [[], ["Fenced yard"], ["Lot size: 12 acres"]])
def test_a_name_with_the_size_over_each_address(between):
    lines = [["Gateway Center - 830,750 SF", *between, "6207 Cajon Blvd, Dallas, TX", "4,000 amps"]]
    lines += [["Miller Center - 100,000 SF", *between, "42 Main St, Dallas, TX", "1,000 amps"]]
    assert rows_of(*lines[0], *lines[1]) == TWO


@pytest.mark.parametrize(
    "said",
    [
        "10 minutes to Juarez, Mexico",
        "3 miles from Highway 60",
        "Backup generator on site",
        "2005 construction",
        "Near Fort Worth, TX",
        "ZONED M-1 OR M-2",
        "AVAILABLE IN 60 DAYS OK",
    ],
)
def test_a_plain_remark_changes_nothing(said):
    lines = ["6207 Cajon Blvd, Dallas, TX", "830,750 SF, 4,000 amps", said, "42 Main St, Dallas, TX"]
    assert rows_of(*lines, "100,000 Square Feet, 1,000 amps") == TWO


def test_a_house_number_can_look_like_a_year():
    assert roster.street("2031 Warehouse Road, Normal, IL") == "2031 Warehouse Road"
    assert not roster.street("2005 construction, Normal, IL")


def test_the_brokers_own_office_on_broadway():
    lines = ["42 Main St, Dallas, TX", "100,000 SF, 1,000 amps", "", "John Smith", "ABC Realty"]
    assert rows_of(*lines, "1290 Broadway", "Denver, CO 80203") == [("42 Main St", 100000, 1000)]


ONTARIO, SAN_BERNARDINO = ("3800 E Philadelphia St", 248738, 2000), ("6207 Cajon Blvd", 830750, 4000)
SAID = [
    "3800 E Philadelphia St, Ontario, CA - 248,738 SF - 2,000 amps",
    "6207 Cajon Blvd, San Bernardino, CA - 830,750 SF - 4,000 amps",
]


@pytest.mark.parametrize(
    "after",
    [
        ["Total: 1,079,488 SF"],
        ["", "Total: 1,079,488 SF / 6,000 amps"],
        ["1,079,488 SF total"],
        ["Combined: 6,000 amps"],
        ["", "Requirement is 100,000 SF and 1,500 amps."],
        ["Our client needs 100,000 SF and 1,500 amps by June."],
        ["", "Let me know which ones to tour.", "Thanks, Jane", "(909) 555-0142", "100 Main St, Ontario, CA 5,000 SF"],
        ["", "This email is confidential and may be privileged. 100 Main St, Ontario, CA 91761, 5,000 SF"],
    ],
)
def test_a_total_a_wish_or_a_sign_off_is_no_building(after):
    assert rows_of(*SAID, *after) == [ONTARIO, SAN_BERNARDINO]


def test_a_buildings_own_total_is_still_its_size():
    lines = ["3800 E Philadelphia St, Ontario, CA", "Warehouse: 230,738 SF", "Office: 18,000 SF", "Total: 248,738 SF"]
    assert rows_of(*lines, "2,000 amps", "", SAID[1]) == [ONTARIO, SAN_BERNARDINO]


def test_best_option_does_not_end_the_list():
    assert rows_of(SAID[0], "Best option", SAID[1]) == [ONTARIO, SAN_BERNARDINO]


@pytest.mark.parametrize("mark", ["\t", "|", ";"])
def test_a_sheet_with_a_building_in_every_column(mark):
    """Brokers set two or three buildings side by side, so the labels run down the side instead of along the top."""
    rows = [
        ["", "Option 1", "Option 2"],
        ["Address", "3800 E Philadelphia St, Ontario, CA", "6207 Cajon Blvd, San Bernardino, CA"],
        ["Building SF", "248,738", "830,750"],
        ["Power", "2,000 amps", "4,000 amps"],
    ]
    assert rows_of(*(mark.join(r) for r in rows)) == [ONTARIO, SAN_BERNARDINO]
    assert rows_of(*(mark.join(r) for r in rows[1:])) == [ONTARIO, SAN_BERNARDINO]


@pytest.mark.parametrize("mark", ["\t", ","])
def test_a_table_keeps_a_row_that_opens_with_a_label(mark):
    """ "Building 2" and "800 amps" once made a whole row look like a note about the one above it."""
    rows = [
        ["Property", "Address", "City", "State", "Building SF", "Amps"],
        ["Building 1", "6207 Cajon Blvd", "San Bernardino", "CA", "830750", "4000 amps"],
        ["Building 2", "10202 Miller Road", "Dallas", "TX", "119800", "800 amps"],
        ["Building 3", "4000 Airport Rd", "Memphis", "TN", "211000", "600A"],
    ]
    want = [SAN_BERNARDINO, ("10202 Miller Road", 119800, 800), ("4000 Airport Rd", 211000, 600)]
    assert rows_of(*(mark.join(r) for r in rows)) == want


def test_the_amps_a_client_requires_are_not_the_buildings():
    rows = [
        ["Address", "City", "State", "SF", "Required Amps", "Existing Amps"],
        ["3800 E Philadelphia St", "Ontario", "CA", "248,738", "5,000", "2,000"],
        ["6207 Cajon Blvd", "San Bernardino", "CA", "830,750", "5,000", "4,000"],
    ]
    assert rows_of(*("\t".join(r) for r in rows)) == [ONTARIO, SAN_BERNARDINO]


# ---------- buildings that go by a name ----------

NAMED = ["Building on Kennedy Road, Forest Park, GA", "Victory Packaging, Austell, GA"]
PLAIN = [
    "3710 Atlanta Industrial Parkway NW, Suite 200, Atlanta, GA, 150,000 SF",
    "3370 Panthersville Road, Decatur, GA",
]


@pytest.mark.parametrize("gap", ["\n", "\n\n"])
def test_a_line_can_name_its_building(engine, gap):
    """The app calls a third of the buildings by a name or a street, so a list copied out of it is full of those."""
    text = gap.join([PLAIN[0], f"{NAMED[0]}, 322,300 SF", NAMED[1], PLAIN[1]])
    assert not roster.is_one(text)
    rows = sorted(engine.roster(text, "robotics")["rows"], key=lambda r: r["at"])
    assert [r["how"] for r in rows] == ["address"] * 4
    assert [r["name"] for r in rows[1:3]] == ["Building on Kennedy Road", "Victory Packaging"]
    assert rows[1]["building"]["sqft"] == 322_300 and rows[1]["street"] == "Building on Kennedy Road"


def test_names_alone_are_a_list_too(engine):
    text = "\n".join(NAMED)
    assert not roster.is_one(text) and not roster.is_one(
        f"{NAMED[0]}\nBuilding on Zip Industrial Boulevard, Atlanta, GA"
    )
    found, lost = engine.roster(text, "robotics")["rows"]
    assert found["name"] == "Victory Packaging"
    assert lost["how"] == "lost" and "Add a size" in lost["notes"][0]  # that road has more than one


def test_a_table_can_name_its_buildings(engine):
    rows = [
        "Property\tCity\tState\tSF",
        "Victory Packaging\tAustell\tGA\t",
        "Building on Kennedy Road\tForest Park\tGA\t322,300",
    ]
    got = engine.roster("\n".join(rows), "robotics")["rows"]
    assert {r["name"] for r in got if r["how"] == "address"} == {"Victory Packaging", "Building on Kennedy Road"}


@pytest.mark.parametrize("step", [0, 1])
def test_a_name_beside_every_address_is_about_it(step):
    pairs = [
        ("Gateway Center, Fontana, CA", "14970 Jurupa Ave, Fontana, CA"),
        ("Harbor Center, Carson, CA", "2000 E Carson St"),
    ]
    lines = [line for pair in pairs for line in (pair[::-1] if step else pair)]
    assert [r[0] for r in rows_of(*lines)] == ["14970 Jurupa Ave", "2000 E Carson St"]


def test_an_address_with_two_landlords_says_so(engine):
    """Their buildings share one address, and a letter to the wrong one of them is worse than none."""
    one = lambda line: engine.roster(line, "robotics")["rows"][0]
    either, big = one("4810 Eisenhauer Road, San Antonio, TX"), one("4810 Eisenhauer Road, San Antonio, TX, 198,900 SF")
    assert either["how"] == "street" and "different owners" in either["notes"][0]
    assert big["how"] == "address" and not big["notes"]


# ---------- for a client who needs so many square feet ----------


def test_a_list_can_be_asked_for_the_size_a_client_needs(engine):
    """Every bigger building is asked for a part of it, with an even share of its amps, and one that is too small for
    the client goes to the bottom however good its power is."""
    lines = [
        "6207 Cajon Blvd, San Bernardino, CA, 830,750 SF, 4,000 amps",
        "3800 E Philadelphia St, Ontario, CA, 248,738 SF",
        "3370 Panthersville Road, Decatur, GA, Suite B, 60,000 SF, 5,000 amps",
    ]
    big, plain, small = engine.roster("\n".join(lines), "robotics", need=150_000)["rows"]
    if big["at"]:
        big, plain = plain, big
    assert big["space"] == plain["space"] == 150_000 and big["main"] == 4000 and not big["amps"]
    assert big["service"]["amps"] == pytest.approx(4000 * 150_000 / big["building"]["sqft"], rel=0.02)
    assert small["small"] and small["space"] == 60_000 and "Too small for the 150,000" in small["notes"][0]
    assert not any(r["small"] for r in engine.roster("\n".join(lines), "robotics")["rows"])


def test_a_client_takes_a_part_of_a_space_too(engine):
    line = "3370 Panthersville Road, Decatur, GA, Suite B, 200,000 SF, 2,000 amps"
    [row] = engine.roster(line, "robotics", need=100_000)["rows"]
    assert (row["space"], row["amps"], row["share_of"]) == (100_000, 1000, 2000)


# ---------- buildings that go by a name ----------


@pytest.mark.parametrize(
    "line",
    [
        "Victory Packaging, Austell, GA, 334,300 SF",
        "- Victory Packaging - Austell, GA 30168 - 334,300 SF",
        "Victory Packaging – Austell, Georgia – 334,300 SF",
        "Victory Packaging (Austell, GA) 334,300 SF",
        "Victory Packaging\nAustell, GA\n334,300 SF\n",
    ],
)
def test_a_name_is_read_however_its_town_is_written(engine, line):
    """And its size stays its own, instead of going to the building over it."""
    text = f"11333 Pagemill Road, Dallas, TX, 106,000 SF\n\n{line}\n2621 Research Dr, Corona, CA, 163,900 SF"
    rows = sorted(engine.roster(text, "robotics")["rows"], key=lambda r: r["at"])
    assert [(r["name"], r["building"]["sqft"], r["how"]) for r in rows][:2] == [
        ("11333 Pagemill Road", 106_000, "address"),
        ("Victory Packaging", 334_300, "address"),
    ]
    assert len(rows) == 3 and not any("Your list says" in n for r in rows for n in r["notes"])


@pytest.mark.parametrize(
    "line, name",
    [
        ("Niagara Bottling, Pleasant Prairie, WI, 618,800 SF", "Niagara Bottling"),
        ("Old Mill Research Center, Salem, OR, 90,000 SF", "Old Mill Research Center"),
        ("Prologis, Inc., Jenkinsburg, GA, 900,000 SF", "Prologis, Inc."),
        ("3M, Cottage Grove, MN, 200,000 SF", "3M"),
        ("4imprint, Oshkosh, WI, 200,000 SF", "4imprint"),
        ("Amazon Delivery Station - Tampa, FL - 120,000 SF", "Amazon Delivery Station"),
        ("Sublease from Walmart, Bentonville, AR", ""),
        ("Available space, Dallas, TX, 90,000 SF", ""),
        ("Industrial Portfolio - Memphis, TN - 900,000 SF", ""),
        ("Power by MLGW, Memphis, TN", ""),
        ("Submarket: Airport, Memphis, TN", ""),
        ("Power Systems, Memphis, TN, 90,000 SF", "Power Systems"),
        ("90,000 SF, Dallas, TX", ""),
    ],
)
def test_what_is_a_name(line, name):
    assert roster.its_name(line) == name


def test_a_name_beside_an_address_is_about_that_one(engine):
    """Also when another address in the same list has no name over it."""
    text = """Jessup Trade Center, Jessup, MD, 88,700 SF, 3,000 amps
7775 Chesapeake Bay Court, Jessup, MD

Pagemill Industrial, Dallas, TX, 106,000 SF, 2,000 amps
11333 Pagemill Road, Dallas, TX

2621 Research Dr, Corona, CA, 163,900 SF, 2,000 amps"""
    rows = sorted(engine.roster(text, "robotics")["rows"], key=lambda r: r["at"])
    assert [(r["name"], r["amps"]) for r in rows] == [
        ("7775 Chesapeake Bay Court", 3000),
        ("11333 Pagemill Road", 2000),
        ("2621 Research Dr", 2000),
    ]


def test_names_under_a_town(engine):
    text = "Forest Park, GA\nBuilding on Kennedy Road, 322,300 SF\n5100 Kennedy Road, 100,000 SF"
    rows = sorted(engine.roster(text, "robotics")["rows"], key=lambda r: r["at"])
    assert [r["name"] for r in rows] == ["Building on Kennedy Road", "5100 Kennedy Road"]
    assert rows[0]["how"] == "address" and rows[0]["building"]["sqft"] == 322_300


def test_it_says_why_a_size_cannot_tell(engine):
    why = lambda line: engine.roster(line, "robotics")["rows"][0]["notes"][0]
    line = "Building on Kennedy Road, Forest Park, GA"
    assert why(line).endswith("Add a size to the line to tell which one it is.")
    assert why(f"{line}, 250,000 SF").endswith("from 81,600 to 322,300 sq ft, but none is close to 250,000.")
    assert "Add a size" not in why("Building on West Post Road, Las Vegas, NV, 70,500 SF")


# ---------- what a space is called ----------


@pytest.mark.parametrize(
    "text, name",
    [
        ("Suites 100 & 110", "Suites 100 & 110"),
        ("Suites 100, 200 and 300, 44,000 SF", "Suites 100, 200 and 300"),
        ("Units A, B, C Available", "Units A, B, C"),
        ("Suite 4 and 25 docks", "Suite 4"),
        ("Suites 100, 44,000 SF", "Suites 100"),
        ("Suite 100, 250 N Main St", "Suite 100"),
        ("Buildings 1 and 2, 100 Main St", "Buildings 1 and 2"),
        ("Suite 200 - 400 amps", "Suite 200"),
    ],
)
def test_every_suite_that_is_named(text, name):
    assert roster.suite(text) == name


def test_a_space_keeps_its_whole_name():
    assert roster.space_name("North half of the building") == "North half of the building"
    assert roster.space_name("Second floor, west side ") == "Second floor, west side"
    assert roster.space_name("200") == "Suite 200"
    assert roster.space_name("Suite 9, which the owner would like to keep for its own trucks until May") == "Suite 9"
    assert roster.space_name("The part that the owner would like to keep for its own trucks until May") == ""
