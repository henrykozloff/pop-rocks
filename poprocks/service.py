"""How much automation a building's own electrical service can run.

A service is sold in amps at a voltage. Nobody publishes what a given building has, so until someone
types it in the app uses what a building that size usually gets, and says so. Everything the building
always needs (its air and its lights) is fed first. What is left runs the automation, one piece of the
floor at a time, and that share of the floor is the answer.
"""

from __future__ import annotations

import math

import numpy as np

VOLTS = 480
STEADY = 0.8  # the electrical code keeps a load that runs for hours to 80% of what a breaker is rated for
FACTOR = 0.9  # power factor: motors and drives pull a little more current than the work they do
SIZES = (200, 400, 600, 800, 1000, 1200, 1600, 2000, 2500, 3000, 4000)  # what switchgear is sold in
# Hines on what warehouses were built with: under 300,000 square feet 2,000 amps, under 500,000 typically 3,000,
# and only bigger ones 4,000. Its smallest spaces get less: Enertiv says 200 to 400 amps for an ordinary bay.
USUAL = ((100_000, 1200), (300_000, 2000), (500_000, 3000), (math.inf, 4000))


def mw_of(amps: float, volts: float = VOLTS) -> float:
    """What a three phase service can carry around the clock, in MW."""
    return amps * volts * math.sqrt(3) * STEADY * FACTOR / 1e6


def amps_for(mw: float, volts: float = VOLTS) -> float:
    return mw / mw_of(1, volts)


def usual_amps(sqft: float) -> int:
    return next(amps for below, amps in USUAL if sqft < below)


def usual_all(sqft: np.ndarray) -> np.ndarray:
    """`usual_amps` for a whole list of buildings."""
    return np.array([amps for _, amps in USUAL])[np.searchsorted([below for below, _ in USUAL], sqft, side="right")]


def order(amps: float) -> tuple[int, int]:
    """The switchgear that covers a load: how many, and how big each one is."""
    if amps <= SIZES[-1]:
        return 1, next(s for s in SIZES if s >= amps)
    return math.ceil(amps / SIZES[-1]), SIZES[-1]


def share(always: np.ndarray, floor: np.ndarray, sun: np.ndarray, cap: float, store: float, rate: float, keep: float):
    """The biggest share of the floor, from 0 to 1, that never asks the service for more than `cap`.

    All of it is MW by month and hour. `store` is the battery in MWh, `rate` how fast it can work, and
    `keep` what comes back out of what goes in. Tries every whole percent at once."""
    s = np.linspace(0, 1, 101)[:, None, None]
    net = always + floor * s - sun
    over, under = np.maximum(net - cap, 0), np.minimum(np.maximum(cap - net, 0), rate)
    out, room = over.sum(-1), under.sum(-1) * keep
    fits = (over.max(-1) <= (rate if store else 0) + 1e-9) & (out <= room + 1e-9)
    if store:
        # It only takes in what it will give back, and what it holds at once can't pass its size
        fill = under * np.divide(out, room, out=np.zeros_like(out), where=room > 0)[..., None] * keep
        fits &= np.ptp(np.cumsum(fill - over, -1), axis=-1) <= store
    good = fits.all(-1)
    return float(s[good].max()) if good.any() else 0.0
