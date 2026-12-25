"""Whole pages the way brokers paste them: features with a number and a street in them, suites with their own size and
power, email chains, and tables that lost their columns. Each kind once gave a wrong answer."""

import pytest

from poprocks import listing, roster

AT = "5315 W 74th St\nIndianapolis, IN 46268\n"
BUILDING, SPACE = 291_300, 60_000


def said(text: str) -> tuple:
    told = listing.read(roster.tidy(text))
    return told["sqft"], told["space"], told["amps"], told["own"]


@pytest.mark.parametrize(
    "feature",
    [
        "1 Drive Bay",
        "2 Drive Bays",
        "3 curb cuts on 74th Street",
        "2 Access Points on Georgetown Road",
        "2 entrances off 74th Street",
        "2 exits on Highway 421",
        "6 Bridge Cranes in Place",
        "5 tenants in place",
        "2 truck court entrances",
        "4 lane road frontage",
        "3 street access points",
        "2 points of ingress on 74th Street",
        "Traffic count 24,000 VPD on Michigan Road",
        "1 mile from Interstate 465",
        "1 rail spur along Georgetown Road",
    ],
)
def test_a_feature_is_never_a_second_building(feature):
    for text in (
        f"{AT}291,300 SF\n{feature}\n18 dock doors\n3,000 amps 480V",
        f"{AT}291,300 SF Industrial Building\n3,000 amps 480V\n{feature}\n18 Loading Docks",
    ):
        assert roster.is_one(text) and said(text) == (BUILDING, None, 3000, None)
        assert listing.read(text)["streets"][0] == "5315 W 74th St"


@pytest.mark.parametrize(
    "street",
    ["12601 Farm To Market 1472", "17300 Glades Cut Off Rd", "45 Bridge Street", "12 Access Road", "100 Parkway"],
)
def test_a_street_named_like_a_feature_is_still_one(street):
    assert roster.is_street(street)


@pytest.mark.parametrize(
    "label",
    [
        "SF Available: {}",
        "SQFT AVAILABLE: {}",
        "Sq. Ft. Available: {}",
        "SF for Lease: {}",
        "SF Available\t{}",
        "SF Available\n{}",
        "Available Square Feet: {}",
    ],
)
def test_what_is_available_is_read_and_a_zip_code_never_is(label):
    whole = f"{AT}{label.format('291,300')}\nPower: 3,000 amps 480V"
    part = f"{AT}{label.format('60,000')}\nBuilding SF: 291,300\nPower: 3,000 amps 480V"
    assert said(whole) == (BUILDING, None, 3000, None) and said(part) == (BUILDING, SPACE, 3000, None)


@pytest.mark.parametrize(
    "suite",
    [
        "Suite A | 60,000 SF | 1,200A 480V | $5.95 NNN",
        "Suite A, 60,000 SF, 1,200A 480V, $5.95 NNN",
        "Suite A\t60,000 SF\t1,200A 480V\t$5.95 NNN",
        "SUITE A\nSize: 60,000 SF\nPower: 1,200 amps 480V",
        "SUITE 100\n• 60,000 SF\n• 1,200 amps\n\nPROPERTY\n• 32' clear",
        "Unit 100 | Industrial | Direct | 60,000 SF | 1,200 amps",
    ],
)
def test_a_suite_keeps_its_size_and_its_amps(suite):
    assert said(f"{AT}Building: 291,300 SF\n{suite}") == (BUILDING, SPACE, 1200, 1200)


@pytest.mark.parametrize(
    "power, amps, own",
    [
        ("Dedicated 600 amp electrical service", 600, 600),
        ("600 amps, 277/480V, separately metered", 600, 600),
        ("Tenant power: 600 amps", 600, 600),
        ("600 amps serving the available space", 600, 600),
        ("800 amps, 277/480V, 3-phase dedicated to the space", 800, 800),
        ("Space Features\n400 amps 480V", 400, 400),
        ("2,000 amps (building), 400 amps (suite)", 2000, 400),
        ("Power: 2,000 amps", 2000, None),  # nobody said it is the space's
        ("PROPERTY FACTS\nPower: 2,000 amps", 2000, None),
    ],
)
def test_whose_amps_they_are(power, amps, own):
    assert said(f"{AT}Building: 291,300 SF\nAvailable: 60,000 SF\n{power}") == (BUILDING, SPACE, amps, own)


