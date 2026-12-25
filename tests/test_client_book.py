"""What a client's book may say about a building, and what it has to say."""

import pytest

from poprocks.placing import state_in

TABLE = "Address\tCity\tState\tSF\tSpace\tPower\n"


def shown(engine, text: str) -> list[str]:
    rows = engine.roster(text, "robotics")["rows"]
    return [r.get("shown") for r in sorted(rows, key=lambda r: r["at"])]


@pytest.mark.parametrize(
    "line,name",
    [
        ("Fontana, CA 120,000 SF 2000 amps - the owner Acorn wants out by March", "Building in Fontana, CA"),
        ("Miller Center, Memphis, TN, 200,000 SF, 2,000 amps", "Building in Memphis, TN"),
        ("3800 E Philadelphia St, Suite B, Ontario, CA, 80,000 SF, call Doe first", "3800 E Philadelphia St, Suite B"),
    ],
)
def test_nothing_somebody_wrote_around_a_building_gets_to_a_client(engine, line, name):
    assert shown(engine, line) == [name]


def test_nor_what_stands_in_the_cells_of_a_table(engine):
    rows = [
        "3800 E Philadelphia St\tOntario\tCA\t248,738\tRear half, landlord Doe will split\t2000 amps",
        "3800 E Philadelphia St\tOntario\tCA\t248,738\t200\t",
        "Doe's building off Slover, they will take less\tFontana\tCA\t120,000\t\t2000 amps",
    ]
    street = "3800 E Philadelphia St"
    want = [f"{street}, Rear half", f"{street}, Suite 200", "Building in Fontana, CA"]
    assert shown(engine, TABLE + "\n".join(rows)) == want


def test_the_size_in_the_list_is_told_when_the_roof_has_another(engine):
    rows = engine.roster(
        "4400 Patterson Ave, Perris, CA, 320,000 SF\n3800 E Philadelphia St, Ontario, CA, 248,738 SF", "food"
    )
    listed = {r["street"]: (r["listed"], r["building"]["sqft"]) for r in rows["rows"]}
    assert listed["4400 Patterson Ave"] == (320_000, 257_900)
    assert listed["3800 E Philadelphia St"][0] is None  # a rounding apart


def test_a_dc_is_a_distribution_center_and_not_a_state(engine):
    row = engine.roster("Nestle DC, Allentown, PA, 1,060,900 SF", "warehouse")["rows"][0]
    assert (row["how"], row["place"]) == ("address", "Allentown, PA")
    assert state_in("Home Depot DC, McDonough, GA")[0] == "GA"
    assert state_in("Washington DC 20018")[0] == state_in("Washington, DC 20018")[0] == "DC"


@pytest.mark.parametrize(
    "after",
    [
        "call Doe's cell #909-555-0100",
        "lockbox #4412",
        "gate code # 7781",
        "MLS #IG23112233",
        "APN #0113-221-14",
        "offer #3 rejected",
        "our #2 choice for Acme",
        "building 10 years old",
        "building 100% leased",
        "unit 3 months behind on rent",
    ],
)
def test_a_number_that_is_no_suite_stays_out(engine, after):
    assert shown(engine, f"3800 E Philadelphia St, Ontario, CA, 248,738 SF, 2000 amps, {after}") == [
        "3800 E Philadelphia St"
    ]


SUITES = {
    "200": "Suite 200",
    "B": "Suite B",
    "WH-1": "Suite WH-1",
    "Building 2, Suite 100": "Building 2, Suite 100",
    "100, 110": "Suites 100, 110",
    "1 thru 4": "Suites 1 thru 4",
    "2nd Floor": "2nd Floor",
    "The north end": "north end",
    "Suite 200 - Doe's old space": "Suite 200",
    **dict.fromkeys(["N/A", "TBD", "-", "The", "Doe", "Unit B-Doe", "The owner Doe will split", "2 months free"], ""),
    **dict.fromkeys(["#909-555-0100", "call 555-0100", "30 day notice", "A mess", "#ask Doe", "60,000 SF"], ""),
}


def test_a_cell_only_tells_a_client_which_part_it_is(engine):
    street = "3800 E Philadelphia St"
    rows = [f"{street}\tOntario\tCA\t248,738\t{cell}\t2000 amps" for cell in SUITES]
    want = [f"{street}, {part}".removesuffix(", ").lower() for part in SUITES.values()]
    assert [s.lower() for s in shown(engine, TABLE + "\n".join(rows))] == want


@pytest.mark.parametrize(
    "typed,name",
    [
        ("13032 Slover owner in court", "Building in Fontana, CA"),
        ("4500 Cajon foreclosure", "Building in Fontana, CA"),
        ("Doe Holdings Warehouse", "Building in Fontana, CA"),
        ("Avoid this plant", "Building in Fontana, CA"),
        ("90210 Slover Ave", "90210 Slover Ave"),
    ],
)
def test_off_the_map_only_a_real_street_is_named(engine, typed, name):
    assert shown(engine, f"{TABLE}{typed}\tFontana\tCA\t120,000\t\t2000 amps") == [name]


def test_a_street_with_saint_in_it_is_whole(engine):
    lines = ["7550 St Patrick Wy, Dublin, CA, 53,700 SF", "11162 Old St Charles Road\tSaint Ann\tMO\t57,500\t\t"]
    assert shown(engine, TABLE + lines[1]) == ["11162 Old St Charles Road"]
    assert "Doe" not in str(shown(engine, lines[0]))


def test_a_building_known_by_its_owner_goes_by_its_town(engine):
    row = {"address": "", "name": "Acorn LLC", "city": "Hebron", "state": "OH"}
    owner = {"name": "Acorn, LLC", "known": ""}
    assert engine._for_client("Acorn LLC", "", row, owner) == "Building in Hebron, OH"
    assert (
        engine._for_client("Shawnee Warehouse", "", {**row, "name": "Shawnee Warehouse"}, owner) == "Shawnee Warehouse"
    )
    assert engine._for_client("WinnDixie [CLOSED]", "Suite 2", row, None) == "WinnDixie, Suite 2"
