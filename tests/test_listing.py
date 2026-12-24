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
    ],
)
def test_wording(text, amps, volts):
    got = listing.power(text)
    assert (got["amps"], got["volts"]) == (amps, volts)
