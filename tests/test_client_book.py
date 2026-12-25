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
        ("Fontana, CA 120,000 SF 2000 amps - the owner Acorn wants out by March", "Building without an address"),
        ("Miller Center, Memphis, TN, 200,000 SF, 2,000 amps", "Miller Center"),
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
    want = [f"{street}, Rear half", f"{street}, Suite 200", "Building without an address"]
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
