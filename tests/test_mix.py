"""What the grid around a site makes its power from."""

import json

import pytest

from poprocks import mix
from poprocks.atlas import APP_DATA
from tests.test_api import web  # noqa: F401


def test_every_part_of_the_grid_adds_up():
    parts = json.loads((APP_DATA / "mix.json").read_bytes())["codes"]
    assert len(parts) == 22  # EPA's 27, without Alaska, Hawaii and Puerto Rico
    assert all(0.8 < sum(made.values()) <= 1.005 for _, _, made in parts)


@pytest.mark.parametrize(
    "spot, place, first",
    [
        ((-117.60, 34.05), "California", "Natural gas"),
        ((-122.35, 47.55), "the Northwest, Nevada and Utah", "Hydro"),
        ((-90.0, 35.1), "the Tennessee Valley", "Nuclear"),
        ((-90.2, 38.63), "Illinois and eastern Missouri", "Coal"),
        ((-74.02, 40.60), "New York City and Westchester", "Natural gas"),  # in the water, just off the edge
        # Just off a long straight edge, with a corner of another part closer by
        ((-90.245, 30.03735), "the lower Mississippi Valley", "Natural gas"),
        ((-95.57879, 34.85202), "the southern Plains", "Natural gas"),
    ],
)
def test_a_spot_gets_the_mix_of_its_own_part(spot, place, first):
    here = mix.at(*spot)
    assert here["place"] == place and here["made"][0]["name"] == first
    assert sum(r["share"] for r in here["made"]) == pytest.approx(1, abs=0.02)
    assert here["says"].startswith(f"{here['made'][0]['share']:.0%} {first.lower()}")


def test_it_comes_with_every_report(web):  # noqa: F811
    building = web.get("/api/building", params={"lon": -117.60337, "lat": 33.98105}).json()
    land = web.get("/api/site", params={"lon": -119.45, "lat": 39.54}).json()
    assert building["mix"]["place"] == "California" and land["mix"]["place"] == "the Northwest, Nevada and Utah"
    assert all(any("eGRID" in s["name"] for s in page["sources"]) for page in (building, land))
