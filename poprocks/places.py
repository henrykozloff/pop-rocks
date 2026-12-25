"""Finds a place from what people type: a town, county, state, ZIP code or coordinates. It all comes
from files in data/app, so it works offline."""

from __future__ import annotations

import difflib
import json
import math
import re
from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np

from poprocks import names
from poprocks.atlas import APP_DATA
from poprocks.buildings import SHORT, SIDES, STREETS, SUITE, Buildings

SAME = {"saint": "st", "fort": "ft", "mount": "mt", "nyc": "new york city"}
DROP = str.maketrans("-,", "  ", ".'’")
KNOWN_TOWN = 5000  # people: a town typed without its state has to be at least this big to be the one they meant
DOCKS = 50  # or have this many big buildings
NICKNAMES = {"new york": "new york city", "salt lake": "salt lake city"}
# What can follow it all: the last four of a ZIP code, and the country in an address copied off a map
ENDS = re.compile(r"(?:-\d{4})?(?:[,\s]+(?:USA?|U\.S\.A?\.?|United States))?\s*$", re.I)

# Places outside the lower 48 share names with towns inside: Hamilton, ON and Hamilton, OH. A code comes after a comma
# and ends something. "Hi," at the start of a line and ", on-site parking" are only words
CODES = "AK|HI|PR|GU|VI|AB|BC|MB|NB|NL|NS|ON|QC|SK|MX"
# A name counts at the very end too, which leaves out "100 Alaska Ave". Alberta, VA and Canada, KY are towns of ours
NAMES = (
    "Alaska|Hawaii|Puerto Rico|Guam|British Columbia|Manitoba|Nova Scotia|Quebec|Saskatchewan"
    "|Alberta(?!,? (?:(?-i:VA|MN|AL)|Virginia|Minnesota|Alabama)\\b)|(?<!la )Canada(?!,? (?:(?-i:KY)|Kentucky)\\b)"
)
# These are also towns of ours, so the place before them has to be one of theirs
SHARED = (
    "(?:Toronto|Ottawa|Mississauga|Brampton|Hamilton|London|Markham|Vaughan|Kitchener|Waterloo|Windsor|Burlington|Oakville"
    "|Milton|Barrie|Oshawa|Guelph|Cambridge|Kingston|Whitby|Ajax|Brantford|Niagara Falls|Sudbury|Thunder Bay|Sarnia),? Ontario"
    "|(?:Moncton|Saint John|St\\.? John|Fredericton|Dieppe),? New Brunswick"
    "|(?:Tijuana|Mexicali|Juarez|Monterrey|Reynosa|Matamoros|Nuevo Laredo|Saltillo|Queretaro|Guadalajara|Chihuahua),? Mexico"
)
POST = r"[A-Z]\d[A-Z] ?\d[A-Z]\d"  # a Canadian postal code
ENDED = rf"\b\.? ?(?=$|[,;:|)–]|-(?!\w)|{POST})"
ABROAD = re.compile(
    rf"(?:, ?(?:{CODES})|^(?-i:{CODES})|(?:^|, ?)(?:{NAMES})){ENDED}"
    rf"|\b(?:AK 99[5-9]|HI 96[78]|PR 00[679]|(?:{CODES}) {POST})"
    rf"|\b(?:{NAMES})(?: \d{{5}})?$| (?:AK|HI)$"
    rf"|(?<!\bto )(?<!\bfrom )(?<!\bnear )(?<!\bof )(?<!\band )\b(?:{SHARED}){ENDED}(?!,? ?(?-i:{'|'.join(names.STATES)})\b)",
    re.I,
)


ZONED = re.compile(r"\bzon(?:ed|ing)\b[^;|\n]*", re.I)  # "Zoning: LI, HI" is heavy industrial, not Hawaii


def abroad(words: str) -> bool:
    """Whether a place is one Pop Rocks doesn't cover."""
    return bool(ABROAD.search(ZONED.sub(" ", words.strip())))


