"""Whole flyers and tables as brokers make them, with the highway, the neighbors and the broker's own office in between.
Every one of these was once read wrong by somebody who had never seen the app."""

import pytest

from poprocks import listing, roster

AT = "5858 W 73rd Street, Bedford Park, IL 60638\n"


def one(text: str) -> tuple:
    assert roster.is_one(text)
    told = listing.read(roster.tidy(text))
    return told["sqft"], told["space"], told["amps"], told["volts"]


def rows(text: str) -> list[tuple]:
    return [(r["street"], r["suite"], r["sqft"], r["space"], r["amps"]) for r in roster.read(text)["rows"]]


@pytest.mark.parametrize(
    "near",
    [
        "Near Interstate 55 and Cicero Avenue",
        "Minutes from Highway 290 and Jones Road",
        "Close to US 41 and Beach Boulevard",
        "Access to Interstates 71 and 480 via Grayton Road",
        "Loop 303 and Northern Parkway",
        "Off Hwy 99 & 7th Standard Road",
        "Easy access to the 405 Freeway",
        "Close to the 22 and 405 Freeways",
    ],
)
def test_a_highway_is_what_a_building_is_near(near):
    text = f"{AT}• 158,000 SF industrial building\n• {near}\n• 6,000 amps at 480V\n• 22' clear and 4 docks"
    assert one(text) == (158_000, None, 6000, 480)


@pytest.mark.parametrize(
    "words, space",
    [
        ("118,000 square feet of manufacturing space, 30,000 square feet of warehouse space", None),
        ("128,000 SF of warehouse space and 30,000 SF of office space", None),
        ("45,000 SF of high-bay warehouse space", None),
        ("60,000 SF of warehouse space available", 60_000),
        ("60,000 SF industrial space for lease", 60_000),
    ],
)
def test_the_parts_of_a_floor_are_not_suites(words, space):
    assert one(f"{AT}158,000 SF industrial building with {words}. 6,000 amps, 480V") == (158_000, space, 6000, 480)


@pytest.mark.parametrize(
    "words, volts",
    [
        ("2,000 amps, 480/277/208/120V", 480),
        ("2,000 amps, 480, 240 and 120 volt", 480),
        ("2,000 amps, 120/208, 3 phase", 208),
        ("2,000 amps, 120/240, 1 phase", 240),
    ],
)
def test_a_list_of_voltages(words, volts):
    assert one(f"{AT}150,600 SF. {words}")[2:] == (2000, volts)


@pytest.mark.parametrize(
    "words, amps",
    [
        ("2,000 amp main switchgear at 480V plus 75 kVA and 112.5 kVA step down transformers for 120/208V", 2000),
        ("2,000 amps 277/480 volt 3ph4w\n(with a 3,000 amp transformer)", 2000),
        ("2,000 amps, 277/480V, 3-phase, 4,000 amp UGPS", 2000),
        ("2,000 amp service and 1,600 amp service, 480V", 3600),
        ("7000 & 3,000 amps | 3 Phase | 480/277V", 10_000),
        ("Two (2) main services: 2,000 amps each, 277/480V", 4000),
        ("UP TO 5,600 AMPS: TWO 2,000-AMP PANELS;\nONE 1,600-AMP PANEL; 3-PHASE", 5600),
        ("1,200 AMPS; Expandable to\n4,000 AMPS", 1200),
        ("(2) 2,000 amp services\nSpecifications\nPower: (2) 2,000 amp services, 277/480V", 4000),
        ("1600 amps at 277/480V for\n1690-A&B combined", 1600),
        ("Suite 200A", None),
        ("Off Exit 175A", None),
    ],
)
def test_what_the_service_adds_up_to(words, amps):
    assert one(f"{AT}150,600 SF\n{words}")[2] == amps


