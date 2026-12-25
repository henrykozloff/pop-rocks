"""The web API, end to end on the real data."""

import csv
import io
import json

import pytest
import shapely
from fastapi.testclient import TestClient

from poprocks.api import create
from poprocks.engine import Engine
from poprocks.power import fmt_mw


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    with TestClient(create(), base_url="http://127.0.0.1:47615") as client:
        yield client


def test_the_first_screen_has_what_it_needs(web):
    start = web.get("/api/start").json()
    assert (
        start["sites"] == 9000
        and any(p["id"] == start["default"]["kind"] for p in start["plants"])
        and start["wait"]["url"].startswith("https://")
    )


def test_a_listed_site_reports_in_full(web):
    top = web.get("/api/scout", params={"kind": "robotics", "sqft": 1_000_000}).json()["picks"][0]
    site = web.get("/api/site", params={"id": top["id"], "kind": "robotics", "sqft": 1_000_000}).json()
    # The list and the report must never disagree
    assert (site["score"], site["answer"]["level"]) == (top["score"], top["level"])
    assert site["around"]["ground"] and site["energy"]["cases"]["both"]
    text = json.dumps(site)
    assert "NaN" not in text and "null null" not in text
    for group in site["groups"]:
        for row in group["rows"]:
            assert row["source"] or row["value"] == "Not in our data", row


def test_any_spot_in_the_country_can_be_checked(web):
    land = web.get("/api/site", params={"lon": -81.69, "lat": 41.3, "kind": "robotics"}).json()
    assert land["name"].endswith("OH")
    assert f"We expect it to draw up to {fmt_mw(land['mw'])}." in land["call"]["ask"][0]["letter"]


@pytest.mark.parametrize("spot", [(-150.0, 61.2), (-60.0, 35.0), (2.3, 48.8)])
def test_spots_outside_the_map_say_so(web, spot):
    r = web.get("/api/site", params={"lon": spot[0], "lat": spot[1]})
    assert r.status_code == 404 and "lower 48" in r.json()["detail"]


def test_a_missing_site_and_a_missing_spot(web):
    assert web.get("/api/site", params={"id": 10**9}).status_code == 404
    assert web.get("/api/site").status_code == 422


def test_the_csv_matches_the_list(web):
    picks = web.get("/api/scout").json()["picks"]
    rows = list(csv.DictReader(io.StringIO(web.get("/api/scout.csv").text)))
    assert [r["Place"] for r in rows] == [p["name"] for p in picks]
    assert all(r["Flood"] and r["Zoning"] for r in rows)


def test_saving_and_forgetting(web):
    row = {
        "name": "Test field",
        "lon": -99.0,
        "lat": 40.7,
        "site": None,
        "kind": "robotics",
        "sqft": 500_000,
        "mw": 3.0,
        "own_mw": True,
        "score": 80,
        "level": "yes",
    }
    kept = web.post("/api/saved", json=row).json()
    assert (kept[0]["name"], kept[0]["own_mw"]) == ("Test field", True)
    assert web.delete(f"/api/saved/{kept[0]['id']}").json() == []


def test_a_tenant_can_take_part_of_a_building(web):
    """Their share of the amps comes with them, and the rest of the building stands beside them in the drawing."""
    at = {"lon": -117.28062, "lat": 33.90403, "kind": "robotics"}
    whole = web.get("/api/building", params=at).json()
    part = web.get("/api/building", params={**at, "space": 100_000}).json()
    assert part["sqft"] == 100_000 and part["building"]["sqft"] == whole["building"]["sqft"] == 581_500
    assert part["service"]["amps"] == round(whole["service"]["amps"] * 100_000 / 581_500 / 10) * 10
    floor = lambda b: shapely.Polygon(b["layout"]["outline"]).area * 10.7639
    assert floor(part) == pytest.approx(100_000, rel=0.03)
    assert len(part["around"]["buildings"]) >= 1
    landlord = next(g["ask"] for g in part["call"]["ask"] if g["who"] == "landlord")
    assert "promise this space" in landlord[0] and "promise" not in " ".join(
        sum((g["ask"] for g in whole["call"]["ask"]), [])
    )
    too_big = web.get("/api/building", params={**at, "space": 5_000_000}).json()
    assert too_big["building"]["space"] is None and too_big["service"] == whole["service"]


