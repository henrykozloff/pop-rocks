"""Listings that fresh readers got a wrong answer out of just before the release. Each one is ordinary broker wording."""

import pytest

from poprocks import listing, roster

AT = "5315 W 74th St\nIndianapolis, IN 46268\n"


def said(text: str) -> dict:
    return listing.read(roster.tidy(text))


def rows(text: str) -> list[tuple]:
    return [(r["street"], r["suite"], r["sqft"], r["amps"]) for r in roster.read(text)["rows"]]


@pytest.mark.parametrize(
    "words, amps, volts",
    [
        ("2,000-amp 480-volt 3-phase service", 2000, 480),
        ("800-amp 208-volt 3-phase power", 800, 208),
        ("1,600-amp 480-volt 60-hertz service", 1600, 480),
        ("(2) 2,000-amp 480-volt 3-phase services", 4000, 480),
        ("2,000+ amps 480 volt 3 phase", 2000, 480),
        ("2,000 +/- AMPS 480 VOLTS 3 PHASE", 2000, 480),
        ("2,000± amps 480 volts 3 phase", 2000, 480),
        ("Heavy power: 3,000-amp 480-volt 3-phase", 3000, 480),
        ("Amps 2,000 Volts 480 Phase 3", 2000, 480),
        ("Power - Amps 2,000 Volts 480", 2000, 480),
    ],
)
def test_volts_right_behind_the_amps_are_never_the_amps(words, amps, volts):
    told = said(f"{AT}291,300 SF warehouse. {words}. ESFR sprinklers.")
    assert (told["amps"], told["volts"]) == (amps, volts)


@pytest.mark.parametrize(
    "words, amps",
    [
        ("Electrical capacity: 3,000 amps, 277/480V. Office panel 200 amps.", 3000),
        ("Power capacity of 3,000 amps, distributed through 400 amp panels", 3000),
        ("Electrical service sized for 3,000 amps with 400 amp distribution panels", 3000),
        ("Electrical service capacity of 2,500 amps; each suite has 400 amps", 2500),
        ("1,200 amps with infrastructure for 4,000 amps", 1200),
        ("Existing 1,200 amps. Infrastructure for 4,000 amps.", 1200),
    ],
)
def test_a_small_panel_never_takes_the_place_of_the_service(words, amps):
    assert said(f"{AT}291,300 SF\n{words}")["amps"] == amps


@pytest.mark.parametrize("over", ["", "On Tue, Dec 1, 2026 at 9:14 AM Marcy Reed wrote:\n"])
def test_a_quoted_listing_keeps_its_volts_and_its_suite(over):
    quoted = lambda text: over + "\n".join(f"> {line}" for line in text.splitlines())
    told = said(quoted(f"{AT}291,300 SF\n3,000 amps\n208 volts"))
    assert (told["amps"], told["volts"]) == (3000, 208)
    told = said(quoted(f"{AT}291,300 SF\nBuilding power: 3,000 amps\nTenant power: 600 amps"))
    assert (told["amps"], told["own"]) == (3000, 600)


def test_the_newest_message_still_wins():
    assert said(f"> It is 1,200 amps\n>> {AT}>> 291,300 SF\n>> 3,000 amps")["amps"] == 1200


def test_a_number_can_stand_over_its_own_words():
    assert said(f"{AT}291,300\nSF for Lease\n3,000 amps")["sqft"] == 291_300
    told = said(f"{AT}±60,000\nSF Available\n32'\nClear Height\n291,300 SF building")
    assert (told["sqft"], told["space"]) == (291_300, 60_000)
    told = said(f"{AT}120,000\nSF Available\n2,000\namps")
    assert (told["sqft"], told["amps"]) == (120_000, 2000)
    assert said(f"{AT}SF Available: 60,000\n3,000 amps")["sqft"] == 60_000  # and the ZIP code isn't a size


@pytest.mark.parametrize(
    "names, one, two",
    [
        ("SF\tPower", "60,000\t1,200 amps", "80,000\t1,600 amps"),
        ("SF\tAmps", "60,000\t1200A", "80,000\t1,600"),
        ("SF\tElectrical", "60,000\t1,200 amps, 480V", "80,000\t1,600 amps, 480V"),
        ("SF\tVolts\tAmps", "60,000\t480\t1,200", "80,000\t480\t1,600"),
    ],
)
def test_a_table_of_suites_keeps_its_amps(names, one, two):
    text = f"{AT}291,300 SF building\nSuite\t{names}\n100\t{one}\n200\t{two}"
    assert [(suite, amps) for _, suite, _, amps in rows(text)] == [("Suite 100", 1200), ("Suite 200", 1600)]
    assert [r["space"] for r in roster.read(text)["rows"]] == [60_000, 80_000]


