import csv
import time
from datetime import date
from pathlib import Path

import pytest

from poprocks import listing, service

REAL = list(csv.DictReader(open(Path(__file__).parents[1] / "data" / "truth" / "services.csv", encoding="utf-8")))


@pytest.mark.parametrize("row", REAL, ids=[r["city"] for r in REAL])
def test_it_reads_what_real_listings_say(row):
    got = listing.read(f"{row['address']}, {row['city']}, {row['state']}\n{int(row['sqft']):,} SF\n{row['quote']}")
    want = float(row["mw"] or 0) or service.mw_of(float(row["amps"]), float(row["volts"]))
    read = service.mw_of(got["amps"], got["volts"])
    if row["mw"] and "kva" in row["quote"].lower():  # the size of the transformers, and not what they carry all day
        want *= service.mw_of(service.amps_of(1))
    if "added up here" in row["note"]:  # the reader only adds services up when it is sure that they are two
        assert want / 2 < read < want * 1.15
    else:
        assert read == pytest.approx(want, rel=0.11)
    assert got["sqft"] == int(row["sqft"])
    if row["address"][0].isdigit():  # a new building isn't given a number until it has a tenant
        assert row["address"].startswith(got["streets"][0])


@pytest.mark.parametrize(
    "text, amps, volts",
    [
        ("Power: (2) 2,000 amp, 277/480 volt services", 4000, 480),
        ("two 4,000 amp 480v services; 2 MW rooftop solar", 8000, 480),
        ("1,200A 120/208V 3-phase, expandable to 4,000 amps", 1200, 208),
        ("600 amps at 12.47 kV", 600, 12470),
        ("3,000 amps/480 volts/3-phase, 50 amp RV plug", 3000, 480),
        ("(1) 1,800 amp and (1) 4,000 amp service at 480V", 5800, 480),
        ("4,000 amps at 480V, fed by two 2,000 kVA transformers", 4000, 480),
        ("2,000A/480V now with 3,000A at 480V upgrade potential", 2000, 480),
        ("Up to 4,000 amps available", None, None),
        ("Suite 200 a great spot, 36' clear, LED lighting", None, None),
        ("Clear height 40 - 2,000 amps", 2000, 480),
        ("Dock doors: 24 - 400 amps", 400, 480),
        ("Drive-ins: 4 - 400 amps", 400, 480),
        ("Zoned M-2 - 4,000 amps", 4000, 480),
        ("830,750 40 2,000 amps", 2000, 480),
        ("248,738 ft2 - 400 amps", 400, 480),
        ("Power: 2 - 2,000 amps", 4000, 480),
        ("has 2 2,000 amp 480V services", 4000, 480),
        ("Electrical Service: 2 – 2,500 AMP services", 5000, 480),
        ("4100-A Industrial Pkwy, Ontario, CA, 248,738 SF", None, None),
        ("4100A Industrial Pkwy, Ontario, CA, 248,738 SF", None, None),
        ("2000A SERVICE ON MAIN ST", 2000, 480),
        ("Size: 830,750 SF - Amps: 400", 400, 480),
        ("Size (SF): 248,738 - Amps: 400", 400, 480),
        ("Amps: 4,000\nVolts: 208", 4000, 208),
        ("Power: 4,000, 24 doors", 4000, 480),
        ("Power: 480/277, 3 phase", None, None),
        ("Proposed Amps: 4,000", None, None),
    ],
)
def test_wording(text, amps, volts):
    got = listing.power(text)
    assert (got["amps"], got["volts"]) == (amps, volts)


@pytest.mark.parametrize(
    "text, sqft",
    [
        ("100,000 SF building, 230,000 SF of land", 100_000),
        ("Lot size: 230,000 SF. 100,000 SF building", 100_000),
        ("100,000 SF building with a 150,000 SF fenced yard", 100_000),
        ("230,000 SF of land", None),
        ("Size (SF): 830,750", 830_750),
        ("Size: 50,000 - 200,000", 200_000),
        ("Size: 5.2 acres", None),
        ("23,108 sqm", 248_732),
        ("23,108 m² on two floors", 248_732),
        ("248,738 SF (23,108 square meters)", 248_738),
        ("5,000 SF office, 100,000 SF warehouse", 100_000),
        ("Includes 5,000 SF of office and a 2,000 SF mezzanine", None),
        ("200,000 SF office/warehouse", 200_000),
        ("Office: 4,500 SF", None),
        ("Puyallup, WA, 210,100 SF, 800 amps", 210_100),
        ("5,000 SF office and 100,000 SF of warehouse", 100_000),
    ],
)
def test_how_big_it_is(text, sqft):
    assert listing.read(text)["sqft"] == sqft


