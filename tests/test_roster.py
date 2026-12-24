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
    assert (row["street"], row["town"]) == ("1300 S Campus Ave", "Ontario CA")
    assert (row["space"], row["sqft"], row["amps"], row["volts"]) == (50_000, 200_000, 2000, 480)
    assert len(got["head"]) == len(row["cells"]) == 9


def test_words_above_a_table_and_other_marks_between_cells():
    text = 'Inland Empire, December\n\nAddress,Size (SF),Power (kVA)\n"1300 S Campus Ave, Ontario, CA 91761","200,000",1500\n'
    row = roster.read(text)["rows"][0]
    assert row["town"].startswith("Ontario, CA") and row["sqft"] == 200_000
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
    assert roster.from_sheet(file.getvalue()) == "Address\tCity\t\t7\n1 Main St\t\t\t200000\n"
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
            "\t3800 E Philadelphia St\tOntario\tCA\t50,000\t248,738\t\t2,000\t480",
            "\t2500 N Plaza Drive\tVisalia\tCA\t\t632,234\t\t\t",
        ]
    )
    rows = {r["at"]: r for r in engine.roster(text, "cells")["rows"]}
    assert (rows[0]["amps"], rows[0]["space"]) == (400, 50_000)
    assert (rows[1]["amps"], rows[1]["main"]) == (None, 2000)  # that much is the whole building's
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
    assert [r[:5] for r in rows] == mine
    ranks = [int(r[5]) for r in rows[1:]]
    assert sorted(ranks) == list(range(1, len(mine)))
    shares = [int(r[6].strip("%")) for r in sorted(rows[1:], key=lambda r: int(r[5]))]
    assert shares == sorted(shares, reverse=True)