REGIONS = {
    "Southeast": ["AL", "FL", "GA", "KY", "MS", "NC", "SC", "TN", "VA", "WV"],
    "Midwest": ["IA", "IL", "IN", "MI", "MN", "MO", "OH", "WI"],
    "Great Plains": ["KS", "ND", "NE", "OK", "SD"],
    "Northeast": ["CT", "DE", "MA", "MD", "ME", "NH", "NJ", "NY", "PA", "RI", "VT"],
    "Southwest": ["AZ", "NM", "NV", "OK", "TX"],
    "Gulf Coast": ["AL", "FL", "LA", "MS", "TX"],
    "Pacific Northwest": ["ID", "OR", "WA"],
    "Mountain West": ["CO", "ID", "MT", "NV", "UT", "WY"],
    "West Coast": ["CA", "OR", "WA"],
    "New England": ["CT", "MA", "ME", "NH", "RI", "VT"],
    "Carolinas": ["NC", "SC"],
}


# What brokers call a market, by a town of it with about the most big buildings within 15 miles
MARKETS = {
    "Ontario, CA": "the Inland Empire|IE West|the Inland Empire West",
    "Perris, CA": "IE East|the Inland Empire East|the Eastern Inland Empire",
    "Commerce, CA": "Southern California|SoCal|So Cal",
    "Carson, CA": "the South Bay",
    "Victorville, CA": "the High Desert",
    "Fremont, CA": "the Bay Area|the SF Bay Area|the San Francisco Bay Area",
    "Hayward, CA": "the East Bay",
    "San Jose, CA": "Silicon Valley",
    "Stockton, CA": "the Central Valley|Northern California|NorCal",
    "Irving, TX": "DFW|Dallas Fort Worth|the Metroplex|North Texas|the DFW Metroplex",
    "Austin, TX": "Central Texas",
    "Fort Worth, TX": "the Alliance submarket|AllianceTexas|Alliance Texas|Alliance Fort Worth",
    "Goodyear, AZ": "the West Valley|Phoenix West Valley|the Southwest Valley|the SW Valley",
    "Mesa, AZ": "the East Valley|the Southeast Valley",
    "Elk Grove Village, IL": "Chicagoland|O'Hare",
    "Minneapolis, MN": "the Twin Cities",
    "Columbus, OH": "Central Ohio",
    "Indianapolis, IN": "Central Indiana",
    "Hammond, IN": "Northwest Indiana|NWI",
    "Florence, KY": "Northern Kentucky|NKY",
    "Newburgh, NY": "the Hudson Valley",
    "Bethlehem, PA": "the Lehigh Valley",
    "Harrisburg, PA": "Central Pennsylvania|Central PA",
    "Newark, NJ": "Northern New Jersey|North Jersey|Northern NJ",
    "Edison, NJ": "Central New Jersey|Central Jersey|Central NJ",
    "Camden, NJ": "Southern New Jersey|South Jersey|Southern NJ",
    "Chantilly, VA": "Northern Virginia|NoVA",
    "Norfolk, VA": "Hampton Roads",
    "Morrisville, NC": "the Research Triangle|the Triangle|Research Triangle Park|RTP|Raleigh Durham",
    "High Point, NC": "the Triad|the Piedmont Triad",
    "Greer, SC": "Upstate South Carolina|Upstate SC|Greenville Spartanburg",
    "Atlanta, GA": "Metro Atlanta",
    "Orlando, FL": "Central Florida",
    "Doral, FL": "South Florida",
    "Denver, CO": "the Front Range",
    "Salt Lake City, UT": "the Wasatch Front",
    "Kent, WA": "the Puget Sound|Puget Sound|the Kent Valley",
}

# What brokers write for short
SLANG = {"vegas": "Las Vegas, NV", "phx": "Phoenix, AZ", "philly": "Philadelphia, PA", "indy": "Indianapolis, IN"}
SLANG |= {"slc": "Salt Lake City, UT", "kc": "Kansas City, MO", "nola": "New Orleans, LA", "atl": "Atlanta, GA"}


def plain(text: str) -> str:
    """ "St. Louis", "Saint Louis" and "st louis" all read the same."""
    return " ".join(SAME.get(w, w) for w in text.lower().translate(DROP).split())


def closest(word: str, words) -> list[str]:
    """How a misspelled word was probably meant. Typos rarely touch the first letter, which keeps this quick."""
    like = {w for w in words if w[:1] == word[:1] and abs(len(w) - len(word)) <= 2}
    return difflib.get_close_matches(word, like, n=6, cutoff=0.84)


