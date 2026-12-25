"""The named streets around the buildings, so the map and the blueprint look like the real place.
The file is data/app/streets.npz, made by scripts/build_streets.py from Overture Maps."""

from __future__ import annotations

from functools import cached_property
from pathlib import Path

import numpy as np

from poprocks.around import M_PER_DEG, Local, clip
from poprocks.atlas import APP_DATA
from poprocks.buildings import SIDES, key

FILE = APP_DATA / "streets.npz"
STEP = 1e-5  # degrees, about a meter
NEAR = 1300  # meters out from a building that its streets are drawn
KINDS = ["freeway", "main", "street", "small"]  # the widest first


def _bare(name: str) -> str:
    """A street's name without a side in it, however long it is written: "e. philadelphia st" for East Philadelphia Street."""
    return " ".join(w for w in key(name).split() if w not in SIDES)


class Streets:
    def __init__(self, path: Path = FILE):
        self.path = path

    @cached_property
    def file(self) -> dict:
        """Every corner in one long list, where each street starts in it, and the box around each street."""
        if not self.path.exists():
            empty = np.zeros(0, int)
            return {"xy": np.zeros((0, 2)), "start": np.zeros(1, int), "box": np.zeros((0, 4)), "name": empty} | {
                "kind": empty,
                "names": [],
            }
        f = np.load(self.path)
        xy = np.cumsum(f["steps"], axis=0, dtype=np.int64) * STEP
        start = np.concatenate([[0], np.cumsum(f["count"], dtype=np.int64)])
        low, high = (edge.reduceat(xy, start[:-1], axis=0) for edge in (np.minimum, np.maximum))
        return {
            "xy": xy,
            "start": start,
            "box": np.hstack([low, high]),
            "name": f["name"],
            "kind": f["kind"],
            "names": f["names"].tobytes().decode().split("\n"),
        }

    @cached_property
    def _names(self) -> set[str]:
        return {_bare(name) for name in self.file["names"]}

    def known(self, name: str) -> bool:
        """Whether there is a street of that name anywhere near a building on the map."""
        return _bare(name) in self._names

    def within(self, west: float, south: float, east: float, north: float, smallest: str = "small") -> list[dict]:
        """The streets in a box, the widest first. `smallest` leaves out the ones narrower than that."""
        f = self.file
        b = f["box"]
        hit = (b[:, 0] <= east) & (b[:, 2] >= west) & (b[:, 1] <= north) & (b[:, 3] >= south)
        ids = np.nonzero(hit & (f["kind"] <= KINDS.index(smallest)))[0]
        return [
            {
                "name": f["names"][f["name"][i]],
                "kind": KINDS[f["kind"][i]],
                "path": f["xy"][f["start"][i] : f["start"][i + 1]],
            }
            for i in ids[np.argsort(f["kind"][ids], kind="stable")]
        ]

    def around(self, lon: float, lat: float) -> list[dict]:
        """The streets by one building, in meters east and south of its middle."""
        at = Local(lon, lat)
        dx, dy = NEAR / at.mx, NEAR / M_PER_DEG
        return [
            {**s, "path": piece}
            for s in self.within(lon - dx, lat - dy, lon + dx, lat + dy)
            for piece in clip(at.path(s["path"]), NEAR)
        ]