def test_the_guess_says_how_unsure_it_is(web):
    at = {"lon": -117.28062, "lat": 33.90403, "kind": "robotics"}
    s = web.get("/api/building", params=at).json()["service"]
    low, high = s["ifs"]
    assert (low["amps"], high["amps"]) == (s["amps"] / 2, s["amps"] * 2) and low["share"] < s["share"] < high["share"]
    assert web.get("/api/building", params={**at, "amps": 4000}).json()["service"]["ifs"] == []


def test_a_wrong_number_leads_to_the_closest_one(web):
    found = web.get("/api/search", params={"q": "4120 E Mission Blvd, Ontario, CA"}).json()
    assert found[0]["label"].startswith("4100 E Mission") and found[0]["sub"].startswith("Closest number")


def test_saved_buildings_side_by_side(web):
    """All of them run the same thing, the easiest first, and one that was saved twice shows once with its real amps."""
    spots = [(-117.58144, 33.87937, None), (-96.75299, 32.91133, None), (-96.75299, 32.91133, 5_000)]
    for lon, lat, amps in spots:
        b = web.get("/api/building", params={"lon": lon, "lat": lat}).json()
        row = {k: b[k] for k in ("name", "lon", "lat", "kind", "sqft", "mw", "own_mw", "score")}
        web.post(
            "/api/saved", json={**row, "site": None, "level": "yes", "building": True, "amps": amps, "volts": None}
        )
    found = web.get("/api/compare", params={"kind": "electronics"}).json()
    assert [f["name"] for f in found] == ["301 S Lincoln Ave", "12500 Ti Boulevard"]
    corona, dallas = found
    assert dallas["amps"] == 5_000 and dallas["service"]["known"] and len(dallas["ids"]) == 2
    assert corona["service"]["share"] > dallas["service"]["share"] and dallas["outside"]["level"] == "yes"
    for s in web.get("/api/saved").json():
        web.delete(f"/api/saved/{s['id']}")
    assert web.get("/api/compare").json() == []


def test_a_pasted_listing_finds_its_building(web):
    """By its address, or by its size when the map has no address for it. The broker's own address doesn't count."""
    ends = "Call the broker at 100 Main Street, Suite 200."
    read = lambda text: web.post("/api/read", json={"text": f"FOR LEASE. {text} {ends}"}).json()
    got = read("6207 Cajon Boulevard, San Bernardino, CA. 830,750 SF. Power: 4,000 amp, 480/277v.")
    assert (got["amps"], got["volts"], got["by"]) == (4000, 480, "address")
    assert [b["label"] for b in got["buildings"]] == ["6207 Cajon Blvd, San Bernardino, CA"]
    got = read("1702 Springdale Drive, Clinton, SC 29325. 566,479 SF.")
    assert got["amps"] is None and got["by"] == "size" and "Clinton" in got["buildings"][0]["label"]
    assert read("Nothing to see.")["buildings"] == []


def test_a_space_opens_with_its_own_amps_unless_the_listing_is_about_the_building(web):
    read = lambda text: web.post("/api/read", json={"text": f"14600 Innovation Dr, Riverside, CA 92518\n{text}"}).json()
    whole = read("Available space: 100,000 SF\nBuilding size: 581,500 SF\n4,000 amps")
    assert (whole["space"], whole["amps"], whole["main"]) == (100_000, None, 4000)
    suite = read("100,000 SF for lease\n1,200 amps")
    assert (suite["space"], suite["amps"], suite["main"]) == (100_000, 1200, None)


