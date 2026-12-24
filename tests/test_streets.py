"""The streets drawn on the map and under the blueprint."""

import numpy as np

from poprocks.streets import KINDS, NEAR, Streets

streets = Streets()


def test_a_real_corner_has_its_real_streets():
    # Jurupa and Etiwanda in Ontario, California, beside the I-15
    seen = {s["name"] for s in streets.within(-117.56, 34.03, -117.50, 34.07)}
    assert {"South Etiwanda Avenue", "East Jurupa Street", "Ontario Freeway"} <= seen


def test_wide_views_leave_out_the_small_streets():
    box = (-117.56, 34.03, -117.50, 34.07)
    some, every = streets.within(*box, "street"), streets.within(*box)
    assert len(some) < len(every) and not any(s["kind"] == "small" for s in some)
    order = [KINDS.index(s["kind"]) for s in every]
    assert order == sorted(order)


def test_streets_by_a_building_are_cut_to_its_surroundings():
    near = streets.around(-117.28062, 33.90403)
    assert any(s["name"] == "Innovation Drive" for s in near)
    assert max(np.abs(np.array(s["path"])).max() for s in near) <= NEAR + 1


def test_a_missing_file_only_means_no_streets(tmp_path):
    assert Streets(tmp_path / "none.npz").within(-118, 34, -117, 35) == []
