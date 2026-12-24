"""Real buildings the app once got wrong: the wrong city's rules, the neighbor's power lines, the wrong side of a river."""

import json
import re

import pytest
import shapely

from poprocks import rules
from poprocks.atlas import APP_DATA, GEN_MI, miles_between

DORAL, SUMNER, VERNON = (-80.37284, 25.80849), (-122.2351, 47.24795), (-118.22162, 33.99214)


def read(name: str) -> dict:
    return json.loads((APP_DATA / f"{name}.json").read_text())


def row(page: dict, label: str) -> dict:
    return next(r for g in page["groups"] for r in g["rows"] if r["label"] == label)


# ---------- zoning ----------


@pytest.mark.parametrize("spot", [(-95.61598, 29.64064), (-95.08461, 29.6959), (-95.58767, 29.63764)])
def test_a_suburb_of_houston_is_not_houston(spot):
    """Sugar Land, La Porte and Stafford each have a zoning code of their own."""
    assert not rules.zoning(*spot, "TX")["known"]


def test_houston_itself_has_no_zoning():
    downtown = rules.zoning(-95.3698, 29.7604, "TX")
    assert downtown["verdict"] == "No zoning" and downtown["text"].startswith("Houston has no zoning.")


def test_a_planned_district_goes_by_its_own_ordinance():
    fort_worth = rules.zoning(-97.31921, 32.84405, "TX")
    assert fort_worth["verdict"] == "Check the code" and "Planned Development" in fort_worth["text"]


@pytest.mark.parametrize(
    "spot, verdict, district, city",
    [
        ((-96.87497, 32.84827), "Allowed", "IM (Industrial manufacturing)", "City of Dallas"),
        ((-97.3232, 32.76878), "Allowed", "K (Heavy industrial)", "City of Fort Worth"),
        ((-97.14437, 32.73487), "Allowed", "LI (Light industrial)", "City of Arlington"),
        ((-97.07069, 32.74582), "Check the code", "EDO-IM", "City of Arlington"),
        ((-97.04432, 32.78659), "Allowed", "LI (Light industrial)", "City of Grand Prairie"),
        ((-97.04034, 32.78203), "Check the code", "PD 63/LI (Planned Development)", "City of Grand Prairie"),
        ((-96.66667, 32.90565), "Allowed", "IN (Industrial, ", "City of Garland"),
    ],
)
def test_dallas_fort_worth_zoning_comes_from_each_city(spot, verdict, district, city):
    z = rules.zoning(*spot, "TX")
    assert z["verdict"] == verdict and z["text"].startswith(district) and z["source"].startswith(city)


def test_a_dallas_suburb_with_no_zoning_map_says_so():
    """Irving sits between Dallas and Grand Prairie, and Pop Rocks has no map of it."""
    assert not rules.zoning(-96.9489, 32.8140, "TX")["known"]


# ---------- flood ----------


@pytest.mark.parametrize("spot, much", [(DORAL, "about 70%"), (SUMNER, "about 70%")])
def test_a_flood_zone_under_part_of_a_building_counts(engine, spot, much):
    """The middle of both is dry, and two thirds of the floor isn't."""
    assert rules.flood(*spot)["good"]
    risk = row(engine.building(*spot), "Flood risk")
    assert risk["value"].startswith("Partly in flood zone") and much in risk["detail"] and risk["flag"]


def test_the_flood_answer_follows_how_much_is_inside():
    zone, way = ["AE", 0], ["AE", 1]
    says = lambda *zones: rules._flooded(list(zones))["verdict"]
    assert says() == says((zone, 0.004)) == "Outside the flood zone"
    assert says((zone, 0.3)) == "Partly in flood zone AE"
    assert says((zone, 1.0)) == "Flood zone AE"
    assert says((zone, 0.6), (way, 0.2)) == "Partly in a floodway"
    assert says((way, 1.0)) == "Floodway"


