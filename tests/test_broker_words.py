"""What a broker writes around the numbers: the least they would divide to, what a client needs, what could be brought in,
and the suite's own power. Each of these once took the place of the real answer."""

import pytest

from poprocks import listing, roster

ADDRESS = "14325 Gillis Road, Farmers Branch, TX 75244\n"
BUILDING, SPACE = 175_700, 60_000


def said(text: str) -> tuple:
    told = listing.read(roster.tidy(ADDRESS + text))
    return told["sqft"], told["space"], told["amps"], told["own"]


@pytest.mark.parametrize(
    "text, amps",
    [
        ("175,700 SF available, divisible to 40,000 SF\n2,500 amps, 480V", 2500),
        ("±175,700 SF Available (Divisible to ±40,000 SF)\n2,500 amps", 2500),
        ("175,700 SF distribution building, available immediately. 25,000 SF of office. 2,500 amps 480V", 2500),
        ("175,700 SF available immediately, 25,000 SF office - 2,500 amps", 2500),
        ("175,700 SF building\n100% vacant\n22,000 SF office\n2,500 amps", 2500),
        ("175,700 SF building\nAvailable Q1 2026\n60,000 SF cooler\n2,500 amps", 2500),
        ("175,700 SF available, min. divisible 60,000 SF\n2,500 amps", 2500),
        (
            "175,700 SF industrial building for lease\nEntire building available, divisible to 60,000 SF\n2,500 amps, 480V",
            2500,
        ),
        ("175,700 SF Available\nDivisible to 60,000 SF\n2,500 amps, 480V", 2500),
        ("Available SF: 175,700\nMin. Divisible: 60,000 SF\nPower: 2,500 amps, 480V", 2500),
        ("Total SF: 175,700 SF\nAvailable: Will divide to 60,000 SF\nPower: 2,500 amps, 480V", 2500),
        (
            "- 175,700 SF freestanding cold storage building\n- Available Immediately\n- 60,000 SF freezer / 115,700 SF cooler\n- 4,000 amps, 480V",
            4000,
        ),
        ("175,700 SF\nAvailable Now\n30,000 SF air-conditioned\n2,500 amps, 480V", 2500),
        ("175,700 SF multi-tenant building. Suites from 20,000 SF to 60,000 SF. 2,500 amps 480V", 2500),
        ("175,700 SF, 100% vacant, 24,000 SF office, 2,500 amps 480V", 2500),
        ("Available: 40,000 - 175,700 SF\n2,500 amps", 2500),
        ("175,700 SF for lease\nMinimum 40,000 SF\n2,500 amps", 2500),
    ],
)
def test_a_piece_of_the_floor_is_not_the_space(text, amps):
    """The whole building is for lease, whatever is said about dividing it and about its offices."""
    assert said(text) == (BUILDING, None, amps, None)


@pytest.mark.parametrize(
    "text, amps",
    [
        ("175,700 SF, 1,200 amps 480V.\nMy client needs 3,000 amps - can the landlord get there?", 1200),
        ("We need at least 3,000 amps\n> 175,700 SF, 1,200 amps", 1200),
        ("175,700 SF, 1,200 amps. Tenant requires 3,000 amps", 1200),
        ("The tenant is looking for 3,000 amps.\n175,700 SF, 1,200 amps", 1200),
        ("Requirement: 3,000 amps\n175,700 SF, 1,200 amps", 1200),
        ("They need 3,000 amps. 175,700 SF. 1,200 amps", 1200),
        ("Must have 3,000 amps. 175,700 SF. 1,200 amps", 1200),
        ("Would this work for a tenant that needs 3,000 amps?\n175,700 SF, 1,200 amps", 1200),
        ("My client needs 300,000 SF and 3,000 amps\n175,700 SF, 1,200 amps", 1200),
        ("Need 100k SF w/ 3,000 amps\n175,700 SF, 1,200 amps", 1200),
        ("175,700 SF, 1,200 amps. 3,000 amps needed.", 1200),
        ("Ideal for users who need 3,000 amps\n175,700 SF", 3000),
        ("175,700 SF. For users needing heavy power: 3,000 amps", 3000),
        ("175,700 SF\nPower needs met with 3,000 amps", 3000),
    ],
)
def test_what_a_client_needs_is_not_what_is_there(text, amps):
    """Unless the building is said to suit whoever needs that much."""
    assert said(text) == (BUILDING, None, amps, None)