def test_the_map_and_the_list_agree(web):
    """The dots answer with one digit a site. They have to match the ranking digit for digit."""
    ask = {"kind": "cells", "sqft": 2_000_000, "states": "OH,IN"}
    ids, check, found = (
        web.get("/api/sites").json()["ids"],
        web.get("/api/check", params=ask).json(),
        web.get("/api/scout", params=ask).json(),
    )
    assert len(check["levels"]) == len(ids) == 9000
    assert [check[k] for k in ("checked", "room", "powered")] == [found[k] for k in ("checked", "room", "powered")]
    level = dict(zip(ids, check["levels"]))
    assert {level[p["id"]] for p in found["picks"]} <= {"3", "4"}
    assert {p["state"] for p in found["picks"]} == {"OH", "IN"}


def test_a_plant_nobody_knows(web):
    r = web.get("/api/check", params={"kind": "rockets"})
    assert r.status_code == 422 and "rockets" in r.json()["detail"]


def test_a_saved_site_that_left_the_list_still_opens(web):
    r = web.get("/api/site", params={"id": 10**9, "lon": -81.69, "lat": 41.3})
    assert r.status_code == 200 and r.json()["id"] is None


def test_other_sites_cannot_reach_in(web):
    assert web.get("/api/start", headers={"host": "evil.example"}).status_code == 400


def test_only_the_app_itself_gets_answers(web):
    """Another web page can link to a building, and can't read what is saved or show the app inside itself."""
    other = {"sec-fetch-site": "cross-site"}
    assert web.get("/api/saved", headers={**other, "sec-fetch-dest": "empty"}).status_code == 403
    assert web.get("/api/start", headers={**other, "sec-fetch-dest": "document"}).status_code == 200
    assert web.get("/api/start").headers["cache-control"] == "no-cache"


def test_an_even_share_of_typed_amps_says_so_all_the_way_down(web):
    """Someone knows what the whole building has and takes a part of it. It once broke the page."""
    spot = {"lon": -117.28062, "lat": 33.90403, "space": 100_000, "main": 1200}
    for kind in ("warehouse", "food"):
        page = web.get("/api/building", params={**spot, "kind": kind}).json()
        has = page["service"]
        assert has["by"] == "share" and has["amps"] < 1200 and "lease" in has["note"]


@pytest.mark.parametrize("q", ["91-110 Hanua St, Kapolei, HI 96707", "200 Bay Street, Toronto, ON", "Anchorage, AK"])
def test_places_outside_the_lower_48_say_so(web, q):
    said = web.get("/api/search", params={"q": q})
    assert "lower 48" in said.json()["detail"], said.json()


def test_a_building_reports_in_full(web):
    spot = {"lon": -117.58144, "lat": 33.87937, "kind": "electronics"}
    site = web.get("/api/building", params=spot).json()
    assert site["name"] == "301 S Lincoln Ave" and not site["service"]["known"]
    assert len(site["layout"]["outline"]) > 4 and site["around"]["buildings"]
    typed = web.get("/api/building", params={**spot, "amps": 4000}).json()
    assert typed["service"]["known"] and typed["service"]["share"] >= site["service"]["share"]
    assert "NaN" not in json.dumps(site)


def test_a_field_is_not_a_building(web):
    assert web.get("/api/building", params={"lon": -117.0, "lat": 36.5}).status_code == 404


def test_the_map_of_floor_adds_up(web):
    sky = web.get("/api/skyline", params={"kind": "robotics"}).json()
    assert sum(sky["lit"]) == pytest.approx(sky["share"] * sum(sky["floor"]), rel=0.01)
    lit = web.get("/api/lit.bin", params={"kind": "robotics"}).content
    assert len(lit) == sum(sky["count"])


def test_easier_buildings_are_close_and_about_the_same_size(web):
    spot = {"lon": -88.0222, "lat": 41.6982, "kind": "electronics"}
    here = web.get("/api/building", params=spot).json()
    found = web.get("/api/easier", params=spot).json()
    assert found and all(b["mi"] <= 15 and 0.75 < b["sqft"] / here["sqft"] < 1.5 for b in found)
    assert web.get("/api/easier", params={"lon": -117.0, "lat": 36.5}).json() == []


