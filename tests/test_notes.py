"""The short ways a need is passed on: a voicemail written out, a line out of a CRM, a row of a table, a text message."""

from datetime import date

import pytest

from poprocks import needs, spoken

TODAY = date(2026, 12, 25)
# kind, size, biggest size, power as they said it, month, places
NOTES = [
    (
        "New tenant rep assignment, 130k sf Tampa / Lakeland, 2500 amps, 1st qtr 2028. Mobile robots",
        ("warehouse", 130_000, None, "2,500 amps", "2028-01", "Tampa, FL", "Lakeland, FL"),
    ),
    ("110K SF, Dallas or Houston, 3 MW", (None, 110_000, None, "3 MW", None, "Dallas, TX", "Houston, TX")),
    ("wtd: 85k sf, ATL, 2,000a, Q3 27", (None, 85_000, None, "2,000 amps", "2027-07", "Atlanta, GA")),
    (
        "Birch Robotics\tTenant\t85,000\tFremont, CA\t3,000 amps\tQ2 2027\tRobot assembly\tActive",
        ("robotics", 85_000, None, "3,000 amps", "2027-04", "Fremont, CA"),
    ),
    (
        "REQ-77; Birch Metals; 70,000 sf; Toledo OH; 2000A 480V; Mar-28; stamping; hot",
        ("metal", 70_000, None, "2,000 amps", "2028-03", "Toledo, OH"),
    ),
    (
        "Reqmt 45,000 sf, Wichita. 5-axis machining. 1,200 A. Timeline: 90 days.",
        ("metal", 45_000, None, "1,200 amps", "2027-03", "Wichita, KS"),
    ),
    (
        "Quick specs:\n-55k sf\n-Milwaukee or Waukesha\n-1,600A, 480V\n-Q4 27\n-buy or lease",
        (None, 55_000, None, "1,600 amps", "2027-10", "Milwaukee, WI", "Waukesha, WI"),
    ),
    # voicemails
    (
        "Hey, uh, call me back, they want about two hundred thousand square feet in San Antonio and the engineer said four "
        "thousand amps, and they want to open by August of next year",
        (None, 200_000, None, "4,000 amps", "2027-08", "San Antonio, TX"),
    ),
    (
        "client needs seventy five thousand square feet minimum in, uh, Baltimore, they want eighteen hundred amps",
        (None, 75_000, None, "1,800 amps", None, "Baltimore, MD"),
    ),
    (
        "Looking for half a million square feet in Kansas City by the middle of twenty twenty eight, twelve megawatts",
        (None, 500_000, None, "12 MW", "2028-06", "Kansas City, MO"),
    ),
    # what they have today is not what they need
    (
        "We are busting out of our 65,000 SF in Akron. We want 110-130k this time, in Cleveland",
        (None, 110_000, 130_000, None, None, "Cleveland, OH"),
    ),
    (
        "They draw about 1.2 MW today and expect to double that, so 2.4 MW for the new place. 100,000 SF, Tulsa. They need it soon.",
        (None, 100_000, None, "2.4 MW", None, "Tulsa, OK"),
    ),
    (
        "We use 1,200 amps now. The new building has to have 3,000 amps. We need 100,000 SF in Tampa",
        (None, 100_000, None, "3,000 amps", None, "Tampa, FL"),
    ),
    ("We'd like about 80,000 SF in Hillsboro, OR", (None, 80_000, None, None, None, "Hillsboro, OR")),
    ("They’d like 80,000 SF now in Reno, 2,000 amps", (None, 80_000, None, "2,000 amps", None, "Reno, NV")),
    # forms and lists
    (
        "Client needs:\n1) 225,000 SF\n2) Indianapolis - Plainfield or Whitestown\n3) 40 dock doors\n5) 4,000 amps",
        (None, 225_000, None, "4,000 amps", None, "Indianapolis, IN", "Plainfield, IN", "Whitestown, IN"),
    ),
    (
        "Size: 45,000 sq. ft.\nLocation: Boise, ID\nVoltage: 208\nAmperage: 1,600\nUse: assembly\nOccupancy: June 2027",
        (None, 45_000, None, "1,600 amps at 208 volts", "2027-06", "Boise, ID"),
    ),
    (
        "Sq Ft Needed: 110,000\nOffice %: 5\nCity/State: Boise, ID\nPower (MW): 2\nDate needed: Spring 2028",
        (None, 110_000, None, "2 MW", "2028-03", "Boise, ID"),
    ),
    (
        "Size needed: 95,000 SF\nWhere: Carson, Torrance or Compton\nWhen: Q3 2027",
        (None, 95_000, None, None, "2027-07", "Carson, CA", "Torrance, CA", "Compton, CA"),
    ),
    # from abroad
    (
        "We search a building of 8.000 m2 near Charlotte. The electrical connection must be 1.600 kVA.",
        (None, 86_111, None, "1,600 kVA", None, "Charlotte, NC"),
    ),
    (
        "Our client needs 100,000~120,000 sqft in Laredo, transformer of 2 MVA, for June of the next year",
        (None, 100_000, 120_000, "2 MVA", "2027-06", "Laredo, TX"),
    ),
    # a chain of messages
    (
        "From: Dana Birch\nDate: December 16, 2026\nSubject: space\n\nWe need 60,000 SF in Greenville, SC, in by May",
        (None, 60_000, None, None, "2027-05", "Greenville, SC"),
    ),
    (
        "Yes that's right, and make it 2,000 amps not 1,600. Thx\n\nOn Mon, Dec 21, 2026 at 10:02 AM Sam Birch wrote:\n"
        "> Just to confirm: the client wants 100,000 SF in Albuquerque, 1,600 amps, by next September",
        (None, 100_000, None, "2,000 amps", "2027-09", "Albuquerque, NM"),
    ),
]
PLACES = [
    ("Michigan, Indiana or Ohio", ["Michigan, Indiana and Ohio"]),
    ("Kansas, Missouri or Oklahoma", ["Kansas, Missouri and Oklahoma"]),
    ("Delaware, Ohio", ["Delaware, OH"]),
    ("Medley", ["Medley, FL"]),
    ("Hialeah or Medley", ["Hialeah, FL", "Medley, FL"]),
    ("Cranbury", ["Cranbury, NJ"]),
    ("the Charlotte metro, prefer Concord", ["Charlotte, NC", "Concord, NC"]),
    ("San Diego, prefer Otay Mesa", ["San Diego, CA", "Otay Mesa, CA"]),
    ("Houston or Cleveland", ["Houston, TX", "Cleveland, OH"]),
    (
        "Chicago - I-55 corridor (Bolingbrook, Romeoville, Woodridge)",
        ["Chicago, IL", "Bolingbrook, IL", "Romeoville, IL", "Woodridge, IL"],
    ),
    ("Cranbury, Monroe or South Brunswick, NJ", ["Cranbury, NJ", "Monroe Township, NJ", "South Brunswick, NJ"]),
    ("Texas, and specifically Fort Worth", ["Fort Worth, TX", "Texas"]),
    ("the Carolinas", ["Carolinas"]),
    ("N. NJ", ["Newark, NJ"]),
]
NOT_NOTES = [
    "Acorn Logistics Center, Atlanta, GA, 150,000 SF, 3,000 amps, Q2 2027",
    "Hey, wanted to let you know we are putting our plant in Toledo on the market. 90,000 sf, 4,000 amps, cranes.",
    "Thank you for the tour. The 200,000 SF building in Goodyear was impressive. We'll be in touch after the holidays.",
    "Tenant needs landlord's consent to install a 2 MW battery on the roof of the 300,000 SF building in Fontana.",
    "Tenants this quarter are looking for 250,000 SF on average, and two in three ask for more than 2,000 amps.",
    "Good news, Acorn signed! 150,000 SF in Harrisburg, robots go in next summer.",
    "Do you know anything about the old Acorn plant in Dayton? 400,000 SF I think, maybe 5,000 amps.",
]
SPOKEN = [
    ("a hundred and fifty thousand feet", "150,000 feet"),
    ("eighty to a hundred thousand square feet", "80,000 to 100,000 square feet"),
    ("two to three hundred thousand feet", "200,000 to 300,000 feet"),
    ("one and a half million square feet", "1,500,000 square feet"),
    ("two two thousand amp services", "two 2,000 amp services"),
    ("two thousand amps, four eighty", "2,000 amps, 480 volts"),
    ("first quarter of twenty twenty eight", "first quarter of 2028"),
    ("two docks, one drive in", "two docks, one drive in"),
]


@pytest.fixture(scope="module")
def places(engine):
    return engine.places


@pytest.mark.parametrize("text,want", NOTES, ids=[n[0][:40] for n in NOTES])
def test_a_note_is_understood(places, text, want):
    got = needs.read(text, places, TODAY)
    assert got
    where = [p["label"] for p in (got["where"], *got["also"]) if p]
    power = got["wants"] and str(got["wants"])
    assert (got["kind"], got["sqft"], got["most"], power, got["by"], *where) == want


@pytest.mark.parametrize("said,want", PLACES)
def test_where_they_want_to_be(places, said, want):
    got = needs.read(f"Client needs 100,000 SF in {said}", places, TODAY)
    assert [p["label"] for p in (got["where"], *got["also"]) if p] == want


@pytest.mark.parametrize("text", NOT_NOTES)
def test_a_building_or_the_news_is_no_note(places, text):
    assert needs.read(text, places, TODAY) is None


@pytest.mark.parametrize("said,digits", SPOKEN)
def test_numbers_in_words(said, digits):
    assert spoken.digits(said) == digits
