"""What is on record about a real building's own electricity: the service a city's permit or its own listing names, and
the electricity its owner had to report. Built by scripts/build_records.py from the files in data/clean.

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
APART = re.compile(r"\b(?:EV charg|PV\b|PDU)|design phase", re.I)  # chargers and panels stand on their own service


def spot(lon: float, lat: float) -> str:
    """A building's middle to about a meter, the way a link to its page says it."""
    return f"{lon:.5f},{lat:.5f}"


def at_480(p: dict) -> float:
    """A permit's service in amps at 480 volts, which is what one that doesn't say most likely means."""
    return p["amps"] * p["count"] * (p["volts"] or service.VOLTS) / service.VOLTS


def average_mw(meter: dict, row: dict) -> float:
    """What the building drew over that year. A report can count more floor than the outline has, an upper floor or the
    building next door, and then only an even part of it surely belongs here."""
    return meter["kwh"] / HOURS / 1000 * min(1, row["sqft"] / meter["sqft"])


class Records:
    def __init__(self, path: Path = FILE):
        told = json.loads(path.read_bytes())
        self._permits, self._meters, self._reports = told["permits"], told["meters"], told["reports"]
        self._listings, self._solar = told["listings"], told["solar"]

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

    def solar(self, row: dict) -> dict | None:
        """The solar panels that are already on its roof, and who counted them. They say nothing of its amps."""
        s = self._solar.get(spot(row["lon"], row["lat"]))
        return s and {**s, "to": self._reports[s["source"]]}

    def at(self, row: dict) -> dict:
        """Everything on record for one building."""
        return {k: getattr(self, k)(row) for k in ("permits", "meter", "listing", "solar")}

    def service(self, row: dict, guess: float) -> tuple[float, dict | None]:
        """The amps at 480 volts to start from, and the record behind them. The newest permit for the whole building beats
        what its listing says, and either beats the `guess` from its size. A meter only counts when it shows them to
        be too small: a service has to carry the busy hours, which usually stand half again over the yearly average."""
        permit = next((p for p in self.permits(row) if p["covers"] == "building"), None)
        said = None if permit else self.listing(row)
        amps = at_480(permit) if permit else said["amps"] if said else guess
        # A new service for some part of the building is the least there is. One that leaves the volts out could be 208
        real = lambda p: 208 <= (p["volts"] or 0) <= 600 and not APART.search(p["words"])
        parts = [] if permit or said else [p for p in self.permits(row) if real(p) and at_480(p) > guess]
        if parts:
            permit = {"by": "part", **max(parts, key=at_480)}
            amps = at_480(permit)
        if (meter := self.meter(row)) and (least := service.amps_for(average_mw(meter, row) * SWING)) > amps:
            return math.ceil(least / 100) * 100.0, {"by": "meter", **meter}
        return amps, (permit and {"by": "permit", **permit}) or (said and {"by": "listing", **said})

    def spots(self) -> set[tuple[float, float]]:
        return {tuple(map(float, s.split(","))) for s in {*self._permits, *self._meters, *self._listings}}
