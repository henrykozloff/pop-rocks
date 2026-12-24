import csv
import io
import zipfile
from pathlib import Path

import numpy as np
import pytest

from poprocks import comps, listing, roster
from poprocks.api import roster_csv
from poprocks.placing import core, halves

REAL = list(csv.DictReader(open(Path(__file__).parents[1] / "data" / "truth" / "services.csv")))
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


def test_real_listings_all_get_an_answer(engine):
    got = engine.roster(as_list(REAL), "robotics")["rows"]
    how = [r["how"] for r in got]
    assert len(got) == len(REAL) and how.count("lost") == 0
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
    text = "Address\tCity\tState\tSF\n1 Nowhere Lane\tOntario\tCA\t\n2 Nowhere Lane\tOntario\tCA\t12,000\n3 Nowhere Lane\t\t\t90,000"
    got = engine.roster(text, "robotics")["rows"]
    assert [r["how"] for r in got] == ["lost"] * 3
    assert "how big" in got[0]["notes"][0] and "50,000" in got[1]["notes"][0] and "town" in got[2]["notes"][0]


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
        ("Amps|kVA", "|3000", 4510),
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
    text = f"{above}\nAddress\tCity\t{wide}\tAmps\n1 Main St\tOntario\t{'\t' * 60}2,000"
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
    "row, place",
    [
        ("100 Passaic Ave\tFairfield\tNJ\t07004\t", "Fairfield, NJ"),  # Kearny has one too
        ("30 Commerce Way\tTewksbury\tMA\t01876\t59,484", "Tewksbury, MA"),  # and Woburn
        ("4400 North Sam Houston Pkwy W\tHouston\tTX\t77086\t95,000", "Houston, TX"),
        ("12540 Taylor Road\tHouston\tTX\t\t55,600", "Houston, TX"),  # 20 miles from downtown
        ("6207 Cajon Raod\tSan Bernardino\tCA\t\t830,750", "San Bernardino, CA"),
    ],
)
def test_the_right_one_of_two(engine, row, place):
    (r,) = engine.roster("Address\tCity\tState\tZip\tBuilding SF\n" + row, "robotics")["rows"]
    assert (r["how"], r["place"]) == ("address", place) and r["name"].split()[0] == row.split()[0]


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