def test_a_table_of_suites_keeps_its_volts():
    text = f"{AT}Suite\tSF\tVolts\tAmps\n100\t60,000\t208\t800\n200\t50,000\t208\t800A"
    assert [(r["amps"], r["volts"]) for r in roster.read(text)["rows"]] == [(800, 208), (800, 208)]


SEVERAL = [
    "Hey, two in Columbus. First is 2400 Spiegel Drive, Columbus, OH 43125, 332,300 SF with 3,000 amps at 480 volts, 32' "
    "clear. Next would be 4555 Creekside Parkway in Obetz, OH (451,200 SF, 4000A 480/277v, ESFR).",
    "2400 Spiegel Drive, Columbus, OH, 332,300 SF, 3,000 amps; 4555 Creekside Parkway, Obetz, OH, 451,200 SF, 4,000 amps",
    "I have 2400 Spiegel Drive, Columbus, OH with 332,300 SF and 3,000 amps and 4555 Creekside Parkway, Obetz, OH with "
    "451,200 SF and 4,000 amps",
    "1) 2400 Spiegel Drive, Columbus, OH, 332,300 SF, 3,000 amps 2) 4555 Creekside Parkway, Obetz, OH, 451,200 SF, 4,000 amps",
    "332,300 SF at 2400 Spiegel Drive, Columbus, OH with 3,000 amps. 451,200 SF at 4555 Creekside Parkway, Obetz, OH with "
    "4,000 amps.",
]


@pytest.mark.parametrize("text", SEVERAL)
def test_every_building_in_one_paragraph_keeps_its_own_amps(text):
    assert not roster.is_one(text)
    assert [(street, sqft, amps) for street, _, sqft, amps in rows(text)] == [
        ("2400 Spiegel Drive", 332_300, 3000),
        ("4555 Creekside Parkway", 451_200, 4000),
    ]


@pytest.mark.parametrize(
    "suites",
    [
        "\n2 spaces available:\nSuite A - 40,000 SF - 400 amps 480V\nSuite B - 60,000 SF - 1,200 amps 480V",
        "\nSuite A is 40,000 SF with 400 amps. Suite B is 60,000 SF with 1,200 amps.",
        ". Suite A is 40,000 SF with 400 amps. Suite B is 60,000 SF with 1,200 amps.",
    ],
)
def test_a_flyer_with_two_suites_never_mixes_them(suites):
    text = f"3225 Roy Orr Blvd, Grand Prairie, TX 75050{suites}"
    assert not roster.is_one(text)
    assert [row[1:] for row in rows(text)] == [("Suite A", 40_000, 400), ("Suite B", 60_000, 1200)]


def test_one_building_and_its_broker_stay_one():
    text = "5315 W 74th St, Indianapolis, IN, 291,300 SF, 3,000 amps. Call Jane at 100 Main Street, Indianapolis, IN (317) 555-1212."
    assert roster.is_one(text) and said(text)["amps"] == 3000


def test_a_list_in_small_letters_keeps_its_farm_roads():
    text = "12601 farm to market 1472, laredo, tx, 108,500 sf, 2,000 amps\n12950 farm to market 1641, forney, tx, 150,000 sf, 1,600 amps"
    assert [row[2:] for row in rows(text)] == [(108_500, 2000), (150_000, 1600)]
    for street in ("2116 gulf to bay blvd", "5020 glades cut off rd", "332 lane avenue"):
        assert roster.is_street(street)
    assert not roster.is_street("4 lane road", " frontage")


