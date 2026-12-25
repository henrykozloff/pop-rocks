"""Letters ready to send, to the owner of a building or of several, and to the utility outside one. They ask what the page
asks, with the address and the numbers filled in, and leave a blank for whoever signs them."""

from __future__ import annotations

import re

from poprocks import power, waits
from poprocks.owners import HELD
from poprocks.plants import KINDS

SIGNED = "Thank you,\n[Your name]\n[Your phone and email]"
NOBODY = "[The owner's name and address]"
ADDRESS = "[Their address]"  # where no map has all of it
FREE = "Is that space free, or when could it be?"
MANY_FREE = "Is space in any of them free, or when could it be?"
BIGGER = "May a tenant put in bigger switchgear or solar on the roof, and who owns it when the lease ends?"
BILLS = "What was the highest demand on the last twelve power bills, in kW?"


def paper(*parts: str) -> str:
    return "\n\n".join(p for p in parts if p)


def opens(by: str | None) -> str:
    return f" They want it running by {waits.spell(by)}." if by else ""


def on_paper(owner: dict | None, to: str) -> str:
    """The parcel, and the name it is under when that isn't who the letter is `to`, so they can look it up."""
    if not owner:
        return ""
    lot = owner["parcel"] and f"parcel {owner['parcel']}"
    name = owner["name"] and owner["name"] != to and f"under the name {owner['name']}"
    told = ", ".join(t for t in (lot, name) if t)
    return f" ({told})" if told else ""


def listed(lines: list[str]) -> str:
    return "\n".join(f"- {line}" for line in lines)


def alone(place: str) -> str:
    """The place without the word building before it: "12 Elm Street, Dayton, OH" or "A building on Elm Street"."""
    called = re.sub(r"^(?:at|known as) ", "", place)
    return called if called != place else f"A building {place}"


def unspotted(place: str) -> str:
    """The place without its spot on the map, which the subject already has."""
    return re.sub(r" \([-\d., ]+\)$", "", place)


def client(b: dict, floor: int | None) -> str:
    """Who is asking, and for how much floor when the broker has said."""
    size = f" in about {floor:,} square feet" if floor else ""
    return f"I have a client who wants to run {KINDS[b['plant']['kind']]['one']}{size}, and"


def envelope(owner: dict) -> str:
    return f"{owner['to']}\n{owner['post'] or ADDRESS}"


def to_owner(b: dict, by: str | None) -> str:
    """On paper, since a parcel map has an address for the owner and never a phone number. `b` is one building: its
    `owner`, its `place` to go after the word building, as in "at 12 Elm Street", its `sqft`, the `suite` and the `floor`
    the client wants when someone said, the `plant` for it, the `amps` and `volts` that takes and what to `ask`. It says
    if the client `wants` those amps by name, takes a `part` of it, if it needs `more` power and if its amps are
    `known`."""
    owner, floor = b["owner"], b["floor"]
    named = owner and owner["name"]
    here = unspotted(b["place"])
    its = in_yours(b["suite"]) if b["suite"] else "a part of your building" if b["part"] else "your building"
    size = "" if floor else f" of about {b['sqft']:,} square feet"
    suits = f"{client(b, floor)} {its}{size} {here}{on_paper(owner, owner['to'] if named else '')} could suit them."
    amps = f"{b['amps']:,} amps at {b['volts']:,.0f} volts"
    takes = f"they need {amps}" if b["wants"] else "" if b["part"] else f"the whole floor would take about {amps}"
    if named and owner["title"]:  # it holds the title, and somebody else runs the building
        lease = "so could you tell me which company has the lease, and who to ask there?"
        if inside := HELD.fullmatch(owner["name"]):
            lease = f"and the map names {inside[2]} beside it. Do they have the lease, and who should I ask there?"
        size = takes and f" {takes[0].upper()}{takes[1:]}."
        asks = f"{suits}{opens(by)}{size} The title is in your name, {lease} These are my questions for them:"
    else:
        so = f", and {takes}. I'd" if takes else ", so I'd"
        asks = f"{suits}{opens(by)} What they can run there comes down to its power{so} like to ask:"
    return paper(
        envelope(owner) if named else NOBODY,
        f"Subject: Your building {b['place']}",
        "Hello,",
        asks,
        listed([FREE, *b["ask"]]),
        "A photo of the label on the main switchgear would answer most of this." if "rated for" in b["ask"][0] else "",
        SIGNED,
    )


def in_yours(suite: str) -> str:
    """The space someone named. A list often has "Building 2" where another has "Suite 2" or "Second floor, west"."""
    if re.match(r"(?:bldgs?|buildings?)\b", suite, re.I):
        return f"your {suite}"
    if re.match(r"(?:suites?|ste|units?|bays?)\b|#", suite, re.I):
        return f"{suite} in your building"
    return f"a part of your building ({suite})"