@pytest.mark.parametrize(
    "power, amps",
    [
        ("1,200 amps, capable of 4,000 amps", 1200),
        ("1,200 amps with infrastructure for 4,000 amps", 1200),
        ("1,200 amps. Transformer pad in place for 4,000 amps", 1200),
        ("1,200 amps (max 4,000 amps)", 1200),
        ("1,200 amps, 4,000 amps approved", 1200),
        ("1,200 amps. LL has applied for 4,000 amps", 1200),
        ("1,200 amps, will-serve letter for 4,000A", 1200),
        ("1,600 amps, not 3,000 amps", 1600),
        ("Designed for heavy manufacturing with 4,000 amps", 4000),
        ("Engineered for 4,000 amps", 4000),  # with nothing smaller beside it, that is what there is
        ("2,000 amps, (8) 400A disconnects", 2000),  # which the 2,000 feed
        ("2,000 amps with (6) 400 amp panels", 2000),
        ("(2) 2,000 amp panels", 4000),
        ("Amps 2,000 Volts 480", 2000),
        ("Power (Amps) 2,000", 2000),
        ("AMPS 2000 VOLTS 480 PHASE 3", 2000),
    ],
)
def test_the_amps_that_are_there_today(power, amps):
    assert said(f"{AT}291,300 SF\n{power}")[2] == amps


FLYER = "5375 Kraft Ave SE, Grand Rapids, MI\n119,200 SF, 3,000 amps"


def test_the_newest_message_of_an_email_has_the_last_word():
    told = listing.read(f"The electrician says it is 1,200 amps, not the 3,000 on the flyer.\n\nFrom: Marcy\n{FLYER}")
    assert (told["amps"], told["also"], told["sqft"]) == (1200, [3000], 119_200)
    quoted = "\n".join(f"> {line}" for line in FLYER.splitlines())
    assert listing.read(f"Does this one work?\n\nOn Tue, Dec 1, 2026 Marcy wrote:\n{quoted}")["amps"] == 3000


def test_the_other_amounts_are_offered(engine):
    """Whatever the rules decide, a reader sees the rest and can take it with one click."""
    got = engine.read(f"{AT}291,300 SF\n1,200 amps, upgradable to 3,000 or 4,000 amps")
    assert (got["amps"], got["also"]) == (1200, [4000]) and "1,200 amps" in got["quote"]


@pytest.mark.parametrize(
    "text",
    [
        "550 Broadway, Lawrence, MA 01841\n483,900 SF\n5,000 amps",
        "550 Broadway\nLawrence, MA 01841\n483,900 SF\n5,000 amps",
        "±483,900 SF ON ±5.6 ACRES\n550 Broadway, Lawrence, MA 01841\n5,000 amps",
    ],
)
def test_a_street_without_a_street_in_its_name_is_found(engine, text):
    got = engine.read(text)
    assert got["by"] == "address" and got["buildings"][0]["label"] == "550 Broadway, Lawrence, MA"


def test_the_acres_over_an_address_are_not_its_number():
    text = "±82,500 SF INDUSTRIAL BUILDING ON ±5.6 ACRES\n1333 Northwestern Avenue, Gurnee, IL 60031\n2,000 amps"
    assert listing.read(text)["streets"] == ["1333 Northwestern Avenue"]


def test_columns_that_came_out_of_a_pdf_one_by_one():
    text = """Property
1333 Northwestern Ave, Gurnee, IL
600 N Pulaski Rd, Chicago, IL
1111 N DuPage Ave, Lombard, IL
Size
82,500 SF
83,600 SF
59,700 SF
Power
1,200 amps
2,000 amps
800 amps"""
    rows = roster.read(text)["rows"]
    assert [(r["sqft"], r["amps"]) for r in rows] == [(82_500, 1200), (83_600, 2000), (59_700, 800)]
    # With one of them missing nobody can say whose is whose, so no number moves to another building
    short = roster.read(text.replace("2,000 amps\n", ""))["rows"]
    assert (short[0]["amps"], short[1]["amps"]) == (None, None)


def test_a_table_of_suites_under_the_address_of_their_building():
    text = """Available Suites at 10083 International Blvd, Cincinnati, OH 45246 (176,000 SF building)

Suite\tSF\tOffice SF\tDocks\tAmps\tRate
100\t44,000\t2,500\t4\t800\t$6.25
200\t36,000\t1,200\t3\t600\t$6.50
300\t60,000\t4,000\t8\t1,200\t$5.95"""
    rows = roster.read(text)["rows"]
    assert [(r["suite"], r["space"], r["amps"], r["own"]) for r in rows] == [
        ("Suite 100", 44_000, 800, True),
        ("Suite 200", 36_000, 600, True),
        ("Suite 300", 60_000, 1200, True),
    ]
    assert {r["sqft"] for r in rows} == {176_000}
