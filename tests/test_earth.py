"""A map file opens in Google Earth, has every building in its own outline, and never says who owns one."""

from xml.etree import ElementTree

import pytest
from test_saved import HERE, save, web  # noqa: F401

from poprocks import earth

NS = {"k": "http://www.opengis.net/kml/2.2"}


def marks(answer) -> list:
    assert answer.status_code == 200 and answer.headers["content-type"] == earth.MIME
    return ElementTree.fromstring(answer.content).findall(".//k:Placemark", NS)


said = lambda mark, tag: mark.find(f".//k:{tag}", NS).text


def corners(mark) -> list[tuple[float, ...]]:
    ring = said(mark, "LinearRing/k:coordinates")
    return [tuple(map(float, c.split(","))) for c in ring.split()]


def test_a_saved_building_stands_where_it_is(web, engine):  # noqa: F811
    save(web, note="Ask for Birch on Tuesdays", suite="Suite B, ask Doe", space=100_000)
    [mark] = marks(web.get("/api/compare.kml", params={"kind": "robotics"}))
    ring, row = corners(mark), engine.buildings.at(HERE["lon"], HERE["lat"])
    assert ring[0] == ring[-1] and len(ring) > 4
    assert all(abs(lon - HERE["lon"]) < 0.01 and abs(lat - HERE["lat"]) < 0.01 for lon, lat, _ in ring)
    assert {high for *_, high in ring} == {round(row["height"] or earth.HEIGHT, 1)}
    text = said(mark, "name") + said(mark, "description")
    assert "Suite B" in text and "Birch" not in text and "Doe" not in text and "Owner" not in text
    assert f"Square feet: {row['sqft']:,}<br>" in text


def test_every_list_has_one_with_the_same_buildings(web, engine):  # noqa: F811
    need = {"kind": "robotics", "need": 200_000, "states": "TN"}
    picks = web.get("/api/find", params=need).json()["picks"]
    found = marks(web.get("/api/find.kml", params=need))
    assert [said(m, "name") for m in found] == [f"{i}. {p['name']}" for i, p in enumerate(picks, 1)]
    who = next(p["owner"] for p in picks if p["owner"])
    assert not any(who["name"] in said(m, "description") for m in found)
    owner = web.get(f"/api/owner/{who['id']}", params={"kind": "robotics"}).json()
    assert len(marks(web.get(f"/api/owner/{who['id']}/list.kml", params={"kind": "robotics"}))) == owner["count"]


def test_a_pasted_list_leaves_out_what_is_not_on_the_map(web):  # noqa: F811
    text = "11188 Citrus Ave, Fontana, CA\n99999 Nowhere Special Rd, Fontana, CA, 80,000 SF"
    [mark] = marks(web.post("/api/list.kml", json={"text": text, "kind": "robotics"}))
    assert said(mark, "name") == "1. 11188 Citrus Ave"


@pytest.mark.parametrize("name", ['Birch & Sons "West" <1>', "Peña's"])
def test_odd_names_come_through(name):
    spot = {"lon": -90.0, "lat": 35.0, "height": 0, "outline": [(-90, 35), (-90, 35.1), (-90.1, 35.1)]}
    told = {"Use": "<b>Warehouse</b>", "Feet": 1200, "Blank": ""}
    text = earth.kml(name, [{**spot, "name": name, "level": "half", "told": told}])
    root = ElementTree.fromstring(text.encode())
    assert root.find("k:Document/k:name", NS).text == name
    [mark] = root.findall(".//k:Placemark", NS)
    assert said(mark, "name") == f"1. {name}"
    assert said(mark, "description") == "Use: &lt;b&gt;Warehouse&lt;/b&gt;<br>Feet: 1,200"
