"""Who owns each building and where the owner's tax bill goes, from the parcel maps that states and counties publish.
The list is data/owners.db, made by scripts/build_owners.py.

Landlords often keep every building in a company of its own, so the same name says little. The address says more: 1800
Wazee Street in Denver gets the tax bills of three hundred names that are all Prologis. The script puts every name in
one group, its landlord's, and the app reads that."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from functools import cached_property, lru_cache
from pathlib import Path

from sqlalchemy import Column, ForeignKey, Integer, MetaData, String, Table, func, or_, select

from poprocks.db import ROOT, open_db

OWNERS_DB = ROOT / "data" / "owners.db"

tables = MetaData()
# One row for every name at every address in a state
owners = Table(
    "owners",
    tables,
    Column("id", Integer, primary_key=True),
    Column("name", String),  # "Liberty Property LP"
    Column("mail", String),  # "1800 Wazee St Ste 500, Denver, CO 80202", or empty
    Column("key", String, index=True),  # the name to compare by, "liberty property"
    Column("desk", String, index=True),  # its landlord's group, "1800 wazee 500 80202" or "liberty property, OH"
    Column("state", String),  # where its buildings are
    Column("known", String),  # what people call that landlord, "Link Logistics", or empty
    Column("sure", Integer),  # 1 when a person read that name, so a letter can go to it. Others are only a first word
)
lots = Table(
    "lots",
    tables,
    Column("building", Integer, primary_key=True),
    Column("owner", ForeignKey("owners.id"), index=True),  # empty when it isn't one company or public body
    Column("who", String),  # "firm", "person", "several", or "hidden" where the map names nobody
    Column("parcel", String),
    Column("county", String),
    Column("source", String),
)
sources = Table(
    "sources",
    tables,
    Column("id", String, primary_key=True),
    Column("name", String),
    Column("page", String),
    Column("as_of", String),
)
ENDS = re.compile(
    r"\b(?:the|l ?l ?c|l ?l ?l? ?p|l ?p|inc|incorporated|corp|corporation|co|company|ltd|limited|partnership|prtnshp|ptnrshp|partn|partnershi?|"
    r"ptnrsh?p?|trust|reit|n ?a)\b"
)

TITLE = re.compile(
    r"\b(?:ida(?= of\b|$)|(?:ind(?:us|ustrial)?|econ(?:omic)?|re)? ?dev(?:elop(?:ment)?)?t? (?:auth\w*|agency|board|bd|corp(?:oration)? of)|"
    r"port auth\w*)\b",
    re.I,
)
# "City of Blytheville (Nucor Corp)" is how a map says that the city holds the title for a company
HELD = re.compile(r"((?:city|town|village|county) of [^(]+|[^(]+ county) \((.+)\)", re.I)
PUBLIC = re.compile(
    r"\b(?:city|county|town|township|village|state|board|schools?|isd|district|university|college|church|parish|"
    r"authority|commission|united states|u ?s ?a?|postal|housing|development|trustees|gov\w*)\b"
)
# "Box 12", "1800 Wazee", "N56W24879 Corporate" in Wisconsin and "1770 14th"
DOOR = re.compile(
    r"\b(?:box|drawer) \w+|"
    r"\b(?:(?:[nsew]\d+)?[nsew]?\d+(?:-?\w+)?|one|two|three) (?:& |[nsew]{1,2} )?(?:[a-z]+|\d+(?:st|nd|rd|th)\b)",
    re.I,
)
FIRM = re.compile(
    r"\b(?:llc|inc|corp\w*|co|company|l\W?p|llp|ltd|limited|partnership|ventures?|holdings?|realty|properties|railroad)\b",
    re.I,
)
CARE = re.compile(r"\b(?:c/o|llc|inc|corp)\b|%", re.I)  # an address that names a company
A_PLACE = re.compile(
    r"\b(?:parks?|cent(?:er|re)|plaza|buildings?|bldg|tower|complex|mall)$", re.I
)  # nobody opens its mail
FEDERAL = re.compile(r"\b(?:united states|u ?s ?a?)\b")
# A state, a ZIP code or a Canadian one, and not the number of a box
TOWN = re.compile(r"\b(?:([A-Z]{2})(?: ?\d{5})?|(?<!Box )\d{5}|(?i:[A-Z]\d[A-Z] ?\d[A-Z]\d))(?:, [A-Z][A-Za-z]+)?$")
ASIDE = "{} like this often holds the title so the company inside pays less tax. Ask it who has the lease."
LEASED = (
    "{} like this often holds the title so the company inside pays less tax. The tax bill goes to {}, so write to them."
)


def plain(name: str) -> str:
    """The name without the kind of company it is, so "Prologis, L.P." and "PROLOGIS LP" are one."""
    words = " ".join(re.sub(r"[^a-z0-9& ]", " ", name.lower().replace(".", "")).split())
    return " ".join(ENDS.sub(" ", words).split()) or words


def only_title(name: str) -> bool:
    """Whether this is an authority or a city that holds the title for the company inside."""
    return bool(TITLE.search(name) or HELD.fullmatch(name))


def public(name: str) -> bool:
    """Whether it is a city, a school board or another public body, and not Dade City Industrial LLC."""
    return bool(PUBLIC.search(plain(name)) and not FIRM.search(name))


def whole(mail: str) -> str:
    """The address if the post office could deliver to it, with a street or a box and a town. Some maps leave out one of
    them, and a few leave out both."""
    return mail if DOOR.search(mail) and TOWN.search(mail) else ""


def inside_of(mail: str) -> str:
    """The company that a tax bill goes to, where the first line of the address is its name."""
    first, _, rest = mail.partition(", ")
    names_one = (FIRM.search(first) or CARE.search(first)) and not public(first) and not A_PLACE.search(first)
    return re.sub(r"^(?:c/o|%|attn)[ :.]*", "", first, flags=re.I) if names_one and whole(rest) else ""


def door(mail: str) -> str:
    """The number and the street of an address, or its box: "1800 Wazee St Ste 500" and "1800 Wazee Street" are one."""
    at = DOOR.search(mail)
    return at[0].lower().replace("one ", "1 ") if at else ""


def by_door(mails: Counter) -> list[Counter]:
    """How many tax bills each address gets, together for the ones with one door. The busiest door comes first."""
    places = defaultdict(Counter)
    for mail, n in mails.items():
        if at := door(mail):
            places[at][mail] += n
    return sorted(places.values(), key=Counter.total, reverse=True)


def busiest(mails: Counter) -> tuple[str, float]:
    """The address that gets the most of these tax bills, and what share of the ones with an address."""
    if not (places := by_door(mails)):
        return "", 0
    return places[0].most_common(1)[0][0], places[0].total() / sum(map(Counter.total, places))


class Owners:
    def __init__(self, path: Path = OWNERS_DB):
        self.engine = open_db(path, tables) if path.exists() else None

    def _rows(self, query) -> list[dict]:
        if not self.engine:
            return []
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(query).mappings()]

    @cached_property
    def sources(self) -> dict[str, dict]:
        return {r["id"]: r for r in self._rows(select(sources))}

    def of(self, building: int) -> dict | None:
        """The owner of a building, or None where no parcel map covers it. `more` counts the other buildings its
        landlord has, and `names` how many names those go by."""
        joined = lots.outerjoin(owners, lots.c.owner == owners.c.id)
        found = self._rows(select(lots, owners).select_from(joined).where(lots.c.building == building))
        if not found:
            return None
        r = found[0]
        out = {k: r[k] or "" for k in ("who", "name", "mail", "known", "parcel", "county")} | {"id": r["owner"]}
        out |= {
            "source": self.sources[r["source"]],
            "more": 0,
            "names": 0,
            "to": "",
            "post": "",
            "title": False,
            "aside": "",
        }
        if r["owner"]:
            out |= self.post(r)
            if only_title(r["name"]):
                like = "A city" if HELD.fullmatch(r["name"]) else "An authority"
                out["aside"] = ASIDE.format(like) if out["title"] else LEASED.format(like, out["to"])
        if r["owner"]:
            of_its = [owners.c.key, func.count().label("n")]
            held = self._rows(select(*of_its).join_from(lots, owners).where(owners.c.desk == r["desk"]).group_by("key"))
            out |= {"more": sum(h["n"] for h in held) - 1, "names": len(held)}
        return out

    def among(self, ids) -> dict[int, dict]:
        """The name and address behind each of some buildings, for a list. Only companies and public bodies. The ones
        with the same `desk` have one landlord."""
        told = select(
            lots.c.building,
            lots.c.parcel,
            lots.c.county,
            *(owners.c[k] for k in ("id", "name", "known", "sure", "mail", "desk", "state")),
        )
        rows = self._rows(told.join_from(lots, owners).where(lots.c.building.in_([int(i) for i in ids])))
        return {r.pop("building"): r | self.post(r) for r in rows}

    def post(self, owner: dict) -> dict:
        """Who a letter about one building goes `to` and their address, or "" where no map has all of it. `one` is the
        same for the buildings that one letter can be about, and `title` says that they only hold the title."""
        name, desk, lead = owner["name"], owner["desk"], self.lead(owner["desk"])
        mail, title = whole(owner["mail"]), only_title(name)
        got = lambda to, post, one=desk, title=False: {"to": to, "post": post, "one": one, "title": title}
        if owner["sure"]:
            return got(owner["known"], lead["post"])
        if not title and not public(name):
            return got(name, mail or lead["post"])
        to = HELD.sub(r"\1", name)
        office = self.office(plain(to), owner["state"]) if title else ""
        if title and (not office or door(mail) != door(office)):  # the tax bill goes to the company inside
            if mail and (inside := HELD.fullmatch(name)):
                return got(inside[2], mail)
            if lead["firms"] and lead["firms"] >= lead["bodies"]:
                return got(lead["to"], lead["post"])
            if company := inside_of(mail):
                return got(company, mail.partition(", ")[2])
        # A tenant can pay the taxes of a building that a city owns, so an address in another state isn't the city's
        far = CARE.search if FEDERAL.search(plain(name)) else self._away(owner["state"])
        post = next((m for m in (office, mail, lead["share"] > 0.5 and lead["post"]) if m and not far(m)), "")
        return got(to, post, f"{plain(to)}, {door(post) or desk}", title)

    @lru_cache(maxsize=4096)
    def office(self, key: str, state: str) -> str:
        """Where an authority sits: the address in its state that gets the most of its tax bills. The others are mostly
        those of the companies inside its buildings, so an address that a company has more buildings at isn't it."""
        its = select(owners.c.mail, owners.c.desk, func.count().label("n")).join_from(lots, owners)
        rows = self._rows(its.where(owners.c.key == key, owners.c.state == state).group_by(owners.c.id))
        mails, far = Counter(), self._away(state)
        for r in rows:
            mail, lead = whole(r["mail"]), self.lead(r["desk"])
            if mail and not far(mail) and not inside_of(mail) and lead["firms"] < lead["bodies"]:
                mails[mail] += r["n"]
        first, second = ([*by_door(mails)] + [Counter(), Counter()])[:2]
        return first.most_common(1)[0][0] if first.total() > max(second.total(), 1) else ""

    @staticmethod
    def _away(state: str):
        return lambda mail: TOWN.search(mail)[1] not in (state, None)

    @lru_cache(maxsize=4096)
    def lead(self, desk: str) -> dict:
        """Who a letter about several buildings of one landlord goes to: the company with the most of them, at the
        address that gets the most of its tax bills."""
        its = select(owners.c.name, owners.c.mail, owners.c.known, owners.c.sure, func.count().label("n"))
        rows = self._rows(its.join_from(lots, owners).where(owners.c.desk == desk).group_by(owners.c.id))
        names, mails = Counter(), Counter()
        for r in rows:
            names[only_title(r["name"]) or public(r["name"]), r["name"]] += r["n"]
            mails[whole(r["mail"])] += r["n"]
        mail, share = busiest(mails)
        (_, name), _ = min(names.items(), key=lambda x: (x[0][0], -x[1], x[0][1]))
        bodies = sum(n for (body, _), n in names.items() if body)
        return {
            "to": rows[0]["known"] if rows[0]["sure"] else name,
            "post": mail,
            "share": share,
            "firms": names.total() - bodies,  # how many of the buildings a company has, and how many a public body
            "bodies": bodies,
        }

    def get(self, owner: int) -> dict | None:
        return next(iter(self._rows(select(owners).where(owners.c.id == owner))), None)

    def holds(self, owner: dict) -> tuple[list[int], list[tuple[str, int]], str, float]:
        """The buildings of an owner's landlord, the names they are under with how many each has, the address that gets
        the most of its tax bills, and what share of them that is."""
        what = select(lots.c.building, owners.c.name, owners.c.key, owners.c.mail).join_from(lots, owners)
        rows = self._rows(what.where(owners.c.desk == owner["desk"]))
        spelled: dict = {}
        for r in rows:
            spelled.setdefault(r["key"], Counter())[r["name"]] += 1
        names = [(its.most_common(1)[0][0], its.total()) for its in spelled.values()]
        mail, share = busiest(Counter(r["mail"] for r in rows))
        return [r["building"] for r in rows], sorted(names, key=lambda n: -n[1]), mail, round(share, 2)

    def search(self, typed: str, limit: int = 3) -> list[dict]:
        """Landlords with these words in one of their names or in the one people call them. A name that is just that
        comes first, then the one with the most buildings."""
        name = plain(typed)
        if len(name) < 2:
            return []
        start = f"{name}{'' if len(name) > 4 else ' '}"
        fits = lambda column: or_(column == name, column.startswith(start, autoescape=True))
        n = func.count().label("n")
        at = select(owners, n).join_from(lots, owners).group_by(owners.c.id)
        desks = defaultdict(list)
        for h in self._rows(at.where(or_(fits(owners.c.key), fits(func.lower(owners.c.known))))):
            called = plain(h["known"])
            hit = {"exact": name in (h["key"], called), "called": called == name or called.startswith(start)}
            desks[h["desk"]].append(h | hit)
        best = []
        for hits in desks.values():
            h, typed = max(hits, key=lambda h: (h["exact"], h["n"])), sum(h["n"] for h in hits)
            h |= {"n": len(self.holds(h)[0]), "typed": typed}
            if h["called"]:  # typing Duke Realty finds Duke Realty, and says that it is Prologis
                h |= {"name": h["known"], "known": "", "typed": h["n"]}
            best.append(h)
        # One building that Dallas holds for Link Logistics doesn't make the two one
        best = [h for h in best if 50 * h["typed"] >= h["n"]] or best
        best = sorted(best, key=lambda h: (not h["exact"], -h["typed"]))[:limit]
        for h in best:
            town = re.search(r", ([^,]+, [A-Z]{2})(?: \d{5})?$", h["mail"])
            twin = sum(o["name"] == h["name"] for o in best) > 1
            h["town"] = town[1] if twin and town else ""
        return best