@pytest.mark.parametrize(
    "words",
    [
        "Neighbors include Amazon (855,000 SF) and FedEx Ground (302,000 SF).",
        "Neighboring users: Home Depot, Atlanta, GA - 1,000,000 SF",
        "Expansion potential: 100,000 SF, for a total of 250,600 SF",
        "One of three buildings totaling 610,000 square feet",
        "Lot Size (Sq. Ft.): 217,800 SF",
        "Land SF: 217,800 SF",
        "Clear height: 24 FT\n2 drive-in doors",
    ],
)
def test_only_the_building_is_the_buildings_size(words):
    assert one(f"{AT}150,600 SF\n{words}\n2,000 amps, 480V")[:3] == (150_600, None, 2000)


@pytest.mark.parametrize(
    "text",
    [
        "161,700 SF\nBUILDING SIZE\n3,000\nAMPS\n28'\nCLEAR HEIGHT",
        "161,700\nSQUARE FEET\n3,000\nAMPS\n480\nVOLTS",
        "Total SF\n161,700\nAmps\n3,000\nVolts\n277/480",
        "Building Size\n161,700\nAmps\n3,000\nClear Height\n28'",
    ],
)
def test_big_numbers_over_and_under_their_words(text):
    assert one(AT + text) == (161_700, None, 3000, 480)
    assert one("Year Built\n1984\nAmps\nCall for info\n" + AT)[2] is None


def test_an_address_said_twice_is_one_building_and_a_number_shared_by_two_streets_is_not():
    again = "5858 W 73rd St is a 158,000 square foot building with 6,000 amps of 480V power, 22' clear and 4 docks."
    assert one(f"{AT}\n158,000 SF manufacturing building for sale\n\n{again}") == (158_000, None, 6000, 480)
    two = (
        "4100 Mountain Creek Pkwy, Dallas, TX 75211\n250,000 SF\n4,000 amps\n4100 Heritage Pkwy, Fort Worth, TX 76177\n"
    )
    assert not roster.is_one(f"{two}350,000 SF\n5,000 amps")


def test_the_brokers_office_never_takes_the_power():
    office = "For more information:\nJohn Smith, SIOR\n+1 937 555 0100\n\nSmith Realty | 100 E. Main Street, Suite 550"
    facts = "120,000 SF warehouse with 4,500 SF office\n2,000 amps, 277/480V\n28' clear"
    text = f"FOR LEASE\n1200 Commerce Dr, Dayton, OH 45402\n\nPROPERTY HIGHLIGHTS\n{facts}\n\n{office}, Cincinnati, OH 45202"
    assert one(text)[2] == 2000
    table = "Address\tRBA\tPower\n3650 Hickory Hill Rd, Memphis TN\t94,000\t1,200A\n4100 Knight Arnold Rd, Memphis TN\t140,000\t2,000A"
    signed = "\n\nThanks,\nDave Smith\nLee & Associates\n13181 Crossroads Pkwy N, Suite 300, City of Industry, CA 91746"
    assert len(rows(table + signed)) == 2


def test_blank_lines_never_move_the_power_to_the_next_building():
    part = "{}, York, PA\n\n{:,} SF\n\n3,800 SF spec office\n\nPower\n{:,} AMP 480/277 V 3-Phase\n\n"
    flyer = part.format("675 Locust Point Road", 422_865, 3000) + part.format("645 Locust Point Road", 285_010, 2000)
    assert rows(flyer) == [
        ("675 Locust Point Road", "", 422_865, None, 3000),
        ("645 Locust Point Road", "", 285_010, None, 2000),
    ]
    above = "{:,} SF for lease\n\n{}\n\n{:,} amps available\n\n"
    text = above.format(830_750, "6207 Cajon Blvd, San Bernardino, CA", 4000) + above.format(
        119_800, "10202 Miller Road, Dallas, TX", 2500
    )
    assert [r[2:] for r in rows(text)] == [(830_750, None, 4000), (119_800, None, 2500)]