def test_a_town_that_ends_in_up_has_its_amps():
    assert listing.power("Puyallup, WA, 210,100 SF, 800 amps")["amps"] == 800
    assert listing.power("Upgradable up to 4,000 amps")["amps"] is None


@pytest.mark.parametrize(
    "text, sqft",
    [
        ("Office: 8,500 SF", None),
        ("830,750 SF\nOffice: 8,500 SF", 830_750),
        ("Office SF: 6,500\nSize: 200,000 SF", 200_000),
        ("Warehouse / Office: 200,000 SF", 200_000),
        ("Medical Office 120,000 SF", 120_000),
        ("Lot size: 543,000 SF\nBuilding size: 119,800 SF", 119_800),
        ("119,800 SF\nLot size: 543,000 SF", 119_800),
        ("12.5 acres of land\n119,800 SF", 119_800),
        ("Secured yard\n119,800 SF", 119_800),
        ("119,800 SF, expandable to 400,000 SF", 119_800),
        ("Expanded to 400,000 SF in 2019", 400_000),
        ("Part of a 3 building, 1,200,000 SF park\n119,800 SF", 119_800),
        ("200,000 SF industrial complex", 200_000),
        ("Building Size\n100,000 SF\nLot Size\n217,800 SF", 100_000),
        ("100,000 SF\nBuilding Size\n217,800 SF\nLot Size", 100_000),
        ("• Lot Size\n217,800 SF\n• Building Size\n100,000 SF", 100_000),
        ("100,000 SF on 217,800 SF\nlot", 100_000),
        ("100,000 SF\n50,000 SF of trailer parking", 100_000),
        ("1200 Commerce Dr - Office - 18,000 SF - 400 amps", 18_000),
        ("Expansion potential up to 400,000 SF\n100,000 SF", 100_000),
        ("5,000 SF office", 5_000),
        ("450,000 Square Feet", 450_000),
    ],
)
def test_only_the_buildings_own_size_counts(text, sqft):
    assert listing.read(text)["sqft"] == sqft


def test_backup_power_is_not_the_service():
    assert listing.read("2,000 amps, backup service 4,000 amps")["amps"] == 2000


# {next} is next year, so these stay in the future
@pytest.mark.parametrize(
    "said",
    [
        "2,000 amps, SCE can deliver 4,000 amps by {next}",
        "2,000 amps in place. 4,000 amps available from the utility in 18 months.",
        "2,000 amps now, 4,000 amps coming Q3 {next}",
        "2,000 amps. New 4,000 amp service to be installed by landlord",
        "2,000 amps; 4,000 amp upgrade in progress",
        "2,000 amps, landlord will bring in 4,000 amps",
        "2,000 amps (PG&E has confirmed 3,000 amps can be delivered in Q4 {next})",
        "2,000 amps today, 4,000 amps in {next}",
        "2,000 amps, room for 4,000 amps",
        "existing 2,000 amps, 4,000 amps available",
        "2,000 amps, additional 2,000 amps in 6 months",
        "4,000 amps in 12-18 months, 2,000 amps today",
        "2,000 amps, 4,000 amps expected by end of {next}",
        "2,000 amps with 4,000 amps on the way",
        "2,000 amps, utility to deliver 4,000 amps",
    ],
)
def test_power_that_comes_later_is_not_there_today(said):
    assert listing.read(said.format(next=date.today().year + 1))["amps"] == 2000


@pytest.mark.parametrize(
    "said",
    [
        "4,000 amps available",
        "4,000 amps now available",
        "4,000 amps in place by 2024",
        "4,000 amps, available Q3 {next}",
        "4,000 amps for lease in {next}",
        "4,000 amps to be verified",
        "Power upgraded to 4,000 amps in 2022",
        "Upgraded 4,000 amp service",
        "backup generator, 4,000 amps",
        "New construction delivering Q3 {next} with 4,000 amps",
        "Building to be delivered with 4,000 amps",
        "Power Supply - Amps: 4,000 Volts: 277-480 Phase: 3 Wire: 4",
        "Power: 4,000\namps",
    ],
)
def test_power_that_is_there_counts_whatever_is_said_next_to_it(said):
    assert listing.read(said.format(next=date.today().year + 1))["amps"] == 4000


@pytest.mark.parametrize(
    "said", ["Power: 480 volts", "Amps: 480 volts", "up to 4,000 amps", "4,000 amps being installed"]
)
def test_no_amps_are_read_where_none_are_in_place(said):
    assert listing.read(said)["amps"] is None


