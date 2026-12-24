"""The web API, end to end on the real data."""
import csv
import io
import json

import pytest
from fastapi.testclient import TestClient

from poprocks.api import create


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    with TestClient(create(), base_url="http://127.0.0.1:47615") as client:
        yield client


def test_the_first_screen_has_what_it_needs(web):
    start = web.get("/api/start").json()
    assert start["sites"] == 9000 and len(start["states"]) >= 48 and start["wait"]["url"].startswith("https://")


def test_a_listed_site_reports_in_full(web):
    top = web.get("/api/scout", params={"kind": "robotics", "sqft": 1_000_000}).json()["picks"][0]
    site = web.get("/api/site", params={"id": top["id"], "kind": "robotics", "sqft": 1_000_000}).json()
    # The list and the report must never disagree
    assert (site["score"], site["answer"]["level"]) == (top["score"], top["level"])
    assert site["around"]["ground"] and site["energy"]["cases"]["both"]
    text = json.dumps(site)
    assert "NaN" not in text and "null null" not in text
    for section in ("grid", "land", "moving"):
        for row in site.get(section, []):
            assert row["source"], row


def test_any_spot_in_the_country_can_be_checked(web):
    assert web.get("/api/site", params={"lon": -81.69, "lat": 41.3}).json()["name"].endswith("OH")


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


def test_saving_and_forgetting(web):
    row = {"name": "Test field", "lon": -99.0, "lat": 40.7, "site": None, "kind": "robotics", "sqft": 500_000, "mw": 3.0, "score": 80, "level": "yes"}
    kept = web.post("/api/saved", json=row).json()
    assert kept[0]["name"] == "Test field"
    assert web.delete(f"/api/saved/{kept[0]['id']}").json() == []