@pytest.mark.parametrize(
    "text, amps",
    [
        ("175,700 SF\nPower: 1,200A/480V, exp. to 4,000A", 1200),
        ("175,700 SF - 1,200 amps (exp. to 4,000 amps)", 1200),
        ("175,700 SF 1,200 amps, scalable to 4,000 amps", 1200),
        ("175,700 SF 1,200 amps, room to grow to 4,000 amps", 1200),
        ("175,700 SF 1,200 amps w/ ability to go to 3,000 amps", 1200),
        ("175,700 SF 1,200 amps; 3,000 amps can be made available", 1200),
        ("175,700 SF 1,200 amps now, 3,000 amps after utility upgrade", 1200),
        ("175,700 SF 1,200 amps. New 3,000 amp service on order", 1200),
        ("175,700 SF\n1,200 amps (exp. 4,000A)", 1200),
        ("175,700 SF\nPower: 1,200 amps. 4,000 amps upon request", 1200),
        ("175,700 SF 1,200 amps -> 4,000 amps in the works", 1200),
        ("175,700 SF Upgraded from 1,200 amps to 4,000 amps in 2022", 4000),
        ("175,700 SF 4,000 amps after 2021 upgrade", 4000),
        ("175,700 SF. Power increased from 1,200 to 4,000 amps", 4000),
        ("175,700 SF 2,000 to 4,000 amps", 4000),
        ("175,700 SF\nPower: 2,000 amps\nClose to 4,000 people nearby", 2000),
    ],
)
def test_the_amps_it_could_grow_to_are_not_there_today(text, amps):
    """And the ones it has grown to are."""
    assert said(text) == (BUILDING, None, amps, None)


@pytest.mark.parametrize(
    "text, amps, own",
    [
        ("Building Size: 175,700 SF\nSpace Available: 60,000 SF\nPower to Suite: 800 amps, 480V", 800, 800),
        (
            "+/- 60,000 SF available within a 175,700 SF building\n- 800 amps / 480 volts dedicated to the space",
            800,
            800,
        ),
        ("Building Size: 175,700 SF\nSpace Available: 60,000 SF\nUnit power: 1,200 amps", 1200, 1200),
        (
            "60,000 SF available in a 175,700 SF building. Space is separately metered with 1,200 amps at 480V.",
            1200,
            1200,
        ),
        ("Suite 100: 60,000 SF available of 175,700 SF building\nSuite has its own 800 amp, 480V service", 800, 800),
        (
            "Building Size: 175,700 SF\nSpace Available: 60,000 SF\nBuilding Power: 3,000 amps, 480V\nSuite Power: 800 amps, 480V",
            3000,
            800,
        ),
        ("Building Size: 175,700 SF\nSuite 200: 60,000 SF, 800 amps", 800, 800),
        ("Building Size: 175,700 SF\n60,000 SF available\n800 amps for the suite", 800, 800),
        ("Building Size: 175,700 SF\n60,000 SF available\n800 amps", 800, None),
        ("Building Size: 175,700 SF\n60,000 SF available, 2,500 amps to the building", 2500, None),
    ],
)
def test_a_suite_has_amps_of_its_own_when_it_says_so(text, amps, own):
    """Two numbers of amps say which is whose, and one that doesn't is the building's."""
    assert said(text) == (BUILDING, SPACE, amps, own)


@pytest.mark.parametrize(
    "text",
    [
        "For Lease: 60,000 SF\nTotal Building: 175,700 SF\nPower: 2,500 amps 480V",
        "Space Size: 60,000 SF\nBuilding Size: 175,700 SF\n2,500 amps",
        "60,000 SF of Industrial Space Available in Farmers Branch, TX 75244\nBuilding Size 175,700 SF\n2,500 amps",
        "SPACE\tSIZE\tTERM\n1st Floor - 200\n60,000 SF\nNegotiable\nBuilding Size\n175,700 SF\n2,500 amps",
        "60,000 SF for sublease\n175,700 SF building\n2,500 amps",
        "Sublease Premises: 60,000 SF\nBuilding: 175,700 SF\n2,500 amps",
        "Sublease: 60,000 SF in a 175,700 SF building\n2,500 amps",
        "60,000 SF Industrial Space for Lease\nBuilding Size: 175,700 SF\n2,500 amps",
        "Building SF: 175,700\nSublease SF: 60,000\nPower: 2,500 amps 480V",
        "Premises: 60,000 SF\nBuilding: 175,700 SF\nPower: 2,500 amps 480V",
        "±60,000 SF for sublease within a ±175,700 SF building, 2,500 amps 480V",
        "Available Space\n60,000 SF\nBuilding Size\n175,700 SF\n2,500 amps",
        "Space available: 60,000 SF\nBuilding 175,700 SF\n2,500 amps",
        "Suite 200 - 60,000 SF\nBuilding 175,700 SF\n2,500 amps",
        "60,000 SF available\nBuilding 175,700 SF\n2,500 amps",
        "Available SF: 60,000 SF\nBldg SF: 175,700 SF\nAmps: 2500  Volts: 277/480  Phase: 3  Wire: 4",
    ],
)
def test_a_space_in_a_bigger_building(text):
    """Every way we have seen a listing name both."""
    assert said(text) == (BUILDING, SPACE, 2500, None)


