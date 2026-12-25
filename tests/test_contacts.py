"""Who to call: every number comes from the utility's own website, and says where it was read."""

import csv
import re

import pytest

from poprocks import contacts, names, report
from scripts import build_contacts

ROWS = list(csv.DictReader(build_contacts.ROWS.open(encoding="utf-8")))
KNOWN = {"known": False, "amps": 2000, "volts": 480, "by": "size"}


def test_every_row_can_be_trusted_as_far_as_the_file_itself_can_say():
    assert [r["utility"] for r in ROWS if build_contacts.wrong(r)] == []
    assert len({(r["utility"], r["state"]) for r in ROWS}) == len(ROWS)
    book = contacts._book()
    for r in ROWS:
        got = contacts.of(r["utility"], r["state"])
        assert (
            (got["phone"], got["page"]) == (r["phone"], r["page"])
            if got
            else not (r["phone"] or r["page"] or r["site"])
        )
    assert len(book) <= len(ROWS)


@pytest.mark.parametrize(
    "change",
    [
        {"phone": "911"},
        {"phone": "800-555-0199"},  # not what the page says
        {"phone_for": ""},
        {"phone_page": ""},
        {"page_about": "hearsay"},
        {"site": "no site"},
        {"read": "yesterday"},
    ],
)
def test_a_row_nobody_could_check_is_refused(change):
    good = next(r for r in ROWS if r["phone"] and r["page"])
    assert not build_contacts.wrong(good) and build_contacts.wrong({**good, **change})


def test_the_names_are_the_ones_the_map_uses(engine):
    """A utility that gets a new name would lose its number without this."""
    serving = engine.atlas.serving
    said = {names.utility(p["id"], p["name"], s) for p in serving.props for s in p.get("states") or [p["state"]]}
    lost = {r["utility"] for r in ROWS} - said - set(serving_parks())
    assert lost == set()


def serving_parks():
    from poprocks.serving import OWN_GRID

    return OWN_GRID


def test_a_building_gets_the_number_of_its_own_utility(engine):
    page = engine.building(-83.14449, 39.96805)
    call = page["call"]
    assert call["utility"] == "AEP Ohio" and re.fullmatch(r"\d{3}-\d{3}-\d{4}", call["contact"]["phone"])
    assert "aepohio.com" in call["contact"]["phone_page"] and call["contact"]["read"] == "December 2026"
    assert [g["who"] for g in call["ask"]] == ["utility", "landlord", "electrician"]


def test_nobody_gets_a_made_up_number():
    assert contacts.of("City of Nowhere", "TX") is None and contacts.of(None, None) is None


@pytest.mark.parametrize("part", [False, True])
@pytest.mark.parametrize("more", [False, True])
def test_the_questions_stay_few(part, more):
    asked = report.questions(KNOWN, part, more, 2.0, 1500)
    assert all(1 <= len(g["ask"]) <= 2 for g in asked)
    assert not any(q.startswith("For ") for g in asked for q in g["ask"])
