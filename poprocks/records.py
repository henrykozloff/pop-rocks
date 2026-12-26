"""What is on record about a real building's own electricity: the service a city's permit or its own listing names, and
the electricity its owner had to report. Built by scripts/build_records.py from the files in data/clean. What the person
at this computer noted themselves comes on top.

A record belongs to a spot on the map and not to a building's number, so it survives a rebuild of the buildings."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from poprocks import service
from poprocks.atlas import APP_DATA
from poprocks.plants import SWING

FILE = APP_DATA / "records.json"
HOURS = 8760
ROUGH = ("contract", "least", "meter")  # these name power and not amps, so the amps are rounded up to the next hundred
SIZED = "kVA"  # but not when the power is the size of a service, which is so many amps
# Watts for each square foot of roof. Only 1 in 100 plants the Department of Energy visited draws more, so a contract for
# more than this is for a site with other buildings on it too
DENSE = 50
LOWEST = 208  # the lowest volts a service this big comes at
APART = re.compile(
    r"\b(?:EV charg|vehicle charg|PV\b|PDU)|design phase", re.I
)  # chargers and panels stand on their own service


def spot(lon: float, lat: float) -> str:
    """A building's middle to about a meter, the way a link to its page says it."""
    return f"{lon:.5f},{lat:.5f}"


def at_480(p: dict, silent: int = service.VOLTS) -> float:
    """A permit's service in amps at 480 volts. One that is `silent` on its volts most likely means 480."""
    return p["amps"] * p["count"] * (p["volts"] or silent) / service.VOLTS


def average_mw(meter: dict, row: dict) -> float:
    """What the building drew over that year. A report can count more floor than the outline has, an upper floor or the
    building next door, and then only an even part of it surely belongs here."""
    return meter["kwh"] / HOURS / 1000 * min(1, row["sqft"] / meter["sqft"])


def deal_mw(deal: dict) -> float:
    """What a power contract is for, in MW. Some count in kVA, which is a little more than the work it does."""
    return deal["power"] / 1000 * (service.FACTOR if deal["unit"] == SIZED else 1)


def rough(record: dict | None) -> bool:
    """Whether the amps are only about right, because nobody named them."""
    return not record or record["by"] in ROUGH and record.get("unit") != SIZED


class Records:
    def __init__(self, path: Path = FILE):
        told = json.loads(path.read_bytes())
        self._permits, self._meters, self._reports = told["permits"], told["meters"], told["reports"]
        self._listings, self._solar, self._deals = told["listings"], told["solar"], told["contracts"]
        self.noted: dict[str, dict] = {}  # amps somebody noted by hand, by the spot of the building

    def permits(self, row: dict) -> list[dict]:
        """Every permit that names this building's main service, the newest first."""
        return self._permits.get(spot(row["lon"], row["lat"]), [])

    def meter(self, row: dict) -> dict | None:
        """The last year its owner reported, and who to."""
        m = self._meters.get(spot(row["lon"], row["lat"]))
        return m and {**m, "to": self._reports[m["source"]]}

    def listing(self, row: dict) -> dict | None:
        """The service a broker's page says the whole building has, in amps at 480 volts."""
        return self._listings.get(spot(row["lon"], row["lat"]))

    def contract(self, row: dict) -> dict | None:
        """The power someone was promised here, and who published it. `here` says if this roof can be all it is for."""
        d = self._deals.get(spot(row["lon"], row["lat"]))
        return d and {**d, "to": self._reports[d["source"]], "here": deal_mw(d) * 1e6 <= DENSE * row["sqft"]}

    def solar(self, row: dict) -> dict | None:
        """The solar panels that are already on its roof, and who counted them. They say nothing of its amps."""
        s = self._solar.get(spot(row["lon"], row["lat"]))
        return s and {**s, "to": self._reports[s["source"]]}

    def at(self, row: dict) -> dict:
        """Everything on record for one building."""
        told = {k: getattr(self, k)(row) for k in ("permits", "contract", "meter", "listing", "solar")}
        return {**told, "noted": self.noted.get(spot(row["lon"], row["lat"]))}

    def service(self, row: dict, guess: float) -> tuple[float, dict | None]:
        """The amps at 480 volts to start from, and the record behind them. The newest permit for the whole building beats
        what its listing says, which beats its contract with the utility, and any of them beats the `guess` from its size.

        The rest only counts when it shows those amps to be too small: a permit for a part of the building, a contract that
        isn't for all it draws, and its meter. A service has to carry the busy hours, which usually stand half again over
        the yearly average. What somebody noted by hand beats all of it, because they have seen the plate or the flyer."""
        if mine := self.noted.get(spot(row["lon"], row["lat"])):
            return mine["amps"] * mine["volts"] / service.VOLTS, {"by": "noted", **mine}
        permits, deal, meter = self.permits(row), self.contract(row), self.meter(row)
        whole = next((p for p in permits if p["covers"] == "building"), None)
        said = self.listing(row)
        promised = service.Asked(deal["power"], deal["unit"]).amps if deal and deal["here"] else 0
        if whole:
            amps, record = at_480(whole), {"by": "permit", **whole}
        elif said:
            amps, record = said["amps"], {"by": "listing", **said}
        elif promised and deal["is"] == "all":
            amps, record = promised, {"by": "contract", **deal}
        else:
            amps, record = guess, None
            # A new service for some part of the building is the least there is, so silent volts count as the lowest
            least = lambda p: at_480(p, LOWEST)
            real = lambda p: LOWEST <= (p["volts"] or LOWEST) <= 600 and not APART.search(p["words"])
            if parts := [p for p in permits if real(p) and least(p) > amps]:
                part = max(parts, key=least)
                amps, record = least(part), {"by": "part", **part}
            if promised > amps:
                amps, record = promised, {"by": "least", **deal}
        if meter and (least := service.amps_for(average_mw(meter, row) * SWING)) > amps:
            amps, record = least, {"by": "meter", **meter}
        return (math.ceil(amps / 100) * 100.0 if record and rough(record) else amps), record

    def spots(self) -> set[tuple[float, float]]:
        """The buildings whose records can say something about their amps."""
        told = {*self._permits, *self._meters, *self._listings, *self._deals, *self.noted}
        return {tuple(map(float, s.split(","))) for s in told}
