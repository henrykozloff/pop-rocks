"""What is on record about one building's own power, and how the app puts it to use."""

import json

import pytest

from poprocks import power, records, report, service
from poprocks.plants import SWING
from tests.test_api import web  # noqa: F401

SHOWN = json.loads(records.FILE.read_bytes())


@pytest.fixture(scope="module")
def filed():
    return records.Records()


def at(spot: str) -> dict:
    lon, lat = map(float, spot.split(","))
    return {"lon": lon, "lat": lat}


def whole(its: list[dict]) -> dict | None:
    return next((p for p in its if p["covers"] == "building"), None)


def test_every_record_is_whole():
    """Real amps, a place to look them up, the newest first, and never the same job twice."""
    for its in SHOWN["permits"].values():
        years = [p["year"] or 0 for p in its]
        assert years == sorted(years, reverse=True)
        assert len({(p["city"], p["number"], p["amps"]) for p in its}) == len(its)
        for p in its:
            assert 100 <= p["amps"] <= 10_000 and 1 <= p["count"] <= 12 and p["url"].startswith("https://")
            assert p["covers"] in ("building", "part", "") and p["number"] and p["words"]
    for m in SHOWN["meters"].values():
        assert m["kwh"] > 0 and m["sqft"] > 0 and m["source"] in SHOWN["reports"]
    for d in SHOWN["contracts"].values():
        assert 10 <= d["power"] < 100_000 and d["unit"] in ("kW", "kVA") and d["is"] in report.PROMISES
        assert 2000 < d["year"] < 2027 and d["who"] and d["url"].startswith("https://")
    for s in SHOWN["solar"].values():
        assert s["kw"] > 400 and (s["year"] == 0 or 2002 <= s["year"] < 2027)
        assert s["feeds"] in report.FEEDS and s["source"] in SHOWN["reports"]


def test_a_permit_beats_the_guess_and_a_meter_beats_a_small_one(filed, tmp_path):
    permit = {
        "city": "Dallas",
        "number": "1",
        "year": 2021,
        "amps": 2000,
        "count": 2,
        "volts": 208,
        "covers": "building",
    }
    kwh = 1000 * records.HOURS  # a megawatt around the clock
    told = {
        "permits": {"-97.00000,33.00000": [permit], "-98.00000,33.00000": [{**permit, "covers": "part"}]},
        "meters": {
            s: {"kwh": kwh, "sqft": 100_000, "year": 2025, "source": "Denver"}
            for s in ("-97.00000,33.00000", "-99.00000,33.00000")
        },
        "listings": {"-97.00000,33.00000": {"amps": 9000}, "-98.00000,33.00000": {"amps": 4000}},
        "solar": {},
        "contracts": {},
        "reports": {"Denver": {"name": "the City of Denver", "url": "https://denvergov.org"}},
    }
    (tmp_path / "records.json").write_text(json.dumps(told))
    r = records.Records(tmp_path / "records.json")
    row = lambda lon, sqft=100_000: {"lon": lon, "lat": 33.0, "sqft": sqft}
    # A permit for one wing says nothing about the rest, so the listing does
    assert r.service(row(-98.0), 1500) == (4000, {"by": "listing", "amps": 4000})
    assert r.service(row(-96.0), 1500) == (1500, None)
    amps, said = r.service(row(-99.0), 1500)
    assert said["by"] == "meter" and amps >= service.amps_for(SWING) and amps % 100 == 0
    assert r.service(row(-99.0), 9000) == (9000, None)
    # Its meter proves more than the 1,733 amps its permit comes to at 480 volts
    assert r.service(row(-97.0), 1500)[1]["by"] == "meter"
    # and half the floor of the report has to answer for only half of the power
    amps, said = r.service(row(-97.0, 20_000), 1500)
    assert said["by"] == "permit" and amps == pytest.approx(2 * 2000 * 208 / 480)


def test_a_permit_for_some_of_it_is_the_least_there_is(tmp_path):
    permit = {"city": "Boston", "number": "1", "year": 2022, "amps": 3000, "count": 1, "volts": 480, "covers": ""}
    its = {
        "-97.00000,33.00000": [{**permit, "words": "additional 3000 amp 277/480 volt service"}],
        "-98.00000,33.00000": [{**permit, "words": "(1) 3000A service for EV charging stations"}],
        "-99.00000,33.00000": [{**permit, "volts": None, "words": "3000 amp service"}],
        "-96.00000,33.00000": [{**permit, "volts": 13200, "words": "13.2 kV, 3000 amps"}],
    }
    (tmp_path / "records.json").write_text(
        json.dumps({"permits": its} | {k: {} for k in ("contracts", "meters", "listings", "solar", "reports")})
    )
    r = records.Records(tmp_path / "records.json")
    row = lambda lon: {"lon": lon, "lat": 33.0, "sqft": 100_000}
    amps, said = r.service(row(-97.0), 1400)
    assert (amps, said["by"]) == (3000, "part")
    assert r.service(row(-97.0), 5000) == (5000, None)  # it says nothing about the rest
    assert {r.service(row(lon), 1400) for lon in (-98.0, -99.0, -96.0)} == {(1400, None)}
    # Silent volts count as 208, the lowest they could be
    amps, said = r.service(row(-99.0), 1000)
    assert (amps, said["by"]) == (3000 * 208 / 480, "part")
    assert report.on_part(said, amps, 480) == (
        "A 2022 city permit was for 3,000 amps, maybe for only a part of the building. It leaves out the volts, and even at "
        "208, the lowest they could be, that is 1,300 amps at 480 volts, so it likely has that many or more"
    )


