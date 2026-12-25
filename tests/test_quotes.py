"""What a record says is quoted in its own numbers, and every page counts the same power the same way."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from poprocks import listing, needs
from poprocks.api import create
from poprocks.service import asked

# Buildings with a permit for the whole of them, and what it says
AT_208 = {"lon": -87.72644, "lat": 41.89055}  # 4,000 amps at 208 volts
EXACT = {"lon": -87.7369, "lat": 41.89026}  # 1,200 amps at 208 volts
SILENT = {"lon": -97.73265, "lat": 30.20835}  # 1,600 amps, without the volts
IN_KVA = {"lon": -85.94068, "lat": 37.67297}  # a power contract for 3,500 kVA


@pytest.fixture(scope="module")
def web():
    with TestClient(create(), base_url="http://127.0.0.1:47615") as client:
        yield lambda **q: client.get("/api/building", params={"kind": "robotics", **q}).json()


def letters(page):
    return {a["who"]: a["letter"] for a in page["call"]["ask"]}


def test_a_building_with_just_what_they_ask_for_has_all_of_it(web):
    """1,200 amps at 208 volts were rounded to 500 at 480, and then fell 20 short of themselves."""
    for volts in (208, 240, 480, 12470):
        page = web(**EXACT, wants="1,200 amps at 208 volts", volts=volts)
        assert page["service"]["says"] == "All" and page["service"]["short_amps"] == 0 and not page["fixes"]
    assert web(**EXACT, wants="1,300 amps at 208 volts")["service"]["says"] == "92%"


def test_letters_quote_the_permit_and_not_what_it_comes_to(web):
    for volts in (208, 480):
        sent = letters(web(**AT_208, volts=volts))
        assert "The city's permit says 4,000 amps at 208 volts." in sent["landlord"]
        assert "The building has 4,000 amps at 208 volts by its city permit." in sent["utility"]
    sent = letters(web(**SILENT))
    assert "The city's permit says 1,600 amps." in sent["landlord"]
    assert "The building has 1,600 amps by its city permit, which gives no volts." in sent["utility"]


def test_lists_name_what_the_paper_says_when_it_is_another_number(web):
    paper = lambda at, **q: web(**at, **q)["service"]["paper"]
    assert paper(AT_208) == " for 4,000 amps at 208 volts" and paper(AT_208, volts=208) == ""
    assert paper(SILENT) == " that gives no volts"
    assert paper(SILENT, volts=208) == " for 1,600 amps, with no volts given"
    assert paper(IN_KVA) == " for 3,500 kVA"


def test_a_kva_is_as_many_amps_on_both_sides(web):
    read = listing.read("12 Main Street, Dayton, OH\n200,000 SF\n2,500 kVA transformer")
    assert read["amps"] == pytest.approx(asked("2,500 kVA").amps, abs=5)
    page = web(**IN_KVA, wants="3,500 kVA")
    assert page["service"]["says"] == "All"
    assert page["answer"]["why"].startswith(
        "Its 2023 contract with the utility is for 3,500 kVA. That is 4,210 amps at 480 volts. "
        "Your client asks for 3,500 kVA, which is 4,210 amps at 480 volts."
    )
    assert web(**IN_KVA, wants="4,200 kVA")["service"]["says"] == "83%"


def test_amps_name_their_volts_when_two_are_on_the_page(web):
    plain = {"lon": -117.74146, "lat": 34.02067}
    first = lambda **q: web(**plain, **q)["answer"]["why"].split(", from")[0]
    assert first(wants="4,000 amps").endswith("8,200 amps")
    assert first(wants="1,200 amps at 208 volts").endswith("8,200 amps at 480 volts")
    lease = web(lon=-85.70523, lat=38.1202, space=80_000, wants="2,500 kVA")["fixes"][0]["text"]
    assert "a lease that promises this space about 2,700 amps at 480 volts, which is all there is to spare." in lease


def test_megawatts_are_said_once_to_the_utility(web):
    sent = letters(web(**AT_208, wants="9 MW"))["utility"]
    assert "We expect it to draw up to 9 MW, which is what they asked for. The building has" in sent


BOX = {
    "4000": "4,000 amps",
    "4 000 amps": "4,000 amps",
    "2,5 MW": "2.5 MW",
    "0,75 MW": "0.75 MW",
    "1 200 amps": "1,200 amps",
    "2 200 amp services": "400 amps",
    "between 2,000 and 3,000 amps": "2,000 amps",
    "3-4k amps": "3,000 amps",
    "two 2000A services at 208": "4,000 amps at 208 volts",
    "2 services 2000 amps each": "4,000 amps",
    "12 x 2000 amps": "24,000 amps",
    "2 x 2500 kVA": "5,000 kVA",
    "two 2500 kVA transformers": "5,000 kVA",
    "2.5 MVA": "2.5 MVA",
    "200 amps at 12470": "200 amps at 12,470 volts",
    "800 amps at 13.8 kV": "800 amps at 13,800 volts",
    "1,200 amps on 208": "1,200 amps at 208 volts",
    "1200A, 120/208V": "1,200 amps at 208 volts",
    "2000 amps on 50,000 sf": "2,000 amps",
    "4000 amps 480/277": "4,000 amps",
    "-3 MW": None,
    "-4000": None,
    "4.000 amps": None,
    "20": None,
    "lots": None,
}


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_the_box_for_what_they_ask_for():
    """The box is read in the window, by web/src/format.ts."""
    path = Path(__file__).parents[1] / "web" / "src" / "format.ts"
    code = f"""import {{ asService }} from {json.dumps(path.as_uri())};
console.log(JSON.stringify({json.dumps(list(BOX))}.map(asService)));"""
    run = subprocess.run(
        ["node", "--experimental-strip-types", "--input-type=module", "-e", code], capture_output=True, text=True
    )
    assert run.returncode == 0, run.stderr
    assert dict(zip(BOX, json.loads(run.stdout))) == BOX


@pytest.mark.parametrize(
    "text, said",
    [
        ("Need two 2000A services at 208 for a robot warehouse in Dallas", "4,000 amps at 208 volts"),
        ("Need 2 services 2000 amps each in Dallas", "4,000 amps"),
        ("Client wants 1,200 amps on 208 in Dallas", "1,200 amps at 208 volts"),
        ("Client wants 200 amps at 12470 in Dallas", "200 amps at 12,470 volts"),
        ("Need 4,000 amps at 480 Main Street", "4,000 amps"),
    ],
)
def test_an_email_reads_the_same_ways_of_saying_it(text, said):
    assert str(needs.powers_in(text)[0][2]) == said