def test_small_and_odd_buildings_still_open(web):
    """Stages narrower than one machine used to stop the whole report."""
    for lon, lat, kind in (
        (-118.02121, 33.72873, "metal"),
        (-103.52165, 43.94544, "robotics"),
        (-117.68451, 34.1016, "coldstore"),
        (-97.29302, 37.60284, "coldstore"),
    ):
        assert web.get("/api/building", params={"lon": lon, "lat": lat, "kind": kind}).status_code == 200


def test_the_bigger_service_is_one_you_could_order(web):
    """208 volts is swapped for 480, the size is one that is sold, and a very big load gets a feed of its own."""
    bigger = lambda **p: web.get("/api/building", params=p).json()["fixes"][1]["text"]
    low = bigger(lon=-93.27667, lat=44.99064, kind="robotics", amps=4000, volts=208)
    assert low.startswith("Ask for 4,000 amps at 480 volts, in place of the 4,000 amps at 208 volts it has.")
    assert "its own feed at a higher voltage" in bigger(lon=-90.03487, lat=34.99798, kind="chips")


def test_a_tenants_share_is_one_number_all_over_the_page(web):
    """An even share is a round number, and the advice names the same one as the answer."""
    got = web.get("/api/building", params={"lon": -93.27667, "lat": 44.99064, "kind": "food", "space": 17_777}).json()
    amps = got["service"]["amps"]
    assert amps % 10 == 0 and f"in place of the {amps:,} amps" in got["fixes"][-1]["text"]


def test_a_service_too_small_for_the_lights_says_so(web):
    got = web.get("/api/building", params={"lon": -95.53247, "lat": 29.91748, "kind": "robotics", "amps": 800}).json()
    assert got["energy"]["starved"] and "too small even for the lights" in got["answer"]["why"]


def test_a_misspelled_address_still_leads_somewhere(web):
    """To the building when a letter is off, or the closest number, or at least the town."""
    first = lambda q: (web.get("/api/search", params={"q": q}).json() or [{"label": ""}])[0]["label"]
    for typed, found in {
        "2621 Reserch Dr Corona": "2621 Research Dr, Corona, CA",
        "2623 Research Dr Corona": "2621 Research Dr, Corona, CA",
        "Research Dr Corona": "2621 Research Dr, Corona, CA",
        "Ontaro CA": "Ontario, CA",
        "Los Angelas": "Los Angeles, CA",
        "350 5th Ave New York": "New York City, NY",
        "NYC": "New York City, NY",
        "qzxv": "",
        "14449 SD Highway 169, Big Stone City, SD": "Big Stone City, SD",
        "14449 SD Highway 169, Nowheretown, SD": "South Dakota",
        "7730 Highway 72, Rogersville": "7730 Highway 72, Rogersville, AL",
    }.items():
        assert first(typed) == found, typed


@pytest.mark.parametrize(
    "typed, first",
    [
        ("500 W Main St, Columbus, OH", "Columbus, OH"),  # Alliance has one, 100 miles away
        ("500 W Main St, Columbus, OH 43215", "43215"),
        ("500 Woodlake Dr, Richmond, VA", "Richmond, VA"),
        ("2903 S Dogwood Ave, Indianapolis, IN", "Indianapolis, IN"),
        ("1200 North Main Street, Columbus, OH", "Columbus, OH"),
        ("1351 N Campus Ave, Ontario, CA", "Ontario, CA"),  # the one on the map is South
    ],
)
def test_an_address_in_another_town_is_not_the_one(web, typed, first):
    (only,) = web.get("/api/search", params={"q": typed}).json()
    assert only["label"] == first and "Address not mapped" in only["sub"]


def test_the_closest_numbers_are_in_the_town_that_was_typed(web):
    found = web.get("/api/search", params={"q": "500 Industrial Blvd, Austin, TX"}).json()
    assert found and all(p["label"].endswith("Austin, TX") for p in found)
    # None of them is the one that was typed, so each is asked about, and the town is there for when it is none of them
    assert all(
        "Closest number" in p["sub"] and p["maybe"] for p in found if p["kind"] == "building" and p["sub"][0] == "C"
    )
    assert found[0]["sub"].startswith("Closest number") and found[-1]["kind"] == "town"