def test_a_contract_is_the_number_or_the_least_there_is(tmp_path):
    deal = {"who": "Someone", "power": 3000, "unit": "kVA", "is": "all", "url": "https://psc.ky.gov", "year": 2020}
    told = {k: {} for k in ("permits", "meters", "listings", "solar")}
    told["reports"] = {"KY": {"name": "Kentucky"}}
    told["contracts"] = {
        f"-8{i}.00000,38.00000": deal | {"is": what, "source": "KY"} for i, what in enumerate(("all", "least", "share"))
    }
    (tmp_path / "records.json").write_text(json.dumps(told))
    r = records.Records(tmp_path / "records.json")
    here = lambda i, sqft=100_000: {"lon": -80 - i, "lat": 38, "sqft": sqft}
    takes = 1e6 * 3 * 0.9 / (480 * 3**0.5 * 0.8 * 0.9)  # 3,000 kVA at 80% of a service of 480 volts
    # All the utility keeps ready is the number, also when the guess is higher
    for guess in (1000.0, 9000.0):
        amps, record = r.service(here(0), guess)
        assert takes <= amps < takes + 100 and record["by"] == "contract"
    # A part of what it draws only helps when the guess is lower
    for i in (1, 2):
        assert r.service(here(i), 1000.0)[1]["by"] == "least"
        assert r.service(here(i), 9000.0) == (9000.0, None)
    # That much power isn't all for a small roof, so there it says nothing of the amps
    for i in range(3):
        assert r.service(here(i, sqft=50_000), 1000.0) == (1000.0, None)
        assert not r.contract(here(i, sqft=50_000))["here"]


def test_a_contract_shows_up_on_the_page(web, filed):  # noqa: F811
    for what, by in (("all", "contract"), ("least", "least"), ("share", "least")):
        spots = [k for k, d in SHOWN["contracts"].items() if d["is"] == what and not filed.permits(at(k))]
        for spot in spots:
            page = web.get("/api/building", params={**at(spot), "kind": "robotics"}).json()
            if page["service"]["by"] == by:
                break
        else:
            raise AssertionError(f"no page starts from one that is {what}")
        deal = SHOWN["contracts"][spot]
        much = f"{deal['power']:,} {deal['unit']}"
        assert much in page["answer"]["why"] and f"{page['service']['amps']:,.0f} amps" in page["answer"]["why"]
        told = next(r for r in page["record"]["rows"] if r["value"] == much)
        assert deal["who"] in told["detail"] and told["url"] == deal["url"]
        assert deal["url"] in [s["url"] for s in page["sources"]]
        assert "no public record" not in page["service"]["note"]


def test_a_page_says_when_its_permit_may_be_for_some_of_it(web, engine):  # noqa: F811
    row = engine.buildings.at(
        *next(
            s for s in engine.records.spots() if (engine._service(engine.buildings.at(*s))[1] or {}).get("by") == "part"
        )
    )
    said = web.get("/api/building", params={"lon": row["lon"], "lat": row["lat"]}).json()
    assert said["service"]["by"] == "part" and "maybe for only a part of the building" in said["answer"]["why"]


def test_a_building_starts_from_its_permit(web, filed):  # noqa: F811
    spot, its = next(
        (s, p)
        for s, p in SHOWN["permits"].items()
        if whole(p) and whole(p)["volts"] == 480 and s not in SHOWN["meters"]
    )
    p, said = whole(its), web.get("/api/building", params={**at(spot), "kind": "food"}).json()
    s = said["service"]
    assert s["by"] == "permit" and s["amps"] == p["amps"] * p["count"] and not s["known"] and not s["ifs"]
    assert f"{p['city']} permit gives this building" in said["answer"]["why"]
    assert said["record"]["title"] == "On record for this building"
    assert said["record"]["rows"][0]["url"] == its[0]["url"]
    assert f"{p['city']} permits" in [x["short"] for x in said["sources"]]
    # The number on the switchgear always wins, and a tenant gets an even share of what the permit says
    typed = web.get("/api/building", params={**at(spot), "kind": "food", "amps": 700}).json()["service"]
    assert typed["by"] == "typed" and typed["amps"] == 700 and typed["usual"] == s["amps"]
    half = said["building"]["sqft"] // 2
    part = web.get("/api/building", params={**at(spot), "kind": "food", "space": half}).json()["service"]
    assert part["main"]["amps"] == s["amps"] and part["amps"] == pytest.approx(s["amps"] / 2, rel=0.02)


