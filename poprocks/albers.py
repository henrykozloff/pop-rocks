"""The flat map's projection: Albers equal area for the lower 48 (EPSG:5070), in kilometers, moved so
the middle of the country is near zero. web/src/geo.ts has the same formulas for clicks and markers."""

from __future__ import annotations

import numpy as np

A, F = 6378.137, 1 / 298.257222101
E2 = 2 * F - F * F
E = np.sqrt(E2)
LAT0, LAT1, LAT2, LON0 = np.radians([23, 29.5, 45.5, -96])
NORTH_KM = 1600  # taken off every y, so the map's middle sits at zero


def _q(p):
    s = np.sin(p)
    return (1 - E2) * (s / (1 - E2 * s * s) - np.log((1 - E * s) / (1 + E * s)) / (2 * E))


def _m(p):
    return np.cos(p) / np.sqrt(1 - E2 * np.sin(p) ** 2)


N = (_m(LAT1) ** 2 - _m(LAT2) ** 2) / (_q(LAT2) - _q(LAT1))
C = _m(LAT1) ** 2 + N * _q(LAT1)
RHO0 = A * np.sqrt(C - N * _q(LAT0)) / N


def project(lon, lat):
    """Kilometers east and north."""
    rho = A * np.sqrt(C - N * _q(np.radians(lat))) / N
    theta = N * (np.radians(lon) - LON0)
    return rho * np.sin(theta), RHO0 - rho * np.cos(theta) - NORTH_KM


def unproject(x, y):
    dy = RHO0 - (np.asarray(y) + NORTH_KM)
    rho, theta = np.hypot(x, dy), np.arctan2(x, dy)
    q = (C - (rho * N / A) ** 2) / N
    p = np.arcsin(q / 2)
    for _ in range(4):
        s = np.sin(p)
        p = p + (1 - E2 * s * s) ** 2 / (2 * np.cos(p)) * (
            q / (1 - E2) - s / (1 - E2 * s * s) + np.log((1 - E * s) / (1 + E * s)) / (2 * E)
        )
    return np.degrees(LON0 + theta / N), np.degrees(p)
