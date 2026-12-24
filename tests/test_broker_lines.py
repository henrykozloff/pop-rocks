"""Lines a broker writes around the numbers, put into every kind of list. None of them may change what a building has.

A rule that reads one more kind of list easily breaks an ordinary one, so new rules in listing.py, roster.py and places.py
have to get past this first."""

import pytest

from poprocks import roster

BUILDINGS = [
    ("6207 Cajon Blvd", "San Bernardino, CA", 830750, 4000),
    ("10202 Miller Road", "Dallas, TX", 119800, 2500),
    ("4000 Airport Rd", "Memphis, TN", 211000, 1600),
]
LISTS = {
    "one line each": lambda street, town, sqft, amps: [f"{street}, {town}, {sqft:,} SF, {amps:,} amps"],
    "a line each": lambda street, town, sqft, amps: [f"{street}, {town}", f"{sqft:,} SF", f"{amps:,} amps"],
    "the town under it": lambda street, town, sqft, amps: [street, town, f"{sqft:,} SF, {amps:,} amps"],
    "labels": lambda street, town, sqft, amps: [
        f"{street}, {town}",
        f"Building size: {sqft:,} SF",
        f"Power: {amps:,} amps",
    ],
    "a name over it": lambda street, town, sqft, amps: [
        "Gateway Center",
        f"{street}, {town}",
        f"{sqft:,} SF",
        f"{amps:,} amps",
    ],
}
LINES = """
Exit 8 New Jersey Turnpike
5 to 10 minutes from the turnpike
Exit 45 I-35
24 month path to delivery
2027 VIA SUBLEASE
1 hour to Casper WY
Office: 8,500 SF
Office SF: 6,500
Office: 5%
(office 8,500 SF)
8,500 SF office
Includes 8,500 SF of office
8,500 SF of two-story office
Office/mezzanine: 4,200 SF
Mezzanine: 4,200 SF
Office area 3,000 SF, shop area 2,000 SF
backup service 4,000 amps
Backup generator: 2,000 amps
Suite 200 Gateway Plaza
Building 100 Gateway Plaza
Phase 2 I-20
Lot 4 Turnpike
2026 I-35 Corridor
TOUR DEC 28 VIA ZOOM
Tour December 28 via Zoom
36 clear height
36' clear
2024 Construction
2024 construction
2027 Availability
12 Industrial Properties
2008 vintage
Tenant: XPO Logistics, Greenwich, CT
Leased to Acme Corp, Tulsa, OK
Power by MLGW, Memphis, TN
Drive times to Dallas, TX: 20 minutes
Owner: Prologis, San Francisco, CA
Contact Dana at 214 555 0100
Dana Smith
Senior Vice President
dana@example.com
214-555-0100
www.example.com/listing/200000
Asking $0.95/SF NNN
$12,500,000
Sale price: $12.5M ($85/SF)
12 acres
12.5 acres of land
543,000 SF of land
Lot size: 543,000 SF
40 dock doors, 4 drive-ins
185' truck court
40 x 50 column spacing
52' x 60' bays
ESFR sprinklers
T5 lighting
LED lighting on 200 amp panels
400 trailer stalls
220 car parks
Parking: 220
Built 1998
Year built: 1998, renovated 2019
Zoned M-1
Zoning: IL, industrial light
Rail served by BNSF
Near I-10 and Loop 410
Minutes from DFW Airport
2 miles to I-35
2 miles from I-95, exit 13A
0.5 miles north of Hwy 281
Corner of Main St and 5th Ave
Frontage on E 14th Mile Rd
Cross streets: Haven Ave and Philadelphia St
Hi-bay, fully air conditioned
On-site parking
OR BEST OFFER
IN THE HEART OF THE AIRPORT SUBMARKET
Divisible to 50,000 SF
Can expand to 400,000 SF
Expandable by 100,000 SF
Upgradable to 6,000 amps
Can upgrade to 6,000 amps
Available now
Available June 2027
Available: 1/1/2027
Lease expires December 2031
Sublease through 2029
Sublease from Walmart, Bentonville, AR
Class A
Clear height: 36
Dock doors: 40
Dock High: 40
County: Dallas
Submarket: Great Southwest
Market: Inland Empire West
Class A building in Inland Empire West
Property ID: 442211
Listing ID 12345678
APN 0211-281-55
MLS# 1234567
Opportunity zone
Foreign trade zone 39
Prologis Park
Gateway Center
Building C
Building 3
Warehouse
Industrial / Flex
Freestanding warehouse
Cross dock
Notes: roof replaced 2021
480 VIA PAD MOUNT TRANSFORMER
480 V, 3 phase
480/277V 3 phase
2 transformers at 1,500 kVA
Switchgear by Eaton, Cleveland, OH
Heavy power
Power to be verified by tenant
Freezer space, 40 F
Temperature controlled
Fully sprinklered
100% HVAC
100% leased
5% office
10% office finish
Two story office
Taxes: $1.12/SF
CAM: $0.35 PSF
NNN: $2.50
Photos attached
See flyer
Click here for brochure
Status: Active
New to market
Price reduced
Tour by appointment only
Call for details
Do not disturb tenant
Traffic count 45,000 VPD
Population within 5 miles: 210,000
Labor: 40,000 workers within 10 miles
Heating: gas
Water: 8 inch main
Sewer: city
Fiber: AT&T
Crane: 10 ton bridge crane
Two 5-ton cranes
Skylights
Fenced and paved
Secured yard
Yard: 2 acres
Trailer storage
Outside storage permitted
Highway 80 frontage
Interstate 80 access
I-80 frontage
Broadway corridor
Just off Broadway
1 block to Broadway
3 miles to Port of Oakland
45 minutes to Port of LA
10 min to Ontario Airport
15 miles to Mexico
20 miles to Canada
Near Hawaii Ave
Will divide
Owner/user opportunity
Investment sale
Fee simple
Ground lease
Built to suit
Under construction
Delivering Q3 2027
Q3 2027
December 2026
12/20/2026
Page 2 of 5
---
***
FOR LEASE
FOR SALE
FOR LEASE OR SALE
For Lease
Price upon request
Negotiable
TBD
N/A
Vacant
Occupied
Lot size: 5 acres
Site: 12 acres
Land area 12 acres
Parcel: 0211-281-55
Yard space available
Land: 543,000 SF
Expandable to 400,000 SF
Expandable up to 400,000 SF
Expandable building
Expansion potential of 100,000 SF
Can be expanded to 400,000 SF
Expanded in 2019
Building can be expanded by another 100,000 SF
Site of former Sears warehouse
Listing ID: 44221
MLS ID #44221
Cap rate: 6.2%
NOI: $1,200,000
Lease rate: $0.95/SF/Mo
$9.50 PSF NNN
Rent: $113,810 per month
14 miles southeast of downtown Dallas, TX
Close to Memphis, TN and West Memphis, AR
Mon to Fri 9 to 5
24/7 access
24 hour security
1 of 3 buildings in the park
Part of a 3 building, 1,200,000 SF park
Within a 1,200,000 SF business park
Bldg 3 of 5
Unit A
Units A-D
Suite 100
Ste 200
Floor 1
1st floor
2 floors
Floors: 2
1 story
Tilt-up concrete
TPO roof 2021
Bay size 50 x 52
Speed bay 60 ft
Slab 7 in reinforced
Slab 7" 4,000 PSI
4,000 PSI slab
2,000 gallon tank
480 dock positions
208/120V
120/208 volts
400 amps per bay
Each unit has 200 amps
3 meters
Utility: SCE
Electric: Entergy
Substation on site
Solar: 1 MW rooftop
Solar ready
1 MW solar on roof
EV chargers: 20 at 40 amps
20 EV chargers at 48 amps
2 MW backup generator
500 kW generator
Battery storage 1 MWh
""".strip().split("\n")


@pytest.mark.parametrize("gap", ["\n", "\n\n"])
@pytest.mark.parametrize("kind", LISTS)
def test_a_line_about_something_else_changes_nothing(kind, gap):
    want = [(street, sqft, amps) for street, _, sqft, amps in BUILDINGS]
    parts = [LISTS[kind](*b) for b in BUILDINGS]
    if kind in ("the town under it", "a name over it") and gap == "\n":
        pytest.skip("With nothing between the buildings, a line under one could as well be over the next")
    wrong = []
    for at in range(len(parts[0]) + 1):
        for said in LINES:
            text = gap.join("\n".join([*p[:at], said, *p[at:]]) for p in parts)
            if [(r["street"], r["sqft"], r["amps"]) for r in roster.read(text)["rows"]] != want:
                wrong.append((at, said))
    assert not wrong