def a_listing():
    """One that names its amps, on a building without a permit."""
    named = lambda x: f"{x['amps']:,}" in x["words"]
    return next((s, x) for s, x in SHOWN["listings"].items() if s not in SHOWN["permits"] and named(x))


def test_a_listing_never_gets_our_arithmetic_put_in_its_mouth():
    says = lambda amps, words, volts=480: report.on_listing({"amps": amps, "words": words}, amps * 480 / volts, volts)
    assert says(4000, "4,000 amp, 480/277v") == "Its listing says this building has 4,000 amps"
    assert says(18042, "15 megawatts") == "What its listing says about power comes to about 18,000 amps"
    silent = "Its listing says this building has 1,600 amps. It leaves out the volts, so this takes the usual 480"
    assert says(1600, "1600 amps of power (volts not given, read as 480)") == silent
    assert says(1600, "1600 amps (volts not given, read as 480)", 240) == f"{silent}. That is 3,200 amps at 240 volts"


def test_a_building_starts_from_its_own_listing(web):  # noqa: F811
    spot, told = a_listing()
    said = web.get("/api/building", params={**at(spot), "kind": "food"}).json()
    s = said["service"]
    assert (
        s["by"] == "listing" and s["amps"] == pytest.approx(told["amps"], rel=0.01) and not s["ifs"] and not s["like"]
    )
    assert "Its listing says" in said["answer"]["why"]
    assert (
        told["words"].strip() in said["record"]["rows"][0]["detail"] and said["record"]["rows"][0]["url"] == told["url"]
    )
    # A number someone types is held up against other buildings, and never against this one
    typed = web.get("/api/building", params={**at(spot), "kind": "food", "amps": 700}).json()["service"]
    assert typed["like"] and told["url"] not in [x["url"] for x in typed["like"]]


def test_a_meter_shows_up_on_the_page(web):  # noqa: F811
    spot, m = max(
        SHOWN["meters"].items(), key=lambda x: x[1]["kwh"] / x[1]["sqft"] if x[0] not in SHOWN["permits"] else 0
    )
    said = web.get("/api/building", params=at(spot)).json()
    assert said["service"]["by"] == "meter" and "kWh on record for" in said["answer"]["why"]
    row = said["record"]["rows"][-1]
    assert str(m["year"]) in row["label"] and "kWh" in row["value"] and row["url"].startswith("https://")


def test_solar_on_the_roof_shows_up_and_changes_no_amps(web, filed):  # noqa: F811
    for feeds in ("building", "neighbors", ""):
        spot, s = next((k, v) for k, v in SHOWN["solar"].items() if v["feeds"] == feeds and not filed.meter(at(k)))
        site = web.get("/api/building", params={**at(spot), "kind": "robotics"}).json()
        told = next(r for r in site["record"]["rows"] if r["label"] == "Solar already on its roof")
        size = power.fmt_mw(s["kw"] / 1000)
        assert told["value"] == size and report.FEEDS[feeds] in told["detail"]
        assert SHOWN["reports"][s["source"]]["name"] in [x["name"] for x in site["sources"]]
        if not filed.permits(at(spot)):
            assert site["service"]["by"] == "size"
            assert site["service"]["note"].startswith("The solar record further down doesn't say")
        for way in site["fixes"]:
            assert way["id"] != "roof" or f"already {size} of solar" in way["text"]


def test_the_map_the_list_and_the_page_agree(web, engine):  # noqa: F811
    """A building with a permit runs the same share of its floor wherever it shows up."""
    share, b = engine._shares("robotics"), engine.buildings
    for spot in [s for s, p in SHOWN["permits"].items() if whole(p)][:12]:
        i = b.middles[tuple(map(float, spot.split(",")))]
        page = web.get("/api/building", params={**at(spot), "kind": "robotics"}).json()["service"]["share"]
        assert page == pytest.approx(float(share[i]), abs=0.02), spot


def test_a_listing_is_quoted_in_its_own_amps(web):  # noqa: F811
    spot, told = a_listing()
    page = web.get("/api/building", params={**at(spot), "kind": "food", "volts": 208}).json()
    theirs, here = f"{told['amps']:,.0f} amps at 480 volts", f"{page['service']['amps']:,.0f} amps at 208 volts"
    assert f"Its listing says this building has {theirs}. That is {here}" in page["answer"]["why"]
    assert not any("listed with" in f["text"] for f in page["fixes"])


def test_a_meter_on_file_is_not_called_no_record(web, engine):  # noqa: F811
    spot = next(
        s
        for s in SHOWN["meters"]
        if s not in SHOWN["permits"]
        and s not in SHOWN["listings"]
        and engine._service(engine.buildings.at(*map(float, s.split(","))))[1] is None
    )
    page = web.get("/api/building", params=at(spot)).json()
    assert page["service"]["by"] == "size" and page["service"]["note"].startswith("Its meter doesn't say")
    assert " 0 kWh a square foot" not in str(page["record"]["rows"])


def test_no_names_of_people_in_the_words():
    words = " ".join(p["words"] for its in SHOWN["permits"].values() for p in its)
    assert not any(n in words for n in ("INSPECTED", "Inspected by", "Pope", "Kenefick", "@gmail"))