def coordinates(q: str) -> tuple[float, float] | None:
    """ "40.73, -73.92", latitude first. Turned around if it only makes sense the other way."""
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)[,\s]+(-?\d+(?:\.\d+)?)\s*", q)
    if not m:
        return None
    lat, lon = float(m[1]), float(m[2])
    if abs(lat) > 50 or lon > 0:
        lat, lon = lon, lat
    return (lon, lat) if 24 <= lat <= 50 and -125.5 <= lon <= -66 else None


# Towns with factories and docks that the post office files under a bigger one, with a ZIP code in each
FILED_ELSEWHERE = {
    ("Vernon", "CA"): "90058",
    ("Otay Mesa", "CA"): "92154",
    ("Tejon Ranch", "CA"): "93243",
    ("Alliance", "TX"): "76177",
    ("Tradepoint Atlantic", "MD"): "21219",
    ("Port Newark", "NJ"): "07114",
    ("Logan Township", "NJ"): "08085",
    ("South Brunswick", "NJ"): "08852",
    ("Lower Nazareth", "PA"): "18064",
    ("Upper Macungie", "PA"): "18031",
}


class Places:
    def __init__(self, data_dir: Path = APP_DATA):
        read = lambda name: json.loads((Path(data_dir) / f"{name}.json").read_bytes())
        t = read("towns")
        xy = np.asarray(t["xy"], float).reshape(-1, 2) / 1e4
        self.towns, self.by_name = [], {}
        for name, i, (x, y), pop in zip(t["names"], t["st"], xy, t["pop"]):
            name = name.removesuffix(", D.C.")
            self._add(name, t["states"][i], float(x), float(y), pop, f"{pop:,} people")
        self.states = []
        for f in read("states")["features"]:
            pts = np.asarray(_points(f["geometry"]["coordinates"]))
            self.states.append(
                {
                    "id": f["properties"]["abbr"],
                    "name": f["properties"]["name"],
                    "box": [*pts.min(0).tolist(), *pts.max(0).tolist()],
                }
            )
        self.counties = self._counties(read("counties")["features"], read("labor"))
        z = read("zips")
        self.zips = {
            z["zip"][5 * i : 5 * i + 5]: (z["cities"][c], z["xy"][2 * i] / 1000, z["xy"][2 * i + 1] / 1000)
            for i, c in enumerate(z["city"])
        }
        self.townships = read("townships")["townships"]
        self.busy = {}  # how many big buildings each town has, for the ones with more docks than people

    def _add(self, label: str, state: str, lon: float, lat: float, pop: int, sub: str) -> None:
        town = (plain(label), label, state, lon, lat, pop, sub)
        self.towns.append(town)
        for name in [town[0], *(short for short, name in NICKNAMES.items() if name == town[0])]:
            self.by_name.setdefault(name.replace(" ", ""), []).append(town)  # "De Soto" is also DeSoto

    @staticmethod
    def _counties(features: list[dict], labor: dict) -> list[tuple]:
        """The counties, the ones with the most jobs first. Where a city stands apart from the county of the same name,
        the small one is the city."""
        found, biggest, jobs = [], {}, labor["fields"].index("all_jobs")
        for f in features:
            p, pts = f["properties"], np.asarray(_points(f["geometry"]["coordinates"]))
            (west, south), (east, north) = pts.min(0).tolist(), pts.max(0).tolist()
            area, name = (east - west) * (north - south), (p["name"], p["state"])
            biggest[name] = max(area, biggest.get(name, 0))
            found.append((*name, (west + east) / 2, (south + north) / 2, area))
        out = []
        for name, state, lon, lat, area in found:
            name += " city" if area < biggest[name, state] else ""
            row = labor["counties"].get(f"{name}|{state}")
            out.append((plain(name), name, state, lon, lat, row and row[jobs] or 0))
        return sorted(out, key=lambda c: -c[-1])

    def learn(self, b: Buildings) -> None:
        """The towns too small or too new for the list of towns: the ones the buildings are filed under, each in the
        middle of its own, and then the ones only the post office knows."""
        for (city, state), code in FILED_ELSEWHERE.items():
            label, *spot = self.zips[code]
            lon, lat = b.in_zip(code) or spot
            self._add(city, state, lon, lat, 0, f"Filed under {label.rpartition(', ')[0]}")
        for city, state, lon, lat, count in b.towns():
            self.busy[plain(city), state] = count
            if city and not city[0].isdigit() and not self.named(plain(city), state):
                self._add(city, state, lon, lat, 0, f"{count} building{'s' * (count > 1)}")
        known = {(name, t[2]) for name, towns in self.by_name.items() for t in towns}
        for count, name, state, county, lon, lat in self.townships:  # the ones with the most buildings first
            if (plain(name).replace(" ", ""), state) not in known:
                self._add(name, state, lon, lat, 0, f"{county}, {count} building{'s' * (count > 1)}")
        post = {}
        for label, *spot in self.zips.values():
            post.setdefault(label, []).append(spot)
        for label, spots in post.items():
            city, _, state = label.rpartition(", ")
            if not self.named(plain(city), state):
                lon, lat = (sum(v) / len(v) for v in zip(*spots))
                self._add(city.replace(" Of ", " of "), state, lon, lat, 0, "Town")

    def named(self, name: str, state: str = "", whole: bool = True) -> list[tuple]:
        """The towns of that name, the biggest first. The map's "Ogden City" is Ogden and "Bossier" is Bossier City, but
        only when it's the `whole` name: the "Park" at the end of "Foo Park" isn't Park City. Canton Township is on the
        map as Canton, and what it calls Edison is Edison Township."""
        name = re.sub(r"(?: charter)? (?:township|twp)$", " township", name)
        short = re.sub(r" (?:city|town|township|borough|boro)$", "", name)
        ways = [name, short, f"{short} city" if state else name]
        for way in ways if whole else ways[:1]:
            found = [
                t
                for t in self.by_name.get(way.replace(" ", ""), ())
                if (t[2] == state if state else t[5] >= KNOWN_TOWN)
            ]
            if found:
                return sorted(found, key=lambda t: -t[5])
        return []

    def full_of_docks(self, name: str) -> list[tuple]:
        """The towns of that name with few people and many big buildings, like Medley, FL or Cranbury, NJ."""
        found = [t for t in self.by_name.get(name.replace(" ", ""), ()) if self.busy.get((t[0], t[2]), 0) >= DOCKS]
        return sorted(found, key=lambda t: -self.busy[t[0], t[2]])

    def beside(self, name: str, there: dict, miles: float = 45) -> tuple | None:
        """The town of that name closest to another place, or in the state that place is, however small the town."""
        key = name.replace(" ", "")
        towns = [t for way in (key, f"{key}township") for t in self.by_name.get(way, ())]
        if there["kind"] == "state":
            return next((t for t in towns if t[2] in there["states"]), None)
        away = lambda t: (
            math.hypot((t[3] - there["lon"]) * math.cos(math.radians(there["lat"])), t[4] - there["lat"]) * 69
        )
        near = min(towns, key=away, default=None)
        return near if near and there["kind"] != "region" and away(near) <= miles else None

    @lru_cache(maxsize=50_000)
    def called(self, city: str, state: str) -> str:
        """One name for a town, however the map or a list writes it."""
        name = plain(city.partition("(")[0])
        return next((t[0] for t in self.named(name, state)), name)

    def market(self, name: str) -> dict | None:
        """The town to look around for what brokers call a market, like DFW."""
        name = plain(re.sub(r"[/-]", " ", name)).removeprefix("the ")
        called, town = self._markets.get(name, ("", SLANG.get(name, "")))
        its = town and self.named(plain(town[:-4]), town[-2:])
        return self._town(its[0], f"The middle of {called}" if called else f"{its[0][5]:,} people") if its else None

    def search(self, query: str, limit: int = 6) -> list[dict]:
        if c := coordinates(query):
            return [
                {"kind": "spot", "label": f"{c[1]:.4f}, {c[0]:.4f}", "sub": "Coordinates", "lon": c[0], "lat": c[1]}
            ]
        if abroad(query):
            return []  # and Hawaiian Gardens in California isn't what they meant
        q = plain(query)
        if re.fullmatch(r"\d{3,5}", q):
            hits = [k for k in self.zips if k.startswith(q)][:limit]
            return [
                {"kind": "zip", "label": k, "sub": self.zips[k][0], "lon": self.zips[k][1], "lat": self.zips[k][2]}
                for k in hits
            ]
        if len(q) < 2:
            return []
        if several := self._states_in(query):
            label = " and ".join(", ".join(s["name"] for s in several).rsplit(", ", 1))
            return [self._area("states", label, "States", several)]
        market = self.market(query)
        out = [market] if market else []
        out += [
            self._area("region", name, f"{len(ids)} states", [s for s in self.states if s["id"] in ids])
            for name, ids in REGIONS.items()
            if len(q) > 2 and plain(name).startswith(q)
        ]
        out += [
            self._area("state", s["name"], "State", [s])
            for s in self.states
            if s["id"].lower() == q or (len(q) > 2 and plain(s["name"]).startswith(q))
        ]
        name, state = self.split_state(q)
        if state and (its := self.named(name, state)):
            name = its[0][0]  # Canton for Canton Township
        county = name.removesuffix(" county").removesuffix(" parish")
        if county == name:
            found = []
            for town in self.towns:
                key, _, st, _, _, pop, sub = town
                if name not in key or state and st != state:
                    continue
                # An exact name counts for more, but without its state a tiny one shouldn't push a big city off the top
                weight = (
                    math.inf
                    if key == name and state
                    else 20_000
                    if key == f"{name} township" and state
                    else 20
                    if key == name
                    else 1
                    if key.startswith(name)
                    else 0.02
                    if len(name) > 3 and f" {name}" in key
                    else 0
                )
                if weight:
                    found.append((weight * (pop + 1), self._town(town, sub)))
            out += [f for _, f in sorted(found, key=lambda f: -f[0])[:limit]]
        if len(county) > 2:
            hits = [c for c in self.counties if c[0].startswith(county) and (not state or c[2] == state)]
            hits.sort(key=lambda c: c[0] != county)  # they come with the biggest first
            out += [self._county(c) for c in hits[: limit if county != name else 2]]
        return out[:limit]

    def starts(self, query: str) -> bool:
        """Whether these words are a town, with its state or without, or a state, or the first words of one that people
        know."""
        q = plain(query)
        name, state = self.split_state(q)
        if state and self.named(name, state):
            return True
        whole = any(q in (s["id"].lower(), plain(s["name"])) for s in self.states)
        return whole or len(q) < 3 or any(f"{t[0]} ".startswith(f"{q} ") and t[5] >= KNOWN_TOWN for t in self.towns)

    def ending(self, address: str) -> tuple[str, dict | None]:
        """An address in two: the street, and the place it ends in, told the way `Placing.where` tells one. The place is
        the longest ending that is a town, with its state or big enough to need none, or else a ZIP code."""
        words, starts = [], {0}
        for part in ENDS.sub("", SUITE.sub(" ", address)).split(","):
            starts.add(len(words))
            words += plain(part).split()
        code = words.pop() if len(words) > 2 and words[-1] in self.zips else ""
        label, lon, lat = self.zips.get(code, ("", 0, 0))
        post = {"zip": code, "spots": [{"label": label, "lon": lon, "lat": lat, "pop": 0}]}
        numbered = address.strip()[:1].isdigit()
        comma = min((i for i in starts if i > 1), default=len(words))
        for i in range(1, len(words)):
            # A town comes after a comma or a kind of street. "1500 Broadway New York" has neither, so a number will do
            whole = i in starts or i > 1 and SHORT.get(words[i - 1], words[i - 1]) in STREETS
            if not whole and not numbered or numbered and all(w in SIDES for w in words[1:i]):
                continue
            name, state = self.split_state(" ".join(words[i:]))
            if i > comma and any(name == plain(s["name"]) for s in self.states):
                continue  # "Tinytown, Washington" isn't in Washington, DC
            if found := self.named(name, state or "", whole):
                spots = [{"label": _label(t), "lon": t[3], "lat": t[4], "pop": t[5]} for t in found]
                place = {"state": state or "", "zip": "", "city": name, "spots": spots[: 1 if state else 9]}
                return " ".join(words[:i]), place | (post if label[-2:] in {t[2] for t in found} else {})
        if code:
            return " ".join(words[:comma]), {"state": label[-2:], "city": "", **post}
        name, state = self.split_state(" ".join(words))
        return f"{name} {(state or '').lower()}".strip(), None

    def town_in(self, address: str) -> list[dict]:
        """The town an address is in, for when the building itself isn't on the map."""
        _, place = self.ending(address)
        if place:
            code, label = place["zip"], place["spots"][0]["label"]
            named = {"kind": "zip", "label": code, "sub": f"{label}. Address not mapped"}
            named = named if code else {"kind": "town", "label": label, "sub": "Address not mapped"}
            return [named | {k: place["spots"][0][k] for k in ("lon", "lat")}]
        part = re.sub(r"^(?:(?:north|south|east|west|downtown|greater) )+", "", plain(address))
        return self.search(part)[:1] if part != plain(address) else []

    def spelled(self, query: str) -> list[dict]:
        """The towns a misspelled one could be, the likeliest first."""
        name, state = self.split_state(plain(query))
        towns = [t for t in self.towns if not state or t[2] == state]
        near = closest(name, {t[0] for t in towns}) if len(name) > 3 else []
        found = sorted((t for t in towns if t[0] in near), key=lambda t: (near.index(t[0]) > 1, -t[5]))
        return [self._town(t, "Closest spelling") for t in found[:4]]

    @staticmethod
    def _town(town: tuple, sub: str) -> dict:
        return {"kind": "town", "label": _label(town), "sub": sub, "lon": town[3], "lat": town[4]}

    @staticmethod
    def _county(county: tuple) -> dict:
        _, name, state, lon, lat, _ = county
        sub = "City" if name in names.CITIES.get(state, ()) else "County"
        return {"kind": "county", "label": names.county(f"{name}|{state}"), "sub": sub, "lon": lon, "lat": lat}

    @staticmethod
    def _area(kind: str, label: str, sub: str, states: list[dict]) -> dict:
        boxes = np.array([s["box"] for s in states])
        west, south, east, north = *boxes[:, :2].min(0), *boxes[:, 2:].max(0)
        return {
            "kind": kind,
            "label": label,
            "sub": sub,
            "states": [s["id"] for s in states],
            "lon": float(west + east) / 2,
            "lat": float(south + north) / 2,
        }

    def _states_in(self, query: str) -> list[dict]:
        """ "OH, IN and Kentucky" is three states. One word that isn't a state and it's something else. "Wyoming, MI" is
        a town, and so is "New York, New York", but "Florida, New York" is only a village when its state is short."""
        words = [plain(w) for w in re.split(r",|;|/|&|\band\b|\bor\b", query) if w.strip()]
        found = [next((s for s in self.states if w in (s["id"].lower(), plain(s["name"]))), None) for w in words]
        if len(found) < 2 or not all(found) or len({s["id"] for s in found}) < len(found):
            return []
        if len(found) == 2 and query.count(",") == 1:
            towns = self.named(words[0], found[1]["id"], whole=False)
            if towns and towns[0][5] >= (1 if len(words[1]) == 2 else KNOWN_TOWN):
                return []
        return found

    def split_state(self, q: str) -> tuple[str, str | None]:
        """ "ashburn va" and "ashburn virginia" are both Ashburn in Virginia."""
        for tail, state in self._tails:
            if q.endswith(tail):
                return q[: -len(tail)], state
        return q, None

    @cached_property
    def _markets(self) -> dict[str, tuple[str, str]]:
        ways = [(way, town) for town, called in MARKETS.items() for way in called.split("|")]
        return {plain(way).removeprefix("the "): (way, town) for way, town in ways}

    @cached_property
    def _tails(self) -> list[tuple[str, str]]:
        found = [(f" {w}", s["id"]) for s in self.states for w in (plain(s["name"]), s["id"].lower())]
        return sorted(found, key=lambda t: -len(t[0]))  # West Virginia before Virginia


def _label(town: tuple) -> str:
    return f"{town[1]}, {town[2]}"


def _points(c) -> list:
    return [c] if isinstance(c[0], (int, float)) else [p for part in c for p in _points(part)]