def test_a_building_filed_under_the_next_town_is_offered_after_the_town(web):
    find = lambda q: web.get("/api/search", params={"q": q}).json()
    town, building = find("14305 Don Julian Road, City of Industry, CA")
    assert (town["label"], town["sub"]) == ("City of Industry, CA", "Address not mapped")
    assert building["label"] == "14305 Don Julian Road, La Puente, CA" and building["sub"].startswith(
        "In a nearby town"
    )
    # Its own ZIP code settles it
    assert find("13400 Nelson Ave, City of Industry, CA 91746, USA")[0]["label"].startswith("13400 Nelson Avenue")


@pytest.mark.parametrize(
    "text",
    [
        "450,000 SF distribution center for lease at 1 Purple Heart Lane, Memphis, TN 38118. 6,000 amps, 277/480V. "
        "Call Jane Doe, Acme Realty, 150 Peabody Place, Suite 300, Memphis, TN 38103.",
        "For lease: 190 Placid Lake Dr, Sanford, FL 32773. 400,000 SF warehouse with 5,000 amps at 480 volts.",
        "For lease: 1320 N Alliance Ave, Springfield, IL 62702. 200,000 SF warehouse with 3,000 amps at 480 volts.",
        "100 Placid Lake Dr, Sanford, NC. 60,000 SF warehouse with 2,000 amps at 480 volts.",
    ],
)
def test_a_listing_never_opens_the_office_the_neighbor_or_another_state(web, text):
    got = web.post("/api/read", json={"text": text}).json()
    wrong = "150 Peabody", "100 Placid", "1320 North Alliance"
    assert got["by"] == "size" and not [b for b in got["buildings"] if b["label"].startswith(wrong)]


def test_a_listing_for_far_more_than_the_roof_asks_first(web):
    read = lambda size: web.post("/api/read", json={"text": f"150 Peabody Place, Memphis, TN 38103. {size} SF."}).json()
    assert read("20,000")["by"] == read("150,000")["by"] == "address"  # a tenant can take a part
    got = read("900,000")
    assert got["by"] == "maybe" and got["buildings"][0]["label"] == "150 Peabody Place, Memphis, TN"


def test_a_list_takes_no_look_alike_in_the_next_town(web):
    rows = "1500 Main St,Houston,TX,77002,900000,6000\n35 Commerce Drive,Edison,NJ,,400000,2000\n"
    rows += "4343 Westpark Drive,Houston,TX,77027,91000,2000\n35 Commerce Drive,Edison,NJ,,92800,2000"
    text = f"Address,City,State,Zip,Building SF,Amps\n{rows}"
    got = {r["at"]: r for r in web.post("/api/list", json={"text": text}).json()["rows"]}
    assert [got[i]["how"] for i in range(3)] == ["town"] * 3
    # The same size settles it
    assert got[3]["how"] == "address" and "The map has it in Somerset, NJ." in got[3]["notes"]


ONTARIO = {"lon": -117.65, "lat": 34.06}


def test_a_need_finds_buildings_that_likely_run_it(web):
    found = web.get("/api/find", params={**ONTARIO, "kind": "coldstore", "need": 200_000}).json()
    assert found["checked"] > found["fit"] >= found["does"] > 100 and len(found["picks"]) == 24
    best = found["picks"][0]
    assert best["says"] == "runs" and best["level"] == "yes" and 190_000 <= best["sqft"] <= 500_000
    # A building nobody marked only comes this far up when its own records show the power
    assert not {p["use"] for p in found["picks"][:8] if p["by"] == "size"} - {"Warehouse", "Industrial", "Factory"}


@pytest.mark.parametrize("need", [100_000, 300_000])
def test_the_list_and_the_page_agree(web, need):
    """Opened from the list for the client's own square feet, a building says what its row said."""
    for row in web.get("/api/find", params={**ONTARIO, "kind": "electronics", "need": need}).json()["picks"][::4]:
        space = need if row["sqft"] > need else None
        at = {k: v for k, v in dict(lon=row["lon"], lat=row["lat"], kind="electronics", space=space).items() if v}
        s = web.get("/api/building", params=at).json()["service"]
        assert s["share"] * min(need, row["sqft"]) == pytest.approx(row["runs"], rel=0.03)
        assert (row["says"] in ("runs", "just")) == (s["share"] > 0.994)


