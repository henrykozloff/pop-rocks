"""The map projection and the packed picture of the ground."""

import numpy as np

from poprocks import ground
from poprocks.albers import project, unproject


def test_the_projection_comes_back_to_where_it_started():
    lon, lat = np.array([-122.3, -99.1, -80.2, -68.8]), np.array([47.6, 40.7, 25.8, 46.9])
    back = unproject(*project(lon, lat))
    assert np.allclose(back[0], lon, atol=1e-6) and np.allclose(back[1], lat, atol=1e-6)


def test_the_map_is_equal_area():
    def area(lon, lat, d=0.1):
        x, y = project(np.array([lon, lon + d, lon + d, lon]), np.array([lat, lat, lat + d, lat + d]))
        return abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2 / np.cos(np.radians(lat + d / 2))

    assert abs(area(-120, 47) / area(-82, 28) - 1) < 0.005


def test_the_ground_survives_packing():
    rng = np.random.default_rng(1)
    cover, height = (
        rng.integers(0, 9, (ground.CELLS, ground.CELLS)),
        rng.integers(-80, 3000, (ground.HEIGHTS, ground.HEIGHTS)),
    )
    c, h = ground.unpack(ground.pack(cover, height))
    assert (c == cover).all() and (h == height).all()
