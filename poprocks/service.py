"""How much automation a building's own electrical service can run.

A service is sold in amps at a voltage. Nobody publishes what a given building has, so until someone
types it in the app uses what a building that size usually gets, and says so. The whole building
takes at least what a plain warehouse does. What is left automates the floor one piece at a time, and that
share of the floor is the answer.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np

from poprocks.plants import MARGIN, RUN_FACTOR

VOLTS = 480
STEADY = 0.8  # the electrical code keeps a load that runs for hours to 80% of what a breaker is rated for
FACTOR = 0.9  # power factor: motors and drives pull a little more current than the work they do
SIZES = (200, 400, 600, 800, 1000, 1200, 1600, 2000, 2500, 3000, 4000)  # what switchgear is sold in
MANY = 3  # past this many of the biggest, a building gets its own feed at a higher voltage instead
# Hines on what warehouses were built with: under 300,000 square feet 2,000 amps, under 500,000 typically 3,000,
# and only bigger ones 4,000. Each of those is put in the middle of its band, so a building a little past a line
# doesn't look a lot better than one just short of it. Past 600,000 square feet nobody publishes a rule. Listings of
# buildings from there to 1.2 million give anything from 1,600 to 10,000 amps, and about 5,000 in the middle, so the
# guess gets there at a million. Each further million then gets about one more service of 4,000. (square feet, amps)
USUAL = ((50_000, 1000), (200_000, 2000), (400_000, 3000), (600_000, 4000), (1_000_000, 5000), (9_000_000, 36_000))

# Factories were wired for their machines. EIA's 2022 manufacturing survey has all of them together at 932,709 million kWh
# (table 11.1) over 12,387 million square feet (table 9.1). By the rule Pop Rocks sizes every plant with, that is about
# 21 watts a square foot, and a factory's guess never falls below it.
FACTORY_WATTS = 932_709 / 12_387 * 1000 / 8760 * RUN_FACTOR * MARGIN


ALL = 0.995  # of a floor: from here on people would call it all of it, on every page and list
STEPS = np.array([*range(100), 100 * ALL, 100]) / 100  # and every whole percent below


def mw_of(amps: float, volts: float = VOLTS) -> float:
    """What a three phase service can carry around the clock, in MW."""
    return amps * volts * math.sqrt(3) * STEADY * FACTOR / 1e6


def amps_for(mw: float, volts: float = VOLTS) -> float:
    return mw / mw_of(1, volts)


def amps_of(mva: float, volts: float = VOLTS) -> float:
    """The amps of a service or a transformer that is sold as so many MVA."""
    return mva * 1e6 / (volts * math.sqrt(3))


@dataclass(frozen=True)
class Asked:
    """The service a client asked for, the way they said it: so many "amps" at a voltage, or so many "MW" or "kVA"."""

    n: float
    unit: str = "amps"
    volts: float = VOLTS

    @property
    def amps(self) -> float:
        """The amps at 480 volts that bring the same power. A service is sold in kVA, and MW is what a plant takes all
        day."""
        if self.unit == "amps":
            return self.n * self.volts / VOLTS
        mega = self.n / (1000 if self.unit[0] == "k" else 1)
        return amps_of(mega) if self.unit.endswith("VA") else amps_for(mega)

    @property
    def mw(self) -> float:
        return mw_of(self.amps)

    def part(self, n: int) -> Asked:
        """What each of so many smaller buildings has to bring."""
        return Asked(round(self.n / n, 0 if self.unit == "amps" else 2), self.unit, self.volts)

    def __str__(self) -> str:
        n = f"{self.n:,.0f}" if self.unit == "amps" else f"{self.n:,.2f}".rstrip("0").rstrip(".")
        return f"{n} {self.unit}{'' if self.volts == VOLTS else f' at {self.volts:,.0f} volts'}"

    @property
    def full(self) -> str:
        """The same for a letter, where 480 volts has to be said too."""
        return f"{self} at {VOLTS} volts" if self.unit == "amps" and self.volts == VOLTS else str(self)


ASKED = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:amps(?: at (\d[\d,]*) volts)?|(MW|kW|kVA|MVA))?")


def asked(text: str) -> Asked:
    """Reads those words back. Only a number is so many amps at 480 volts."""
    if not (m := ASKED.fullmatch(str(text).strip())):
        raise ValueError(f"{text} isn't a service, like 4,000 amps, 1,200 amps at 208 volts or 3 MW.")
    n, volts = (float(v.replace(",", "")) if v else VOLTS for v in (m[1], m[2]))
    got = Asked(n, m[3] or "amps", volts)
    if not (120 <= volts <= 35_000 and 49.5 <= got.amps <= 400_000.5):
        raise ValueError("Ask for 50 to 400,000 amps at 480 volts, or the same power another way.")
    return got


def usual_all(sqft: np.ndarray, factory: np.ndarray | bool = False) -> np.ndarray:
    """What buildings of these sizes usually have, in amps, to the nearest hundred."""
    amps = np.interp(sqft, *zip(*USUAL))
    machines = np.asarray(sqft) * FACTORY_WATTS / 1e6 / mw_of(1)
    return np.round(np.where(factory, np.maximum(amps, machines), amps) / 100) * 100


def usual_amps(sqft: float, whole: float | None = None, volts: float = VOLTS, factory: bool = False) -> float:
    """The same for one building, or for a tenant who takes only part of the `whole`: their share of its amps.
    What is usual was said for 480 volts, so another voltage gets the amps that bring the same power."""
    whole = whole or sqft
    amps = float(usual_all(np.array([whole]), factory)[0])
    # A tenant's share isn't a size anyone sells, so it stays as it is until it is shown
    return amps * sqft / whole * VOLTS / volts if sqft < whole else at_volts(amps, volts)


def at_volts(amps: float, volts: float) -> float:
    """The amps at another voltage that bring the same power as these at 480, to the round number people would say."""
    amps = amps * VOLTS / volts
    step = 1 if volts > 600 else 100 if amps >= 500 else 10
    return max(step, round(amps / step) * step)


def said(amps: float, volts: float = VOLTS) -> int:
    """A share of a service the way people say it."""
    step = 10 if amps >= 100 else 1
    return round(amps / step) * step


def order(amps: float) -> tuple[int, int]:
    """The switchgear that covers a load, in amps at 480 volts: how many, and how big each one is."""
    amps = round(amps, 6)  # 4,000 amps that went to MW and back still take one of 4,000
    if amps <= SIZES[-1]:
        return 1, next(s for s in SIZES if s >= amps)
    return math.ceil(amps / SIZES[-1]), SIZES[-1]


def raised(need: float, volts: float) -> int:
    """The amps to ask for on a high voltage, where the feed is built to fit: the next round number up."""
    amps = round(amps_for(need, volts), 6)
    step = 5 if amps < 100 else 10 if amps < 1000 else 50
    return math.ceil(amps / step) * step


def grown(need: float, volts: float = VOLTS) -> float:
    """What the service to ask for would carry, in MW, for a floor whose hardest hour takes `need`."""
    if volts > 600:
        return mw_of(raised(need, volts), volts)
    n, size = order(amps_for(need))
    # Past a few big services the utility builds a feed of its own, with room to spare
    return need / STEADY if n > MANY else mw_of(n * size)


def share(plain: np.ndarray, floor: np.ndarray, sun: np.ndarray, cap: float, store: float, rate: float, keep: float):
    """The biggest share of the floor, from 0 to 1, that never asks the service for more than `cap`.

    All of it is MW by month and hour. `store` is the battery in MWh, `rate` how fast it can work, and
    `keep` what comes back out of what goes in. Tries every step at once."""
    s = STEPS[:, None, None]
    net = plain + floor * s - sun
    over, under = np.maximum(net - cap, 0), np.minimum(np.maximum(cap - net, 0), rate)
    out, room = over.sum(-1), under.sum(-1) * keep
    fits = (over.max(-1) <= (rate if store else 0) + 1e-9) & (out <= room + 1e-9)
    if store:
        # It only takes in what it will give back, and what it holds at once can't pass its size. Half of what is
        # lost goes on the way out, so it has to hold a little more than it gives.
        fill = under * np.divide(out, room, out=np.zeros_like(out), where=room > 0)[..., None] * keep
        fits &= np.ptp(np.cumsum(fill - over, -1), axis=-1) <= store * math.sqrt(keep)
    good = fits.all(-1)
    return float(s[good].max()) if good.any() else 0.0