@pytest.mark.parametrize(
    "words, amps",
    [
        ("175,700 SF warehouse space for lease. 2,000 amps, 480V.", 2000),
        ("175,700 SF space for lease with 2,000 amps", 2000),
        ("175,700 SF (expandable to 250,000 SF), 2,000 amps, 480V", 2000),
        ("175,700 SF | Clear Heights Up To 32' | 2,500 Amps | 24 Docks", 2500),
        ("28' clear | additional trailer parking | 2,500 amps 480V", 2500),
        ("Landlord will provide new LED lighting. 2,500 amps/480V in place.", 2500),
        ("up to 24 docks, 28' clear, 2,500 amps", 2500),
        ("with expansion potential, 2,500 amps", 2500),
        ("1,200A, exp. to 4,000A", 1200),
        ("Up to 4,000 amps", None),
        ("Power can be upgraded to 4,000 amps", None),
        ("Proposed - 4,000 amps", None),
        ("Future power, 4,000 amps", None),
        ("Room for 4,000 amps", None),
        ("Additional service available, 4,000 amps", None),
    ],
)
def test_words_about_the_future_only_reach_the_power_they_are_about(words, amps):
    assert listing.newest(words)["amps"] == amps


@pytest.mark.parametrize(
    "words, amps",
    [
        ("Dual feed 4,000 amps, 480V", 4000),
        ("2 services - 4,000 amps total, 480V", 4000),
        ("Two 2,000 amp services totaling 4,000 amps", 4000),
        ("Dual feeds, 2,000 amps each", 4000),
        ("Two (2) separate 2,000 amp services", 4000),
        ("2 meters - 1,600 amps each, 277/480V", 3200),
        ("Two 480-volt, 2,000-amp services", 4000),
        ("2 services - 1,200A & 2,000A, 480V", 3200),
        ("(2) 2,000A + 1,200A", 5200),
        ("4,000A main switchgear, 480/277V\n(3) 1,600A bus ducts throughout plant", 4000),
    ],
)
def test_several_services_add_up_and_a_total_is_not_counted_twice(words, amps):
    assert listing.newest(words)["amps"] == amps


@pytest.mark.parametrize(
    "words, amps, each",
    [
        ("Each suite has 400 amps of 277/480V 3-phase power.", None, 400),
        ("600 amps per suite, 277/480V", None, 600),
        ("Power: 400 amps/unit", None, 400),
        ("200 amps, 3-phase per unit", None, 200),
        ("4 units, 400 amps per unit, 480V", 1600, None),
        ("4 suites with 600 amps each", 2400, None),
        ("2,500 amps; each suite has 400 amps", 2500, None),
    ],
)
def test_the_amps_of_one_suite_are_never_the_whole_building(words, amps, each):
    told = listing.newest(words)  # `each` is there when one suite's is all it says
    assert (told["amps"], told["each"]) == (amps, each)


@pytest.mark.parametrize(
    "words, amps, volts",
    [
        ("800 amps, 120/208V (480V available from utility)", 800, 208),
        ("1,600 amps 208V 3 phase. 480V possible", 1600, 208),
        ("2,000 amps 240V 3-phase (no 480V)", 2000, 240),
        ("3,000 amps at 208V w/ step-up transformer to 480V", 3000, 208),
        ("Power: 1,200A 277/480V & 2,000A 120/208V", 1200, 480),
        ("2,000A @ 120/208V, 1,200A @ 277/480V", 1200, 480),
        ("2,000 amps, 480V available", 2000, 480),
    ],
)
def test_amps_keep_their_own_volts(words, amps, volts):
    told = listing.newest(words)
    assert (told["amps"], told["volts"]) == (amps, volts)


@pytest.mark.parametrize(
    "words, amps",
    [
        ("Does this one have 3,000 amps?\n\nFrom: Dana Smith <d@example.com>\n\n175,700 SF, 1,200 amps 480V", 1200),
        ("They're running about 1,800 amps today in their current building.\n\nFrom: Dana\n\n2,500 amps 480V", 2500),
        ("Is 1,200 amps enough for robots?", 1200),
        ("175,700 SF. Peak demand 850 kW", None),
        ("Average usage 400 kW", None),
    ],
)
def test_what_somebody_asks_or_uses_is_not_what_the_building_has(words, amps):
    assert listing.newest(words)["amps"] == amps


@pytest.mark.parametrize(
    "words, sqft",
    [
        ("175,700-square-foot warehouse", 175_700),
        ("175,700-SF distribution center", 175_700),
        ("175,700 sq/ft", 175_700),
        ("175,700 GSF", 175_700),
        ("90,000 SF available in a 175,700 SF building", 175_700),
    ],
)
def test_a_size_reads_in_every_common_spelling(words, sqft):
    assert said(f"{AT}{words}. 2,000 amps 480V.")["sqft"] == sqft