@pytest.mark.parametrize(
    "text, sqft",
    [
        ("Building Size: 85,000 SF\nLot Size: 4.36 Acres (190,000 SF)", 85_000),
        ("Building SF: 85,000\nLand SF: 190,000\nAmps: 2,000", 85_000),
        ("210,000 SF on 17.5 acres (762,300 SF)", 210_000),
        ("190,000 SF / 4.36 AC, 85,000 SF", 85_000),
        ("543,000 SF of land\n100,000 SF", 100_000),
        ("5.3 acres / 100,000 SF", 100_000),
        ("Size: 270,500\nLot size: 543,000 SF", 270_500),
        ("Building SF: 85,000\nParking: 120\nAmps: 2,000", 85_000),
        ("Building SF: 85,000\nParking Ratio: 1.4/1,000 SF", 85_000),
        ("Size: 50,000 - 200,000", 200_000),
        ("Size: 200 k", 200_000),
        ("200,000 +/- SF", 200_000),
        ("1.2 million square feet", 1_200_000),
        ("210,000 SF\n11.87 ACRES (517,057 SF)", 210_000),
        ("63,000 SF building on a plot of ±128,000 SF\n63,000 SF\n128,000 SF\n17.5'", 63_000),
        ("Total Building SF:\nTotal Available SF:\nTotal Site Size:\n292,190± SF\n164,730± SF\n21± Acres", 292_190),
        ("100,000 SF on a lot of 100,000 SF, with 8,000 SF of cooler", 100_000),
    ],
)
def test_the_lot_and_the_parking_are_not_the_building(text, sqft):
    assert listing.read(text)["sqft"] == sqft


@pytest.mark.parametrize(
    "text",
    [
        "150,000 SF of 632,234 SF",
        "150,000 / 632,234 SF",
        "150,000 sq ft out of 632,234 sq ft",
        "150,000 SF sublease in 632,234 SF warehouse",
        "Available space: 150,000 SF\nBuilding size: 632,234 SF",
    ],
)
def test_a_space_and_the_building_around_it_are_told_apart(text):
    got = listing.read(text)
    assert (got["sqft"], got["space"]) == (632_234, 150_000)


@pytest.mark.parametrize(
    "before",
    ["100,000 SF AVAILABLE\n", "Building 3\n", "Option 1 - ", "Tour at 9:00 AM\n", "$99,000,000\n", "Suite 100\n"],
)
def test_a_number_before_the_address_is_not_part_of_it(before):
    assert listing.read(f"{before}6207 Cajon Blvd, San Bernardino, CA")["streets"][0].startswith("6207 Cajon Blvd")


def test_a_long_gap_in_the_text_takes_no_time():
    """Copying from a web page can leave hundreds of blanks behind, and those once froze the reading for half a minute."""
    start = time.monotonic()
    got = listing.read(
        "6207 Cajon Blvd, San Bernardino, CA\n830,750 SF, 4,000 amps\nRent: $0.95" + " " * 2000 + "Call Dana"
    )
    assert (got["sqft"], got["amps"]) == (830_750, 4000) and time.monotonic() - start < 2


def test_a_size_after_the_amps_isnt_amps():
    assert listing.read("1200 Main St. 3,000 amps: 105,000 SF available")["amps"] == 3000
    assert listing.read("1200 Main St. Amps: 3,000 SF: 20,000")["amps"] == 3000


@pytest.mark.parametrize(
    "story",
    [
        "Just east of town, Acorn Foods put $100 million in a new 925,000 square-foot facility.",
        "Since 2000 there have been 22 new industrial buildings totaling over 4,500,000 SF in Birchwood.",
        "Our team has built more than 15 million SF of warehouses together.",
        "We found 1 to 2 million square feet of demand for this kind of space.",
    ],
)
def test_somebody_elses_building_is_not_this_one(story):
    assert listing.read(f"1200 Birch Street, Dayton, OH\nTotal Building Size: 245,002 SF\n{story}")["sqft"] == 245_002


def test_the_biggest_size_still_counts_when_it_is_the_building():
    said = "Building Size: 100,000 SF\nAvailable in this 400,000 SF building.\n400,000 SF, built in 1998"
    assert listing.read(said)["sqft"] == 400_000


@pytest.mark.parametrize(
    "text, amps",
    [
        ("Two (2) independent 4,000-amp; 480Y/277V; 3-phase services", 8000),
        ("Electrical: 2 each - 2000 Amps, 277/480 V", 4000),
        ("ELECTRICAL 2,500/AMP & 800 AMP", 3300),
        ("4,000-amp, 480Y/277-volt and 600-amp, 480Y/277-volt", 4600),
        ("Served by two, 1,000 kVA transformers", 2410),
        ("8,000 amps, expandable by 8,000 amps for a total of 16,000 amps", 8000),
        ("2,400 amps @ 277/480 voltage", 2400),
        ("Roof: 2014 A Birch 60 mil membrane. 1,200 amps", 1200),
        ("2000 A three phase", 2000),
    ],
)
def test_power_the_way_flyers_say_it(text, amps):
    assert listing.read(text)["amps"] == amps