@pytest.mark.parametrize(
    "text, amps",
    [
        ("Available SF: 175,700 SF\nPower: A: 600 V: 277/480 O: 3 W: 4", 600),
        ("Available SF: 175,700 SF\nPower: A: 4000 V: 277/480 O: 3 W: 4", 4000),
        ("Bldg Size 175,700 SF\nPower Amps/Volts/Phase/Wire: 2500/480/3/4", 2500),
        ("Bldg Size 175,700 SF\nPower: 2500A/480V/3P/4W", 2500),
        ("Bldg Size 175,700 SF\nPower A: 2500 V: 480 Ø: 3 W: 4", 2500),
        ("RBA 175,700 SF\nPower 2500a/277-480v 3p 4w", 2500),
        ("Bldg Size 175,700 SF\nPower: 2,500/277-480/3/4", 2500),
        ("Bldg Size 175,700 SF\nElectric Service: 2500/480/3", 2500),
        ("Year built 1998, renovated 2019. 175,700 sq. ft. on 398,574 sq. ft. of land. 2500 amps/480v.", 2500),
        ("175,700 sq. ft. on 398,574 sq. ft. of land - 2,500 amps", 2500),
        ("175,700 sq. ft. Site is fenced. 2,500 amps", 2500),
    ],
)
def test_amps_volts_phases_and_wires_in_a_row(text, amps):
    """The way California listings print them. The lot is never the building."""
    assert said(text) == (BUILDING, None, amps, None)


def test_the_suites_under_a_building_keep_their_sizes():
    text = "4550 Industrial Pkwy, Dallas, TX - 250,000 SF\nSuite\tSF\tAmps\nSuite 100\t50,000\t800\nSuite 200\t60,000\t1,200"
    assert [r["space"] for r in roster.read(text)["rows"]] == [50_000, 60_000]


def test_the_most_in_one_piece_is_the_space():
    text = "Address\tCity\tDivisible\tMax Contiguous SF\tBuilding SF\tAmps\n1200 Commerce Dr\tDallas, TX\t25,000 - 60,000 SF\t60,000\t120,000\t2,000"
    assert [(r["sqft"], r["space"]) for r in roster.read(text)["rows"]] == [(120_000, 60_000)]


def test_the_page_opens_with_the_suites_own_amps(engine):
    """14325 Gillis Road is one building on the map. Its suite's amps are typed in as the suite's."""
    text = f"{ADDRESS}Building Size: 175,700 SF\nSpace Available: 60,000 SF\n"
    suite = engine.read(text + "Power to Suite: 800 amps, 480V")
    assert (suite["amps"], suite["main"], suite["space"]) == (800, None, SPACE)
    whole = engine.read(text + "Power: 2,500 amps, 480V")
    assert (whole["amps"], whole["main"], whole["space"]) == (None, 2500, SPACE)


def test_a_column_of_the_least_they_would_divide_to_is_not_the_space():
    text = "Address\tBuilding SF\tDivisible To\tPower\n" + "\n".join(
        [
            "14325 Gillis Road, Farmers Branch, TX\t175,700\t60,000\t1600A, exp. to 3000A",
            "909 Regal Row, Dallas, TX\t51,900\t20,000\t2500/277-480/3/4",
        ]
    )
    rows = roster.read(text)["rows"]
    assert [(r["sqft"], r["space"], r["amps"]) for r in rows] == [(175_700, None, 1600), (51_900, None, 2500)]