def test_the_buildings_real_amps_reach_a_tenant(web):
    """A tenant's share follows from the whole building's real service, and typing their own amps still wins."""
    at = {"lon": -117.28062, "lat": 33.90403, "kind": "robotics", "space": 100_000}
    part = web.get("/api/building", params={**at, "main": 8000}).json()["service"]
    assert part["main"]["amps"] == 8000 and part["main"]["known"]
    assert (
        part["amps"] == pytest.approx(8000 * 100_000 / 581_500, abs=10)
        and "8,000 amps" in web.get("/api/building", params={**at, "main": 8000}).json()["answer"]["why"]
    )
    own = web.get("/api/building", params={**at, "main": 8000, "amps": 2500}).json()["service"]
    assert own["amps"] == 2500 and own["known"] and own["share"] >= part["share"]


def test_new_jersey_gives_the_town(web):
    found = web.get("/api/search", params={"q": "191 Doremus Avenue"}).json()
    assert found[0]["label"].endswith("Newark, NJ")


def test_a_hard_need_says_how_it_would_split(web):
    found = web.get("/api/find", params={**ONTARIO, "kind": "fulfillment", "need": 600_000}).json()
    assert found["does"] < 3 and found["split"]["count"] >= 2
    each = found["split"]["sqft"]
    assert web.get("/api/find", params={**ONTARIO, "kind": "fulfillment", "need": each}).json()["does"] > 0


def test_a_state_list_spreads_out_and_stays_inside(web):
    ask = {"states": "OH", "kind": "coldstore", "need": 150_000}
    picks = web.get("/api/find", params=ask).json()["picks"]
    towns = [p["place"] for p in picks]
    assert all(t.endswith("OH") for t in towns) and len(set(towns)) > 12
    sheet = list(csv.DictReader(io.StringIO(web.get("/api/find.csv", params=ask).text)))
    assert [r["Building"] for r in sheet] == [p["name"] for p in picks]


def test_an_empty_place_says_so(web):
    found = web.get("/api/find", params={"lon": -110, "lat": 44, "kind": "robotics", "need": 200_000}).json()
    assert found["does"] == 0 and found["picks"] == []
    assert web.get("/api/find", params={"kind": "candy", "need": 200_000}).status_code == 422


def test_nearby_buildings_run_at_least_as_much(web):
    at = {"lon": -117.61808, "lat": 33.88447, "kind": "chips"}
    mine = web.get("/api/building", params=at).json()["service"]["share"]
    near = web.get("/api/easier", params=at).json()
    assert near and all(b["share"] >= mine - 0.01 for b in near)


def test_streets_come_with_the_map_and_the_building(web):
    box = {"west": -117.56, "south": 34.03, "east": -117.50, "north": 34.07}
    roads = web.get("/api/streets", params=box).json()
    assert roads and all(len(r["path"]) > 1 and r["name"] and r["kind"] for r in roads)


def test_a_pasted_list_is_ranked_and_comes_back_as_a_spreadsheet(web):
    text = web.get("/api/list/example").json()["text"]
    assert web.post("/api/read", json={"text": text}).json()["by"] == "list"
    asked = {"text": text, "kind": "cells"}
    got = web.post("/api/list", json=asked).json()
    assert len(got["rows"]) == len(text.splitlines()) - 1 and "NaN" not in json.dumps(got)
    out = list(csv.reader(io.StringIO(web.post("/api/list.csv", json=asked).text)))
    assert len(out) == len(text.splitlines()) and len({len(r) for r in out}) == 1
    assert web.post("/api/sheet", content=b"hello").status_code == 422
    assert web.post("/api/list", json={"text": text, "kind": "nonsense"}).status_code == 422


