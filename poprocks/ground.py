"""The picture of the ground kept with each national site: what covers it, and how high it is, over a
square 3.2 miles wide with the site in the middle. Packed small, because there are thousands."""

from __future__ import annotations

import base64
import zlib

import numpy as np

CELLS, CELL_M = 128, 40  # land cover cells to a side, and their size in meters
SIZE_M = CELLS * CELL_M
HEIGHTS = 33  # height readings to a side over the same square


def pack(cover: np.ndarray, height: np.ndarray) -> bytes:
    """Heights are kept as the step from the reading to the west, which squeezes far smaller."""
    step = np.diff(height.astype(int), axis=1, prepend=0)
    return zlib.compress(cover.astype("u1").tobytes() + step.astype("<i2").tobytes(), 9)


def unpack(blob: bytes) -> tuple[np.ndarray, np.ndarray]:
    raw = zlib.decompress(blob)
    n = CELLS**2
    return (
        np.frombuffer(raw[:n], "u1").reshape(CELLS, CELLS),
        np.cumsum(np.frombuffer(raw[n:], "<i2").reshape(HEIGHTS, HEIGHTS).astype(int), axis=1),
    )


def for_web(blob: bytes | None) -> dict | None:
    """Land cover codes as text the browser can read, and heights measured from the middle."""
    if not blob:
        return None
    cover, height = unpack(blob)
    return {
        "cells": CELLS,
        "size": SIZE_M,
        "cover": base64.b64encode(cover.tobytes()).decode(),
        "rows": HEIGHTS,
        "height": (height - height[HEIGHTS // 2, HEIGHTS // 2]).ravel().tolist(),
    }