SUITES = [
    ("1450 Greenbriar Pkwy", "Suite 100", 14_400, None, 400),
    ("1450 Greenbriar Pkwy", "Suite 200", 28_800, None, 800),
]


@pytest.mark.parametrize("gap", [" ", "\t", " | ", "    "])
def test_a_table_of_suites_keeps_its_building(gap):
    table = ["Suite Size Office Loading Power Rate".split(" ")]
    table += [["100", "14,400 SF", "2,100 SF", "2 docks", "400 amps", "$9.25"]]
    table += [["200", "28,800 SF", "3,000 SF", "4 docks", "800 amps", "$8.95"]]
    assert rows("1450 Greenbriar Pkwy, Norcross, GA 30093\n" + "\n".join(map(gap.join, table))) == SUITES


def test_a_suites_own_amps_come_before_the_buildings():
    text = (
        "2200 Gateway Blvd, Charlotte, NC\nBuilding Size: 180,000 SF\nPower: 3,000 amps, 277/480V\nSuite\tSF\tPower\n"
    )
    assert [r[2:] for r in rows(text + "A\t45,000\t600 amps\nC\t36,000\t400 amps")] == [
        (180_000, 45_000, 600),
        (180_000, 36_000, 400),
    ]


BOTH = [("8500 Mercury Ln", "", 71_000, 35_000, 1600), ("3100 Fujita St", "", 44_200, 20_000, 800)]


@pytest.mark.parametrize(
    "text",
    [
        "\tAvailable\tBuilding\t\nAddress\tSF\tSF\tAmps\n{}\t35,000\t71,000\t1,600\n{}\t20,000\t44,200\t800",
        "Address\tBuilding\tAvailable\tPower\n\tSF\tSF\tAmps\n{}\t71,000\t35,000\t1,600\n{}\t44,200\t20,000\t800",
        "Address\tAvail SF / Bldg SF\tPower\n{}\t35,000 / 71,000\t1,600A\n{}\t20,000 / 44,200\t800A",
    ],
)
def test_names_over_two_rows_and_two_sizes_in_a_cell(text):
    assert rows(text.format("8500 Mercury Ln, Pico Rivera, CA", "3100 Fujita St, Torrance, CA")) == BOTH


def test_volts_and_amps_in_one_column():
    head = "Address\tSize\tVolts/Amps\n"
    told = roster.read(f"{head}8500 Mercury Ln\t71,000\t480/1600\n3100 Fujita St\t44,200\t240/800")["rows"]
    assert [(r["amps"], r["volts"]) for r in told] == [(1600, 480), (800, 240)]
    head = "Address\tSF\tPower\tAmps\n"
    told = roster.read(f"{head}8500 Mercury Ln\t71,000\t480V 3Ph\t1,600\n3100 Fujita St\t44,200\t240V 3Ph\t800")["rows"]
    assert [(r["amps"], r["volts"]) for r in told] == [(1600, 480), (800, 240)]


def test_a_table_out_of_a_pdf_reads_its_bare_numbers_by_the_names_above():
    text = (
        "AVAILABLE BUILDINGS\nAddress City SF Clear Docks Amps Rate\n"
        "8500 Mercury Ln Pico Rivera 71,000 24 8 1,600 $1.35\n3100 Fujita St Torrance 44,200 22 4 800 $1.79"
    )
    assert [r[2:] for r in rows(text)] == [(71_000, None, 1600), (44_200, None, 800)]
    text = (
        "Address City Building SF Land Acres Year Built\n"
        "4550 Industrial Pkwy Fort Worth 250,000 12.4 1998\n1200 Commerce Dr Dallas 120,000 6 2004"
    )
    assert [r[2:] for r in rows(text)] == [(250_000, None, None), (120_000, None, None)]


