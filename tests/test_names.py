"""The names people know, out of the ones the data files use."""

import pytest

from poprocks import names


@pytest.mark.parametrize(
    "legal, name",
    [
        ("City Of Garland - (Tx)", "City of Garland"),
        ("City Of Norcross- (Ga)", "City of Norcross"),
        ("City Of Williams - Az", "City of Williams"),
        ("Hendricks County Rural E M C", "Hendricks County REMC"),
        ("Snapping Shoals El Member Corp", "Snapping Shoals EMC"),
        ("PUD No 1 of Clark County - (WA)", "Clark County PUD No. 1"),
        ("Newnan Wtr, Sewer & Light Comm", "Newnan Water, Sewer & Light Commission"),
        ("Crawfordsville Elec, Lgt & Pwr", "Crawfordsville Electric, Light & Power"),
        ("Tallahatchie Valley E P A", "Tallahatchie Valley Electric Power Association"),
        ("South Kentucky Rural E C C", "South Kentucky RECC"),
        ("Tri-County Electric Coop, Inc (Tx)", "Tri-County Electric Cooperative"),
        ("Town Of Mccormick - (Sc)", "Town of McCormick"),
        ("El Paso Electric Co", "El Paso Electric"),
        ("Con Edison Co Of New York", "Con Edison Co of New York"),
        ("A & N Electric Coop", "A & N Electric Cooperative"),
    ],
)
def test_short_forms_are_written_out(legal, name):
    assert names.tidy(legal) == name