def test_a_date_goes_along_with_every_question(web):
    here, by = {"lon": -117.56905, "lat": 34.03236}, "2099-10"
    page = web.get("/api/building", params={**here, "kind": "robotics", "by": by}).json()
    assert page["day"]["by"] == by and "October 2099" in page["day"]["says"]
    assert web.get("/api/building", params={**here, "kind": "robotics"}).json()["day"] is None
    ask = {"text": "3800 E Philadelphia St, Ontario, CA\n2500 N Plaza Dr, Visalia, CA, 632,234 SF", "kind": "robotics"}
    listed = web.post("/api/list", json={**ask, "by": by}).json()
    assert listed["by"] == by and all(r["day"]["share"] == 1 for r in listed["rows"])
    assert "By October 2099" in web.post("/api/list.csv", json={**ask, "by": by}).text
    assert "By " not in web.post("/api/list.csv", json=ask).text.splitlines()[0]
    need = {"need": 200_000, "kind": "food", "lon": -117.65, "lat": 34.06}
    assert "By October 2099" in web.get("/api/find.csv", params={**need, "by": by}).text
    for wrong in ("2027-13", "2027", "soon", "1999-01"):
        assert web.get("/api/find", params={**need, "by": wrong}).status_code == 422


# ---------- the odd ones ----------

NOBODY = "4392 Blanke Court, Plymouth, WI"  # the map doesn't know who serves it, like about 130 others


@pytest.mark.parametrize("by", [None, "2028-04"])
def test_a_building_no_utility_is_mapped_for_still_gets_an_answer(web, by):
    date = {"by": by} if by else {}
    page = web.get("/api/building", params={"lon": -90.12993, "lat": 29.91528, "kind": "robotics", **date})
    assert page.status_code == 200 and page.json()["call"]["utility"] is None
    text = f"3800 E Philadelphia St, Ontario, CA\n{NOBODY}"
    rows = web.post("/api/list", json={"text": text, "kind": "robotics", **date}).json()["rows"]
    assert [r["how"] for r in rows] == ["address", "address"]
    around = {"lon": -110.96, "lat": 31.40, "need": 100_000, "kind": "robotics"}  # Nogales
    assert web.get("/api/find", params={**around, **date}).json()["picks"]


def test_every_state_answers_with_its_own_waits(web, engine):
    """One building from each, on a service too small for it."""
    seen = {}
    b = engine.buildings
    for state in sorted(set(b.state.tolist())):
        i = int((b.state == state).nonzero()[0][0])
        at = {"lon": round(float(b.lon[i]), 5), "lat": round(float(b.lat[i]), 5)}
        page = web.get("/api/building", params={**at, "kind": "robotics", "amps": 600, "by": "2029-10"})
        assert page.status_code == 200, state
        seen[state] = {f["id"]: f["wait"] for f in page.json()["fixes"]}
    assert len(seen) >= 48
    for code, name in (("NY", "New York"), ("AZ", "Arizona"), ("MA", "Massachusetts")):
        assert name in seen[code]["roof"]["says"]


def test_one_broken_building_never_takes_the_list_down(web, monkeypatch):
    fine = Engine._powered

    def breaks(self, row, *a, **k):
        if row["address"].startswith(NOBODY.split()[0]):
            raise RuntimeError("something nobody thought of")
        return fine(self, row, *a, **k)

    monkeypatch.setattr(Engine, "_powered", breaks)
    text = f"3800 E Philadelphia St, Ontario, CA\n{NOBODY}"
    rows = web.post("/api/list", json={"text": text, "kind": "robotics"}).json()["rows"]
    assert [r["how"] for r in rows] == ["address", "lost"] and rows[1]["notes"]


def test_a_row_that_is_not_on_the_map_gets_a_date_too(web):
    text = "99999 Nowhere Rd, Ontario, CA, 400,000 SF"
    ask = {"text": text, "kind": "robotics", "by": "2032-10"}
    [row] = web.post("/api/list", json=ask).json()["rows"]
    assert row["how"] == "town" and row["outside"] is None
    assert row["day"]["ways"]["service"] == "maybe" and "wasn't checked" in row["day"]["says"]
    assert "wasn't checked" in web.post("/api/list.csv", json=ask).text