def test_a_dash_ends_the_street():
    text = (
        "2300 Raymer - 38,000 SF - 600 amps\n1500 E Walnut - 45,000 SF - 1,200 amps\n8333 Rex (110,000 SF, 3,000 amps)"
    )
    assert [(r[0], r[2], r[4]) for r in rows(text)] == [
        ("2300 Raymer", 38_000, 600),
        ("1500 E Walnut", 45_000, 1200),
        ("8333 Rex", 110_000, 3000),
    ]


def test_a_portfolios_size_doesnt_hide_the_building(engine):
    flyer = "101 East Crossroads Parkway, Bolingbrook, IL\n283,630 SF building\n4,000 amps, 480V\n28' clear\n4 docks\n"
    ours = "The same owner has 1,400,000 SF for lease in Londonderry"
    got = engine.read(flyer.replace("283,630 SF building", "283,630 SF available") + ours)
    assert (got["by"], got["amps"], got["space"]) == ("address", 4000, None)
    row = {"sqft": 1_400_000, "space": 283_630, "amps": 4000.0, "volts": 480, "own": False}
    fit, notes = roster.terms(row, {"sqft": 284_900}, "address")
    assert (fit["amps"], fit["space"], notes) == (4000, None, [])


def test_a_drive_in_door_is_not_a_street_but_a_drive_in_dallas_is():
    text = (
        "1200 Commerce Drive in Dallas, TX - 120,000 SF - 2,000 amps\n4550 Industrial Pkwy, Fort Worth, TX - 250,000 SF"
    )
    assert [r[0] for r in rows(text)] == ["1200 Commerce Drive", "4550 Industrial Pkwy"]
    assert one(f"{AT}158,000 SF\n6 loading docks and 2 drive-ins\n2,000 amps") == (158_000, None, 2000, 480)


@pytest.mark.parametrize("street", ["14000 S Broadway", "41 Bergen Tpke", "4141 Pinnacle Point", "945 Broadway"])
def test_a_rare_kind_of_street_counts_when_there_is_no_other(street):
    assert listing.read(f"{street}, 24,500 SF, 3 docks")["streets"] == [street]


@pytest.mark.parametrize(
    "near", ["Exit 8A New Jersey Turnpike", "John Smith\nABC Realty\n200 Park Plaza", "1290 Broadway"]
)
def test_and_it_doesnt_count_beside_a_plain_one(near):
    text = f"{AT}158,000 SF, 2,000 amps\n{near}"
    assert roster.is_one(text)
    assert listing.read(text)["streets"] == ["5858 W 73rd Street"]


@pytest.mark.parametrize(
    "words, size",
    [
        ("10,500 ft, one drive-in", 10_500),
        ("24,500 feet, 3 docks", 24_500),
        ("Runway of 10,500 ft next door", None),
        ("Expandable: Yes, to 150,000 SF\n90,000 SF now", 90_000),
        ("90,000 SF, possible expansion to 150,000 SF", 90_000),
    ],
)
def test_plain_feet_and_what_isnt_built_yet(words, size):
    assert listing.read(f"{AT}{words}")["sqft"] == size


def test_small_services_keep_their_amps():
    assert listing.read(f"{AT}11,200 SF, 225 amps 240V")["amps"] == 225
    assert listing.read(f"{AT}11,200 SF, 1 MW")["amps"] % 10 == 0


def test_what_somebody_asked_for_in_an_older_email_isnt_the_building():
    text = (
        "1450 E Vernon Ave, Vernon CA. 66,000 SF, 3,000 amps 480V. Want a tour?\n\n"
        "On Tue, Dec 1, Marcy wrote:\n> Do you have anything around 75,000 SF with 2,000 amps?"
    )
    assert one(text) == (66_000, None, 3000, 480)


def test_suites_without_amps_are_a_list_but_offices_and_a_warehouse_are_not():
    at, suites = "9300 Gateway Dr, Reno, NV", "\nSuite A: 105,000 SF, 14 docks\nSuite B: 70,000 SF, 9 docks"
    assert [r[1:3] for r in rows(at + suites)] == [("Suite A", 105_000), ("Suite B", 70_000)]
    told = roster.read(f"{at}, 175,000 SF, 3,000 amps{suites}")["rows"]
    assert [(r["space"], r["amps"], r["own"]) for r in told] == [(105_000, 3000, False), (70_000, 3000, False)]
    assert roster.is_one(f"{at}\nSuite A: 12,000 SF office\nSuite B: 100,000 SF warehouse, 2,000 amps")


