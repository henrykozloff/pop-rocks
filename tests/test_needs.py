"""What a client wrote they are looking for, pasted in place of an address."""

import time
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
        (None, 150_000, 200_000, 4000, "2027-07", "Phoenix, AZ"),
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
        ("fulfillment", 400_000, 500_000, 3007, None, "Midwest"),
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
    (
        "we want 3000 amps in stockton. 90000 sqft. need it by q4 27",
        (None, 90_000, None, 3000, "2027-10", "Stockton, CA"),
    ),
    ("200k SF near Phoenix, 4,000 amps", (None, 200_000, None, 4000, None, "Phoenix, AZ")),
    ("Need: 45k SF, 1,200 amps, Tempe or Chandler", (None, 45_000, None, 1200, None, "Tempe, AZ", "Chandler, AZ")),
]

# Real ways of asking that were once read wrong, each with what it now has to give
MORE = [
    ("We need 100,000 SF with 2,000 amps in Reno, NV", (None, 100000, None, 2000, None, "Reno, NV")),
    ("200k SF near Phoenix, AZ", (None, 200000, None, None, None, "Phoenix, AZ")),
    ("Client needs 200k SF, 4,000 amps, Phoenix, AZ", (None, 200000, None, 4000, None, "Phoenix, AZ")),
    ("need 80k sf 1200 amps in houston, tx", (None, 80000, None, 1200, None, "Houston, TX")),
    ("Requirement\nSF: 150,000\nAmps: 3,000\nCity: Memphis", (None, 150000, None, 3000, None, "Memphis, TN")),
    ("Requirement\nSize: 150k\nAmps: 3,000\nCity: Memphis", (None, 150000, None, 3000, None, "Memphis, TN")),
    (
        "Requirement\nSquare feet: 150,000\nAmps needed: 3,000\nCity: Memphis",
        (None, 150000, None, 3000, None, "Memphis, TN"),
    ),
    (
        "Requirement\nSF: 140k\nAmps: 3,000\nVolts: 480\nCity: Wichita, KS",
        (None, 140000, None, 3000, None, "Wichita, KS"),
    ),
    ("Requirement\nDocks: 200\nAmps: 3,000\nSize: 150,000 SF\nReno", (None, 150000, None, 3000, None, "Reno, NV")),
    (
        "They have 50,000 SF in Ontario and want 120,000 SF in Fontana with 3,000 amps",
        (None, 120000, None, 3000, None, "Fontana, CA"),
    ),
    (
        "We lease 60,000 SF in Cleveland and need 100,000 SF and 2,000 amps in Akron.",
        (None, 100000, None, 2000, None, "Akron, OH"),
    ),
    (
        "We've got 12,000 SF and 400A in Oakland, and we need 40,000-50,000 SF with 2,000A at 480V in the East Bay by February 2027.",
        (None, 40000, 50000, 2000, "2027-02", "Hayward, CA"),
    ),
    (
        "Client is going from 60,000 SF to 100,000 SF in Reno and needs 2,000 amps",
        (None, 100000, None, 2000, None, "Reno, NV"),
    ),
    (
        "Client is closing its plant in Dallas and needs 120,000 SF in Tulsa, 2,000 amps",
        (None, 120000, None, 2000, None, "Tulsa, OK"),
    ),
    (
        "Hi Austin,\n\nMy client needs 120,000 SF in Tulsa with 2,000 amps.",
        (None, 120000, None, 2000, None, "Tulsa, OK"),
    ),
    (
        "Hi Charlotte, my client needs 120,000 SF in Tulsa with 2,000 amps",
        (None, 120000, None, 2000, None, "Tulsa, OK"),
    ),
    (
        "A Houston company is looking for 120,000 SF in Tulsa with 2,000 amps",
        (None, 120000, None, 2000, None, "Tulsa, OK"),
    ),
    (
        "I have a tenant in Fontana that is outgrowing their 60,000 SF building. They need 110,000 to 140,000 SF with 2,000 amps, prefer Ontario or Rancho Cucamonga.",
        (None, 110000, 140000, 2000, None, "Ontario, CA", "Rancho Cucamonga, CA"),
    ),
    (
        "My client, a frozen dessert manufacturer HQ'd in Vermont, is looking for 75,000 SF in Allentown, PA.",
        ("food", 75000, None, None, None, "Allentown, PA"),
    ),
    (
        "They ruled out Phoenix. Client needs 100,000 SF in Reno with 2,000 amps",
        (None, 100000, None, 2000, None, "Reno, NV"),
    ),
    ("Tenant needs 100,000 SF in Reno, 10 docks, 1 drive-in, 2,000 amps", (None, 100000, None, 2000, None, "Reno, NV")),
    (
        "Tenant needs 100,000 SF in Reno, 10 docks, 2 drive-ins, 2,000 amps",
        (None, 100000, None, 2000, None, "Reno, NV"),
    ),
    (
        "Tenant needs 100,000 SF in Reno, with 1 drive in door and 2,000 amps",
        (None, 100000, None, 2000, None, "Reno, NV"),
    ),
    ("Tenant needs 100,000 SF in Reno, 185 foot truck court, 2,000 amps", (None, 100000, None, 2000, None, "Reno, NV")),
    (
        "Tenant needs 100,000 SF in Reno, 130 ft deep truck court, 2,000 amps",
        (None, 100000, None, 2000, None, "Reno, NV"),
    ),
    (
        "Client needs space in Reno within 2 miles of the highway: 100,000 SF, 2,000 amps",
        (None, 100000, None, 2000, None, "Reno, NV"),
    ),
    ("Client needs 60,000 SF in LA with 2,000 amps", (None, 60000, None, 2000, None, "Los Angeles, CA")),
    ("200k SF in LA, 4,000 amps", (None, 200000, None, 4000, None, "Los Angeles, CA")),
    ("Client needs 60,000 SF in the LA area with 2,000 amps", (None, 60000, None, 2000, None, "Los Angeles, CA")),
    (
        "Client needs 60,000 SF, 2,000 amps, near LA or San Diego",
        (None, 60000, None, 2000, None, "Los Angeles, CA", "San Diego, CA"),
    ),
    (
        "Tenant looking for 200,000 SF in LA or Orange County with 4,000 amps",
        (None, 200000, None, 4000, None, "Los Angeles, CA", "Orange County, CA"),
    ),
    ("Client needs 60,000 SF in Baton Rouge, LA with 2,000 amps", (None, 60000, None, 2000, None, "Baton Rouge, LA")),
    ("Client needs 60,000 SF in LA County with 2,000 amps", (None, 60000, None, 2000, None, "Los Angeles County, CA")),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps. Decision by March 2027, occupancy January 2028.",
        (None, 100000, None, 2000, "2028-01", "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps. Need proposals by January 15, 2027. Target occupancy: January 2028",
        (None, 100000, None, 2000, "2028-01", "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps. Lease expires March 2029 but they want to move by January 2028.",
        (None, 100000, None, 2000, "2028-01", "Reno, NV"),
    ),
    (
        "Requirement - 150,000 SF for pharmaceutical cold chain - Philadelphia, PA - 2,500 Amps - LOI by January 2027, occupancy November 2027",
        ("coldstore", 150000, None, 2500, "2027-11", "Philadelphia, PA"),
    ),
    ("Client needs 100,000 SF in Reno with 2,000 amps. Q3/Q4 2027", (None, 100000, None, 2000, "2027-07", "Reno, NV")),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps. April/May 2027",
        (None, 100000, None, 2000, "2027-04", "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps. Move in between June and September 2027",
        (None, 100000, None, 2000, "2027-06", "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps. They just raised money and expect to double staff by 2029.",
        (None, 100000, None, 2000, None, "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps. Occupancy Q3 27",
        (None, 100000, None, 2000, "2027-07", "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps. Occupancy 9/1/27",
        (None, 100000, None, 2000, "2027-09", "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps. Lease expires 3/31/28",
        (None, 100000, None, 2000, "2028-03", "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps by next summer",
        (None, 100000, None, 2000, "2027-06", "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps by early next year",
        (None, 100000, None, 2000, "2027-01", "Reno, NV"),
    ),
    ("Client needs 100,000 SF in Reno, 4000A, 208Y/120, 3 phase", (None, 100000, None, 1733, None, "Reno, NV")),
    ("Client needs 100,000 SF in Reno, 4000 amps @ 120/208", (None, 100000, None, 1733, None, "Reno, NV")),
    ("Need 50,000 SF in Reno, 2000A/208/3ph", (None, 50000, None, 867, None, "Reno, NV")),
    ("Need 50,000 SF in Reno, 800 amps at 208", (None, 50000, None, 347, None, "Reno, NV")),
    ("Need 50,000 SF in Reno, 480V/2,000A", (None, 50000, None, 2000, None, "Reno, NV")),
    (
        "Our company makes humanoid robots. We currently occupy 25,000 SF in Austin with 800 amps and need 75,000 SF with 2,500 amps by next summer, staying in Austin.",
        ("robotics", 75000, None, 2500, "2027-06", "Austin, TX"),
    ),
    (
        "Client's in 30k sf w/ 600 amps in Tempe and it's too small. They want 60k sf and 1600 amps, Mesa or Gilbert. Move by Aug 2027",
        (None, 60000, None, 1600, "2027-08", "Mesa, AZ", "Gilbert, AZ"),
    ),
    (
        "Our lease in Newark, NJ (90,000 SF, 1,600 amps) is up 6/30/27. We want 140,000 SF and 3,000 amps in Edison or Cranbury.",
        (None, 140000, None, 3000, "2027-06", "Edison, NJ", "Cranbury, NJ"),
    ),
    (
        "Tenant requirement\nCurrent power: 1,200 amps\nPower required: 2,500 amps\nSize: 100,000 SF\nPreferred markets: Atlanta, Savannah",
        (None, 100000, None, 2500, None, "Atlanta, GA", "Savannah, GA"),
    ),
    (
        "Client is an AI server company. Needs 200k SF & 15MW in Dallas, Austin or Houston. Q1 2028.",
        ("electronics", 200000, None, 25059, "2028-01", "Dallas, TX", "Austin, TX", "Houston, TX"),
    ),
    (
        "Would you know of any 130,000 SF buildings with 3000+ amps in Milwaukee? My client does injection molding.",
        (None, 130000, None, 3000, None, "Milwaukee, WI"),
    ),
    (
        "Client: Acorn Cold LLC. Needs 200K-250K SF freezer/cooler space in Savannah. 3,500 amps 480V 3 phase.",
        ("coldstore", 200000, 250000, 3500, None, "Savannah, GA"),
    ),
    ("Got a distributor that needs 80,000 SF in Reno with 2,000 amps", (None, 80000, None, 2000, None, "Reno, NV")),
    (
        "We represent a distributor needing 80,000 SF in Reno with 2,000 amps",
        (None, 80000, None, 2000, None, "Reno, NV"),
    ),
    ("Do you have an 80,000 SF building in Reno with 2,000 amps?", (None, 80000, None, 2000, None, "Reno, NV")),
    (
        "Looking for buildings for sale or for lease, 80,000 SF, Reno, 2,000 amps",
        (None, 80000, None, 2000, None, "Reno, NV"),
    ),
    ("We are currently looking for 100,000 SF in Reno with 2,000 amps.", (None, 100000, None, 2000, None, "Reno, NV")),
    ("My client is currently seeking 100,000 SF in Reno with 2,000 amps", (None, 100000, None, 2000, None, "Reno, NV")),
    ("We are expanding and need 100,000 SF in Reno with 2,000 amps.", (None, 100000, None, 2000, None, "Reno, NV")),
    (
        "Looking for office/warehouse, 40,000 SF in Tampa with 1,200 amps",
        ("warehouse", 40000, None, 1200, None, "Tampa, FL"),
    ),
    ("Client needs 80-100,000 SF in Reno with 2,000 amps", (None, 80000, 100000, 2000, None, "Reno, NV")),
    ("Client needs 100,000 SF in Reno with not less than 3,000 amps", (None, 100000, None, 3000, None, "Reno, NV")),
    (
        "Client needs no less than 100,000 SF and no less than 3,000 amps in Reno",
        (None, 100000, None, 3000, None, "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 500 kW backup generator and 4,000 amps of service",
        (None, 100000, None, 4000, None, "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno. Each press pulls 200 amps, they need 4,000 amps total",
        (None, 100000, None, 4000, None, "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno, 1 MW of rooftop solar and 3 MW from the utility",
        (None, 100000, None, 5012, None, "Reno, NV"),
    ),
    (
        "Requirement in Reno:\nDocks: 1 per 10,000 SF\nSize: 300,000 SF\nPower: 3,000 amps",
        (None, 300000, None, 3000, None, "Reno, NV"),
    ),
    (
        "Client needs 20,000 SF of production, 80,000 SF of warehouse, 100,000 SF total in Reno with 2,000 amps",
        ("warehouse", 100000, None, 2000, None, "Reno, NV"),
    ),
    (
        "Client needs 25,000 SF cleanroom inside a 100,000 SF building in Reno with 2,000 amps",
        (None, 100000, None, 2000, None, "Reno, NV"),
    ),
    (
        "Tenant is looking for 150,000 SF in the Greenville/Spartanburg market with 3,000 amps",
        (None, 150000, None, 3000, None, "Greer, SC"),
    ),
    ("Client needs 100,000 SF in Northeast Ohio with 2,000 amps", (None, 100000, None, 2000, None, "Ohio")),
    ("Client needs 100,000 SF in Southeast Michigan with 2,000 amps", (None, 100000, None, 2000, None, "Michigan")),
    (
        "Client needs 100,000 SF in Phoenix (West Valley) with 2,000 amps",
        (None, 100000, None, 2000, None, "Phoenix, AZ"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps\nThanks, Jane\nJane Doe | Acorn Realty | Dallas, TX 75201 | Cell 214.555.0100",
        (None, 100000, None, 2000, None, "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps for a potato chip manufacturer.",
        ("food", 100000, None, 2000, None, "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps. 3PL, room to charge batteries for the forklifts.",
        ("warehouse", 100000, None, 2000, None, "Reno, NV"),
    ),
    (
        "Client needs 100,000 SF in Reno with 2,000 amps. Furniture maker, no food or cold storage.",
        (None, 100000, None, 2000, None, "Reno, NV"),
    ),
    (
        "We're outgrowing our 60,000 SF shop in Gary, Indiana (1,200 amps, 480V). We need 110,000 to 130,000 SF within an hour of Chicago, with 3,000 amps minimum. CNC machining and welding. We'd like to be in by September 1, 2027.",
        ("metal", 110000, 130000, 3000, "2027-09", "Chicago, IL"),
    ),
    (
        "hey, got a guy who does frozen food packaging, wants something like 80,000 feet in central valley california, he said 2500 amps would be ideal, can you help",
        ("coldstore", 80000, None, 2500, None, "Stockton, CA"),
    ),
    ("4,000 amps near Phoenix", (None, None, None, 4000, None, "Phoenix, AZ")),
    ("Phoenix 200k SF", (None, 200000, None, None, None, "Phoenix, AZ")),
    ("100,000 square feet Memphis TN 2500 amps", (None, 100000, None, 2500, None, "Memphis, TN")),
    ("Phoenix, 4000 amps, 200k", (None, 200000, None, 4000, None, "Phoenix, AZ")),
    ("10 acres near Reno, 5 MW", (None, 130_000, None, 8353, None, "Reno, NV")),
    ("150,000 sf in Reno, 2000A at 208", (None, 150000, None, 867, None, "Reno, NV")),
    (
        "Client wants 10 acres near Reno for a new plant with 5 MW of power, what do you have around there that would work? They make car parts.",
        ("vehicles", 130_000, None, 8353, None, "Reno, NV"),
    ),
    (
        "Our landlord wants us out by June, so we need 80,000 SF in Reno with 2,000 amps",
        (None, 80000, None, 2000, "2027-06", "Reno, NV"),
    ),
    (
        "The owner of Acorn Foods needs 100,000 SF in Reno with 2,000 amps",
        ("food", 100000, None, 2000, None, "Reno, NV"),
    ),
    (
        "Columbia or Charleston, SC: client needs 90,000 SF, 2,000 amps",
        (None, 90000, None, 2000, None, "Columbia, SC", "Charleston, SC"),
    ),
]

# The next reader's, who had seen none of the rules: forms, forwarded mail, short lines and typing mistakes
ROUGH = [
    (
        "On Tue, Dec 22, 2026 at 8:01 AM Tom Birch <tom@birch.example> wrote:\n> What size are they after and how much power?\n\nAbout 40,000 feet and 1200 amps. They do CNC machining and want to stay near Wichita. Would like to move by April.\n\nOn Mon, Dec 21, 2026 at 4:45 PM Jane Doe <jane@acorn.example> wrote:\n> Tom, got a machine shop looking for space, you have anything?",
        ("metal", 40000, None, 1200, "2027-04", "Wichita, KS"),
    ),
    (
        "Company: Birch Battery\nProduct: lithium-ion cells\nBuilding Size (SF): 500,000\nSite Size (Acres): 40\nElectrical: 25 MW\nState(s): Georgia, Tennessee, Kentucky\nStart of production: June 2028",
        ("cells", 500000, None, 41764, "2028-06", "Georgia, Tennessee and Kentucky"),
    ),
    (
        "Tenant: Birch Auto Parts (Tier 1)\nSF: 150K\nWhere: within 30 miles of Spartanburg, SC\nWhen: 12 months\nPower: 5000A/480V\nDocks: 10\nNotes: welding robots, paint line",
        ("vehicles", 150000, None, 5000, "2027-12", "Spartanburg, SC"),
    ),
    (
        "SITE SELECTION QUESTIONNAIRE\n\nQ: What will you do in the building?\nA: Assemble circuit boards and medical devices\n\nQ: How many square feet do you need?\nA: 45,000 to 60,000\n\nQ: What electrical service do you need?\nA: 1,600 amps, 480/277 volt\n\nQ: Where?\nA: Salt Lake City or Provo\n\nQ: When?\nA: September 2027",
        ("electronics", 45000, 60000, 1600, "2027-09", "Salt Lake City, UT", "Provo, UT"),
    ),
    (
        "Sq. Ft. Required: 60,000\nAmps Required: 1,200\nVolts: 480\nPhase: 3\nCity/State: Tulsa, OK\nDate Required: 8/15/2027\nUse: machine shop",
        ("metal", 60000, None, 1200, "2027-08", "Tulsa, OK"),
    ),
    (
        "Got a new assignment. Acorn is looking to lease:\n\n1) 120k SF warehouse in Charlotte\n2) at least 3000 amps\n3) ready by Labor Day\n\nThey're automating everything with Locus bots.",
        ("warehouse", 120000, None, 3000, "2027-09", "Charlotte, NC"),
    ),
    ("anyone have 60-80k in Doral w 2000a?", (None, 60000, 80000, 2000, None, "Doral, FL")),
    (
        "Hey its Jane. Still need 110k near the Sacramento airport, 2k amps, by march 1",
        (None, 110000, None, 2000, "2027-03", "Sacramento, CA"),
    ),
    ("wtb 30k sf mfg bldg Ft Worth 800 amps min", (None, 30000, None, 800, None, "Fort Worth, TX")),
    ("Any space in Omaha? 70 thousand sq feet, 2 thousand amps", (None, 70000, None, 2000, None, "Omaha, NE")),
    ("150-200K SF, PHX West Valley, 4000A, Q4", (None, 150000, 200000, 4000, "2027-10", "Phoenix, AZ")),
    (
        "Have u got 130k sf in Louisville for a bourbon bottler, 1500 amps, Sept",
        ("food", 130000, None, 1500, "2027-09", "Louisville, KY"),
    ),
    (
        "loking for 100,000 sqaure feet in Pheonix with 3000 amps, client is putting in robots. need by Augst 2027",
        (None, 100000, None, 3000, "2027-08", "Phoenix, AZ"),
    ),
    (
        "Client requries 75k SF in Cincinatti, 480 volt 2000 ampss, food procesing",
        ("food", 75000, None, 2000, None, "Cincinnati, OH"),
    ),
    (
        "seeeking 40k sf in Albequerque for electronic assembly,1200amps,480v,3ph",
        ("electronics", 40000, None, 1200, None, "Albuquerque, NM"),
    ),
    (
        "Hi, im looking for a wharehouse in Colombus Ohio, 150,000 sq ft, 2500 amps, robotic picking, Febuary 2028",
        ("warehouse", 150000, None, 2500, "2028-02", "Columbus, OH"),
    ),
    (
        "Client is lookng for 175,000 SF in Indianpolis, amps 3,000, ocupancy Janurary 2028",
        (None, 175000, None, 3000, "2028-01", "Indianapolis, IN"),
    ),
    (
        "We r looking 4 90000sf in Hunstville AL 2500a 480v for missile parts machining, Q1 28",
        ("metal", 90000, None, 2500, "2028-01", "Huntsville, AL"),
    ),
    (
        "Hi John,\n\nI hope you're doing well! I'm working with a robotics startup that just closed a $40M round. They have 22 employees today and will be at 85 next year. They need somewhere between 30,000 and 40,000 square feet, about 20% office, in Pittsburgh. Power is the big thing: 1,600 amps at 480 volts. Budget is around $12/SF NNN. They'd like to sign in February and move in by the end of May 2027.\n\nDo you have anything coming up?\n\nJane",
        ("robotics", 30000, 40000, 1600, "2027-05", "Pittsburgh, PA"),
    ),
    (
        "Good afternoon,\n\nOur company, Acorn Machining, is expanding and needs a new home. We currently occupy 18,000 SF in Dayton and would need 45,000 SF. We run 30 CNC machines and 2 robots, and our electrician says we need 2,000 amps at 480V. We don't want to go more than 20 minutes from Dayton. We'd need to be moved in before our lease ends on 10/31/2027.\n\nThank you,\nSue Acorn",
        ("metal", 45000, None, 2000, "2027-10", "Dayton, OH"),
    ),
    (
        "One of my accounts needs to relocate out of Los Angeles. 80,000 SF, 2,000A, 480V. Targeting Las Vegas or Phoenix. They're a coffee roaster with robotic palletizing. Need it by 4th of July.",
        ("food", 80000, None, 2000, "2027-07", "Las Vegas, NV", "Phoenix, AZ"),
    ),
    (
        "John - Acorn has decided against Dallas and now wants to focus on San Antonio. Same requirement: 160,000 SF, 3,000 amps, goods to person robots, in by November 2027.",
        ("warehouse", 160000, None, 3000, "2027-11", "San Antonio, TX"),
    ),
    (
        "Good morning! Do you have, or know of, anything in Mobile with 100,000 SF or more under roof and 24' clear? My guy builds automated machinery. His current shop pulls 1,800 amps and he figures he'll need 3,000. Ideal move is next September.",
        ("robotics", 100000, None, None, "2027-09", "Mobile, AL"),
    ),
    (
        "Team -\n\nNew req: 90,000 SF, 2500A/480V, Orlando, automated e-comm, April 2027.\n\nJane Doe\nAcorn Realty Advisors\nLicensed in Florida and Georgia\n3344 Lakeview Drive, Tampa, FL 33607",
        ("warehouse", 90000, None, 2500, "2027-04", "Orlando, FL"),
    ),
    (
        "I need a building for a client. 3000 amps, 480 volt. Nothing under 24 foot clear.",
        (None, None, None, 3000, None),
    ),
    (
        "Client is looking for a robotic cold storage building in Allentown",
        ("coldstore", None, None, None, None, "Allentown, PA"),
    ),
    (
        "Can you run a search for me? Portland, Maine area, 35,000 SF, seafood processing with a freezer, 1,000 amps, mid-2027.",
        ("food", 35000, None, 1000, "2027-06", "Portland, ME"),
    ),
    (
        "FYI our requirement changed. Client now needs 180,000 SF (was 120,000 SF) and 4,000 amps (was 2,500). Still Columbus. Still robots for e-commerce. Date moved from June 2027 to October 2027.",
        ("warehouse", 180000, None, 4000, "2027-10", "Columbus, OH"),
    ),
    (
        "Would you have 500,000 to 750,000 square feet available in Will County? Client is a big retailer, planning a highly automated DC with AS/RS cranes, 7,500 amps, and they have to be live for peak season 2028.",
        ("fulfillment", 500000, 750000, 7500, "2028-10", "Will County, IL"),
    ),
]

# The month each of these means on Christmas 2026
DAYS = [
    ("Needs to be in before Labor Day.", "2027-09"),
    ("Need it by 4th of July.", "2027-07"),
    ("move in by the holidays next year", "2027-11"),
    ("Would like to close in Q1 and be in by Q3.", "2027-07"),
    ("OCC. 9/27", "2027-09"),
    ("moving in Aug 27", "2027-08"),
    ("Mar-28", "2028-03"),
    ("Move in 5-1-27", "2027-05"),
    ("by the first of October", "2027-10"),
    ("Need occupancy in 90 days.", "2027-03"),
    ("18 months out", "2028-06"),
    ("within six months", "2027-06"),
    ("Date moved from June 2027 to October 2027", "2027-10"),
    ("Opening 2029", "2029-01"),
    ("for a 60 month term", None),
    ("proposals are due by March 1", None),
    ("a ratio of 9/27", None),
]

# Owners, sellers and ads, and questions about a building
NOT_ASKING = [
    "What do you have on 3800 E Philadelphia St, Ontario, CA?",
    "We are looking to lease our 90,000 SF building in Fresno, CA. It has 1,600 amps.",
    "Owner wants $8.50 NNN for the 120,000 SF warehouse in Tampa with 2,000 amps.",
    "Landlord is looking for a tenant to take the whole 175,000 SF in Louisville. Building has 3,000 amps and 32' clear.",
    "Looking for heavy power? We've got it. 180,000 SF in Houston, 6,000 amps, immediate occupancy.",
    "The tenant at our Kansas City building needs to sublease 80,000 SF, 1,600 amps, through 2029.",
    "How many amps does the 175,000 SF building in Stockton have? My client needs 3,000 amps.",
    "Looking for heavy power? Birch Commerce Park has it. 6,000 amps, 200,000 SF, ready for occupancy April 2027 in Mesa, AZ.",
    "The building in Mesquite has 3,000 amps and is 110,000 SF. The tenant needs to be out by March 2027.",
    "FYI the space in Tacoma only has 800 amps, not 2,000 like the flyer says. The landlord needs 9 months to upgrade it.",
    "Birch EV will build a 2 million-square-foot battery plant near Savannah. The $3 billion plant needs 100 MW and will open in 2029.",
    "Do you know anything about the old Acorn plant in Dayton? 400,000 SF I think, maybe 5,000 amps.",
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


ASKING = MESSAGES + MORE + ROUGH


@pytest.mark.parametrize("text,want", ASKING, ids=[m[0][:40] for m in ASKING])
def test_a_client_is_understood(places, text, want):
    r = needs.read(text, places, TODAY)
    named = [p["label"] for p in (r["where"], *r["also"]) if p]
    amps = r["wants"] and round(r["wants"].amps)
    assert (r["kind"], r["sqft"], r["most"], amps, r["by"], *named) == want


@pytest.mark.parametrize("text", OTHERS + NOT_ASKING)
def test_other_text_is_no_need(places, text):
    assert needs.read(text, places, TODAY) is None


@pytest.mark.parametrize("text,month", DAYS)
def test_a_day_is_understood(text, month):
    assert needs.month_in(text, TODAY) == month


def test_the_empty_end_of_a_sheet_is_quick(places):
    """300 empty rows behind a list of two took more than a minute."""
    rows = "Address\tCity\tSF\tAmps\n100 Main Street\tReno\t100,000\t3,000\n220 Oak Ave\tReno\t80,000\t2,000\n"
    start = time.perf_counter()
    for end in ("\t\t\t\n" * 5000, " " * 20_000, "." * 20_000):
        assert needs.read(rows + end, places, TODAY) is None
    assert time.perf_counter() - start < 3


def test_amps_somebody_only_asks_for_are_nobodys_yet(engine):
    """They went to the next building that was opened once, over the permit it had."""
    asks = "my client says 3,000 amps is what he needs, no idea about the rest"
    has = "A nice building with 3,000 amps, 100% air conditioned"
    assert [engine.read(t)["theirs"] for t in (asks, has)] == [False, True]


def test_land_and_other_countries(places, engine):
    assert needs.read("They want 10 acres in Reno for a plant and 5 MW", places, TODAY)["land"]
    with pytest.raises(NotCovered):
        engine.read("We need 100,000 SF in Toronto, ON with 2,000 amps")


def test_the_engine_hands_it_on(engine):
    read = engine.read(LETTER)
    assert read["by"] == "need" and read["need"]["wants"] == "4,000 amps" and read["buildings"] == []


@pytest.mark.parametrize(
    "said,town",
    [("DFW", "Irving"), ("Inland Empire", "Ontario"), ("the twin cities", "Minneapolis"), ("NoVA", "Chantilly")],
)
def test_a_market_is_a_place(places, said, town):
    first = places.search(said)[0]
    assert first["label"].startswith(town) and first["sub"].startswith("The middle of")


@pytest.mark.parametrize(
    "text,kind",
    [
        ("My client Birch Foods needs 120,000 - 150,000 sf of cold storage near Dallas, TX", "coldstore"),
        ("Birch Electronics needs a 150,000 sf distribution warehouse with robots in Reno, NV", "warehouse"),
        ("Birch Metals needs 150,000 sf for a robotic warehouse in Reno, NV", "warehouse"),
        ("Birch Auto Parts needs a 150,000 sf automated warehouse in Reno, NV", "warehouse"),
        ("Birch Foods needs 150,000 sf in Reno, NV", "food"),
        ("Birch Foods needs a 150,000 sf building in Reno, NV for production and warehouse", "food"),
        ("A food manufacturer needs 150,000 sf in Reno, NV", "food"),
        ("Client: Acorn Cold Storage\nSize: 150,000 SF\nUse: food processing plant\nWhere: Reno, NV", "food"),
    ],
)
def test_a_companys_name_only_counts_when_nothing_else_says_it(places, text, kind):
    assert needs.read(text, places, TODAY)["kind"] == kind
