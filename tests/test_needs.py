"""What a client wrote they are looking for, pasted in place of an address."""

from datetime import date

import pytest

from poprocks import needs
from poprocks.engine import NotCovered
from poprocks.places import Places

TODAY = date(2026, 12, 25)
LETTER = """Hi all,

We have a tenant looking for the following:

- Size: 150,000 - 200,000 SF
- Location: Phoenix, AZ or Las Vegas, NV
- Power: 4,000 amps 480V 3 phase
- Clear height: 32'
- Timing: Occupancy October 2027
- Use: Battery cell assembly

Please send anything that fits.

Thanks,
Jane
Jane Doe | Acorn Realty | 100 Main Street, Chicago, IL 60601"""
MAIL = """Subject: Space needed in Memphis
Sent: Thursday, December 24, 2026 9:14 AM

We're looking to lease 350,000 SF for a returns center with AMRs. 2,000 amps is enough. Must be within 30 minutes of the
Memphis airport."""
FORM = """Company: Acorn Robotics
Size needed: 100,000 to 125,000 square feet
Area: Greater Denver / Front Range
Electric: 2,000A, 480V, 3-phase
Move date: 9/1/2027
Notes: 24' clear, sprinklered"""

# The message, then the kind, the smallest and the biggest size, the amps, the month and the places
MESSAGES = [
    (
        "Client needs 150-200k SF near Phoenix, 4,000 amps at 480V, running by Q3 2027. Robotics.",
        ("robotics", 150_000, 200_000, 4000, "2027-07", "Phoenix, AZ"),
    ),
    (LETTER, ("cells", 150_000, 200_000, 4000, "2027-10", "Phoenix, AZ", "Las Vegas, NV")),
    (MAIL, ("warehouse", 350_000, None, 2000, None, "Memphis, TN")),
    (FORM, ("robotics", 100_000, 125_000, 2000, "2027-09", "Denver, CO")),
    (
        "looking for 100k sf in the inland empire, needs 3 mw, food manufacturer",
        ("food", 100_000, None, 5012, None, "Ontario, CA"),
    ),
    (
        "Looking for a 250,000 square foot building in Texas, Oklahoma or Arkansas for an automotive supplier. Must have at "
        "least 5 MW of power by the end of 2027.",
        ("vehicles", 250_000, None, 8353, "2027-12", "Texas, Oklahoma and Arkansas"),
    ),
    (
        "A California based robotics company is seeking 80,000 to 120,000 square feet in the greater Atlanta area. They need "
        "heavy power, min 3,000 amps, by summer 2027. Currently in 40,000 SF in San Jose with 1,200 amps.",
        ("robotics", 80_000, 120_000, 3000, "2027-06", "Atlanta, GA"),
    ),
    (
        "Requirement: Cold storage user, DFW, 300,000 SF +/-, 2 x 4000A services @ 480V, move in Q1 2028",
        ("coldstore", 300_000, None, 8000, "2028-01", "Irving, TX"),
    ),
    (
        "In search of 60,000 sf of manufacturing space in Riverside County. 2,000 amps at 277/480. CNC machine shop, 5,000 "
        "sf of office, 20 parking stalls. Lease expires 6/30/2027.",
        ("metal", 60_000, None, 2000, "2027-06", "Riverside County, CA"),
    ),
    (
        "Tenant in the market for 400,000-500,000 SF in the Midwest. AS/RS system, 2,500 kVA.",
        ("fulfillment", 400_000, 500_000, 3759, None, "Midwest"),
    ),
    (
        "We need a warehouse of around 200000 square feet in Columbus with 2000 amps at 208 volts within 12 months",
        ("warehouse", 200_000, None, 867, "2027-12", "Columbus, OH"),
    ),
    (
        "My client is looking for about 175,000 feet in Savannah or Charleston, SC. E-commerce fulfillment with robotic "
        "picking. 3k amps.",
        ("warehouse", 175_000, None, 3000, None, "Savannah, GA", "Charleston, SC"),
    ),
    (
        "Acorn needs space. 120,000 SF, 13.8 kV service, 800 amps, Toledo, Ohio. Electronics assembly. Prefer mid-2027.",
        ("electronics", 120_000, None, 23_000, "2027-06", "Toledo, OH"),
    ),
    (
        "Seeking 500,000 SF (+/- 10%) for EV battery pack assembly. States: GA, SC, TN. Power: 15 MW minimum, 25 MW by 2030.",
        ("cells", 500_000, None, 25_059, None, "Georgia, South Carolina and Tennessee"),
    ),
    (
        "Our food client needs to relocate from Kansas City to Indianapolis: 110,000 SF, freezer 40,000 SF, 2,500 amps.",
        ("food", 110_000, None, 2500, None, "Indianapolis, IN"),
    ),
    ("LOOKING FOR 80,000 SF IN HOUSTON TX WITH 4000 AMPS. CALL ME", (None, 80_000, None, 4000, None, "Houston, TX")),
    ("we want 3000 amps in stockton. 90000 sqft. need it by q4 27", (None, 90_000, None, 3000, None, "Stockton, CA")),
    ("200k SF near Phoenix, 4,000 amps", (None, 200_000, None, 4000, None, "Phoenix, AZ")),
    ("Need: 45k SF, 1,200 amps, Tempe or Chandler", (None, 45_000, None, 1200, None, "Tempe, AZ", "Chandler, AZ")),
]

# A listing, a building somebody knows and a list all go their old way
OTHERS = [
    "For lease: 200,000 SF warehouse in Ontario, CA. 4,000 amps, 32' clear. Perfect for any tenant that needs power.",
    "60,000 SF available in a 175,700 SF building, 1,200 amps",
    "My client is looking at 3800 E Philadelphia St, Ontario, CA. It is 248,738 SF and has 2,000 amps.",
    "3800 E Philadelphia St, Ontario, CA",
    "The building has 1,200 amps. My client needs 3,000 amps.",
    "Do you want to have lunch in Phoenix?",
    "",
]


@pytest.fixture(scope="module")
def places():
    return Places()


@pytest.mark.parametrize("text,want", MESSAGES, ids=[m[0][:40] for m in MESSAGES])
def test_a_client_is_understood(places, text, want):
    r = needs.read(text, places, TODAY)
    named = [p["label"] for p in (r["where"], *r["also"])]
    assert (r["kind"], r["sqft"], r["most"], r["wants"], r["by"], *named) == want


@pytest.mark.parametrize("text", OTHERS)
def test_other_text_is_no_need(places, text):
    assert needs.read(text, places, TODAY) is None


def test_land_and_other_countries(places, engine):
    assert needs.read("They want 10 acres in Reno for a plant and 5 MW", places, TODAY)["land"]
    with pytest.raises(NotCovered):
        engine.read("We need 100,000 SF in Toronto, ON with 2,000 amps")


def test_the_engine_hands_it_on(engine):
    read = engine.read(LETTER)
    assert read["by"] == "need" and read["need"]["wants"] == 4000 and read["buildings"] == []


@pytest.mark.parametrize(
    "said,town",
    [("DFW", "Irving"), ("Inland Empire", "Ontario"), ("the twin cities", "Minneapolis"), ("NoVA", "Chantilly")],
)
def test_a_market_is_a_place(places, said, town):
    first = places.search(said)[0]
    assert first["label"].startswith(town) and first["sub"].startswith("The middle of")