WANT = [("8500 Mercury Ln", 71_000, 35_000, 1600), ("3100 Fujita St", 44_200, 44_200, 800)]


@pytest.mark.parametrize(
    "text",
    [
        "Address City Bldg SF Avail SF Amps Volts Clear\n"
        "8500 Mercury Ln Pico Rivera 71,000 35,000 1600 480 32'\n3100 Fujita St Torrance 44,200 44,200 800 480 22'",
        "Address City Total Bldg SF SF Available Clear Power\n"
        "8500 Mercury Ln Pico Rivera 71,000 35,000 24' 1,600A\n3100 Fujita St Torrance 44,200 44,200 22' 800A",
        "Property Building Size Available Power Lease Rate Comments\n"
        "8500 Mercury Ln 71,000 SF 35,000 SF 1,600 $1.45 NNN Dock high\n"
        "3100 Fujita St 44,200 SF 44,200 SF 800 $1.10 NNN Full building",
        "Address City State Zip Bldg SF Avail SF Amps\n"
        "8500 Mercury Ln Pico Rivera CA 90660 71,000 35,000 1,600\n3100 Fujita St Torrance CA 90505 44,200 44,200 800",
        "property_address,building_sf,available_sf,amps\n8500 Mercury Ln,71000,35000,1600\n3100 Fujita St,44200,44200,800",
        "Street #\tStreet Name\tBldg SF\tAvail SF\tAmps\n"
        "8500\tMercury Ln\t71,000\t35,000\t1,600\n3100\tFujita St\t44,200\t44,200\t800",
    ],
)
def test_tables_with_two_sizes(text):
    assert [(street, size, space or size, amps) for street, _, size, space, amps in rows(text)] == WANT


def test_a_building_number_isnt_put_before_a_street_that_has_its_own():
    text = "Bldg #\tStreet\tBuilding Sq Ft\tPower\n1\t1200 Commerce Dr\t120,000\t2,000\n2\t4550 Industrial Pkwy\t250,000\t4,000"
    assert [r[0] for r in rows(text)] == ["1200 Commerce Dr", "4550 Industrial Pkwy"]


def test_the_floor_before_the_suite():
    text = "2200 Harbor Blvd, Costa Mesa, CA\nFloor\tSuite\tRSF\tTenant\n1\tSuite 100\t8,200\tVacant\n2\tSuite 200\t14,000\tVacant"
    assert [r[1:3] for r in rows(text)] == [("Suite 100", 8_200), ("Suite 200", 14_000)]


@pytest.mark.parametrize(
    "words, size, space",
    [
        ("100,000 SF building within Middle River Business Center, a 1.2 million SF campus", 100_000, None),
        ("47,900 SF in a 200 acre master planned park with over 3 million SF of industrial space", 47_900, None),
        ("125,000 SF building. Average unit size is 11,300 SF.", 125_000, None),
        ("125,000 SF building. Avg. unit size: 11,300 SF", 125_000, None),
        ("57,000 SF building. 20,000 SF is leased to a cabinet company through 2029.", 57_000, None),
        ("The seller occupies 30,000 SF of the 50,000 SF building", 50_000, None),
        ("Building totals 58,900 SF with 11,400 SF remaining", 58_900, 11_400),
        ("We have 48,500 SF here. The building is 153,000 SF total.", 153_000, 48_500),
        ("±10,000 SF of ±30,000 SF", 30_000, 10_000),
        ("Total Building SF: ±22,700", 22_700, None),
        ("Sq Footage: 212,400", 212_400, None),
        ("Building size.....44,700 SF\nLot size.....90,000 SF", 44_700, None),
        ("600,000 SF available in the park", 600_000, None),
    ],
)
def test_parks_averages_and_what_is_left(words, size, space):
    told = listing.read(f"{AT}{words}")
    assert (told["sqft"], told["space"]) == (size, space)


