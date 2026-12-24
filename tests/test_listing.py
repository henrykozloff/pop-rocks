import csv
from pathlib import Path

import pytest

from poprocks import listing, service

REAL = list(csv.DictReader(open(Path(__file__).parents[1] / "data" / "truth" / "services.csv")))


@pytest.mark.parametrize("row", REAL, ids=[r["city"] for r in REAL])
def test_it_reads_what_real_listings_say(row):
    got = listing.read(f"{row['address']}, {row['city']}, {row['state']}\n{int(row['sqft']):,} SF\n{row['quote']}")
    want = float(row["mw"] or 0) or service.mw_of(float(row["amps"]), float(row["volts"]))
    read = service.mw_of(got["amps"], got["volts"])
    if row["quote"].startswith("Building 1"):  # two buildings with a service each, and the reader takes the bigger one
        assert want / 2 < read < want
    else:
        assert read == pytest.approx(want, rel=0.11)
    assert got["sqft"] == int(row["sqft"]) and row["address"].startswith(got["streets"][0])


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