def apart(its: list[dict]) -> dict[int, str]:
    """What tells buildings at one address from each other, by their number: their name on the map, or else the spot."""
    twins = [b for b in its if any(o["place"] == b["place"] and o["id"] != b["id"] for o in its)]
    alike = lambda b: {o["id"] for o in twins if (o["place"], o["name"]) == (b["place"], b["name"])}
    return {b["id"]: b["name"] if b["name"] and len(alike(b)) == 1 else f"at {b['spot']}" for b in twins}


def one_of_many(b: dict, to: str, floor: int | None, mark: str = "") -> str:
    """A building in a list of theirs. Its own floor is only said where the letter hasn't said one for all. The `mark`
    tells it from another one at that address."""
    place = b["place"] + (f" ({mark})" if mark else "")
    where = alone(place)
    if b["suite"]:
        where = f"{b['suite']} {place if place.startswith('at ') else f'in a building {place}'}"
    size = (
        f"{b['floor']:,} of its {b['sqft']:,} square feet" if b["part"] and not floor else f"{b['sqft']:,} square feet"
    )
    return f"{where}, {size}{on_paper(b['owner'], to)}"


def one_space(b: dict) -> str:
    """The same where all of them are in one building."""
    size = f"{b['floor']:,} square feet" if b["part"] else f"all {b['sqft']:,} square feet"
    return f"{b['suite']}, {size}" if b["suite"] else size[0].upper() + size[1:]


def to_landlord(to: dict, its: list[dict], by: str | None) -> str:
    """One letter about every building of theirs on a list, each the way `to_owner` takes it. `to` says who gets it, at
    what `post`."""
    if len(its) == 1:
        return to_owner({**its[0], "owner": {**its[0]["owner"], **to}}, by)
    first, floors, volts = its[0], {b["floor"] for b in its}, {b["volts"] for b in its}
    floor = floors.pop() if len(floors) == 1 else None
    low, high = min(b["amps"] for b in its), max(b["amps"] for b in its)
    takes = f"about {low:,} amps" if low == high else f"{low:,} to {high:,} amps"
    weather = "" if low == high else ", depending on the weather there"
    if first["wants"] and len(volts) == 1:
        takes = f" They need {low:,} amps at {volts.pop():,.0f} volts."
    else:
        takes = f" That takes {takes} at {volts.pop():,.0f} volts{weather}." if floor and len(volts) == 1 else ""
    unread = any(not b["known"] and not b["part"] for b in its)
    parts, titles = [b["part"] for b in its], [b["owner"]["title"] for b in its]
    ask = [
        MANY_FREE,
        unread and "How many amps is the main switchgear in each one rated for, and at what volts?",
        any(parts)
        and f"{'How' if all(parts) else "Where they'd take a part of the building, how"} many amps can the lease "
        "promise, after what the other tenants have?",
        BIGGER if any(b["more"] for b in its) else BILLS,
    ]
    comes_down = "What they can run comes down to the power in each one"
    if all(titles):
        asks = (
            "The titles are in your name. Could you tell me which company has the lease in each one, and who to ask "
            f"there? {comes_down}, so these are my questions for them:"
        )
    else:
        asks = f"{comes_down}, so I'd like to ask:"
        ask.append(
            any(titles) and "Where you only hold the title, which company has the lease, and who do I ask there?"
        )
    many = len({b["id"] for b in its})
    if many > 1:
        subject, these, marks = f"{many} of your buildings", "these buildings of yours", apart(its)
        lines = [one_of_many(b, to["to"], floor, marks.get(b["id"], "")) for b in its]
    else:
        subject, lines = f"Your building {first['place']}", list(map(one_space, its))
        these = f"these spaces in your building {unspotted(first['place'])}{on_paper(first['owner'], to['to'])}"
    return paper(
        envelope(to),
        f"Subject: {subject}",
        "Hello,",
        f"{client(first, floor)} {these} could suit them.{opens(by)}{takes}",
        listed(lines),
        asks,
        listed([a for a in ask if a]),
        "A photo of the label on each main switchgear would answer most of this." if unread else "",
        SIGNED,
    )


def to_utility(where: str, plant: dict, need: str, has: str, ask: list[str], by: str | None) -> str:
    """The first email a new service desk gets. It says what they always ask back: where, how much and by when."""
    return paper(
        f"Subject: Power for {where}",
        "Hello,",
        f"I have a client who wants to run {KINDS[plant['kind']]['one']} on about {plant['sqft']:,} square feet at "
        f"{where}.{opens(by)}",
        f"We expect it to draw up to {power.fmt_mw(plant['mw'])}{need}. {has}".strip(),
        "Could you tell me:",
        listed(ask),
        "If you need a load form filled in for this, please send it and I will.",
        SIGNED,
    )