def test_dots_between_a_label_and_its_amps():
    assert listing.read(f"{AT}Building size.....44,700 SF\nElectrical........1,600 amps, 480 volts")["amps"] == 1600


@pytest.mark.parametrize("street", ["4801 Interstate 35", "9200 US-290", "990 Avenida Acaso", "5247 Camino Ruiz"])
def test_interstates_and_spanish_names(street):
    assert listing.read(f"{street}, Laredo, TX. 88,000 SF, 400 amps")["streets"] == [street]
    assert listing.read(f"{street}\nLaredo, TX\n88,000 SF, 400 amps")["streets"] == [street]


UNDER_IT = [("Suite 100", 6_250, 200), ("Suite 110", 4_800, 400)]


@pytest.mark.parametrize(
    "text",
    [
        "Suite\tSF\tPower\n7801 Northcourt Rd, Houston, TX 77040\n100\t6,250\t200A\n110\t4,800\t400A",
        "7801 Northcourt Rd, Houston, TX 77040\nUnit  SF  Amps\n100  6,250  200\n110  4,800  400",
        "7801 Northcourt Rd, Houston, TX 77040\nUnit  SF  Monthly  Amps\n100  6,250  $5,100  200\n110  4,800  $4,000  400",
    ],
)
def test_suites_under_their_building(text):
    assert [r[1:3] + r[4:] for r in rows(text)] == UNDER_IT


def test_suites_behind_the_street():
    text = "Property SF Rate\n1000 Oakmead Pkwy, Suite 104 5,200 $2.15 NNN\n920 Stewart Dr, Suite 200 26,000 $2.35 NNN"
    assert [r[:3] for r in rows(text)] == [
        ("1000 Oakmead Pkwy", "Suite 104", 5_200),
        ("920 Stewart Dr", "Suite 200", 26_000),
    ]
    text = "Two left:\n- 1801 W 4th St #101 - 3,200 SF\n- 400 S Juniper St #3 - 5,100 SF"
    assert [r[:3] for r in rows(text)] == [("1801 W 4th St", "#101", 3_200), ("400 S Juniper St", "#3", 5_100)]


def test_a_pdf_with_every_cell_on_its_own_line():
    text = (
        "ADDRESS\nCITY\nSF\nPOWER\n2850 W Horizon Ridge Pkwy\nHenderson\n34,000\n800A\n"
        "4650 E Cheyenne Ave\nLas Vegas\n120,500\n2000A"
    )
    want = [("2850 W Horizon Ridge Pkwy", 34_000, 800), ("4650 E Cheyenne Ave", 120_500, 2000)]
    assert [(r[0], r[2], r[4]) for r in rows(text)] == want


def test_a_long_address_that_ran_into_its_size_and_a_footer():
    text = (
        "Address                  Total SF    Available\n"
        "12 Santa Fe Way          410,000     205,000\n"
        "300 Middlesex Center Blvd 185,000    46,000\n"
        "Information deemed reliable but not guaranteed.    Page 1 of 3"
    )
    want = [("12 Santa Fe Way", "", 410_000, 205_000, None), ("300 Middlesex Center Blvd", "", 185_000, 46_000, None)]
    assert rows(text) == want


def test_buildings_numbered_by_the_hundred():
    text = (
        "Bldg # Address Total SF Available SF\n"
        "100 5000 Hollins Ferry Rd 128,000 64,000\n200 5010 Hollins Ferry Rd 96,000 32,000"
    )
    assert [r[0] for r in rows(text)] == ["5000 Hollins Ferry Rd", "5010 Hollins Ferry Rd"]