def test_a_building_split_by_a_zone_is_measured_by_its_floor():
    """A building the size of a whole zone's box is in the zone only as far as the zone fills that box."""
    areas = rules._areas("flood", "mia")
    outline, *holes = areas.rings[0]
    whole = shapely.make_valid(shapely.Polygon(outline, holes))
    walls = shapely.box(*whole.bounds)
    assert max(share for _, share in areas.under(walls)) == pytest.approx(whole.area / walls.area, rel=0.01)


# ---------- whose lines, and whose name ----------


@pytest.mark.parametrize("spot", [VERNON, (-118.25842, 33.977)])
def test_a_neighbors_spare_room_never_decides(engine, spot):
    """Edison's lines run past both, but Vernon and Los Angeles have utilities of their own."""
    page = engine.building(*spot)
    assert "Edison" not in page["call"]["utility"] and "SCE" not in page["outside"]["why"]
    assert row(page, "Spare room on local lines")["value"] == "Not in our data"


def test_edisons_own_customers_still_see_its_number(engine):
    spare = engine.atlas.spare(-117.24579, 33.91142)
    assert spare is None or spare["utility"] == "SCE"


def test_no_line_has_more_room_than_its_voltage_can_carry(engine):
    c = read("capacity")
    most = [3**0.5 * kv * 1.2 for _, kv, *_ in c["circuits"]]
    assert all(mw / 10 <= most[k] + 0.05 for mw, k in zip(c["mw"], c["c"]))
    assert engine.atlas.spare(-117.49605, 34.0806)["mw"] < 25  # it said 103 MW, on a 12 kV line


@pytest.mark.parametrize(
    "spot, state, name",
    [
        ((-122.99127, 44.06098), "OR", "Springfield Utility Board"),  # was Truth or Consequences, New Mexico
        ((-85.87584, 37.58692), "KY", "Nolin Rural Electric Cooperative"),  # was the co-op that sells to it
    ],
)
def test_the_utility_to_call_is_one_that_serves_buildings(engine, spot, state, name):
    assert engine.atlas.serving.describe(*spot, state)["name"] == name


def test_the_boston_transit_agency_sells_no_power(engine):
    assert "Bay Trans" not in engine.atlas.serving.describe(-71.11217, 42.16287, "MA")["name"]


def test_every_city_utility_is_drawn_in_its_own_state(engine):
    states = {
        f["properties"]["abbr"]: shapely.geometry.shape(f["geometry"]).buffer(0) for f in read("states")["features"]
    }
    serving = engine.atlas.serving
    astray = [
        p["name"]
        for p, g in zip(serving.props, serving.geoms)
        if p["type"] == "City owned" and not g.intersects(states[p["state"]])
    ]
    assert not astray


# ---------- which side of the state line ----------


@pytest.mark.parametrize(
    "spot, county, state",
    [
        ((-74.12224, 40.64782), "Hudson County, NJ", "NJ"),  # Bayonne, across the water from Staten Island
        ((-80.62275, 40.3903), "Brooke County, WV", "WV"),  # Weirton, across the Ohio River from Ohio
        ((-80.60521, 40.62103), "Hancock County, WV", "WV"),  # Newell, the same river
    ],
)
def test_a_building_by_a_river_stays_in_its_own_state(engine, spot, county, state):
    page = engine.building(*spot)
    assert page["county"] == county and page["state"] == state
    assert f", {state}" in page["place"]


# ---------- substations ----------


def test_a_substation_that_is_gone_or_not_built_yet_is_left_out():
    gone = re.compile(r"\b(retired|abandoned|former|future)\b", re.I)
    assert not [n for n in read("substations")["name"] if gone.search(n)]


def test_a_plant_that_burns_two_fuels_is_one_plant(engine):
    """The plant list has a row for each fuel, and counting rows once told Carson it had 158 plants, not 143."""
    atlas, spot = engine.atlas, (-118.2836, 33.8322)
    near = miles_between(*spot, *atlas.plant_xy.T) <= GEN_MI
    assert atlas.grid_facts(*spot)["gen_n"] == len(set(atlas.plant_id[near].tolist())) < near.sum()
