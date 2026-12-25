"""Letters ready to send, one to the owner of a building and one to the utility outside it. They ask what the page asks,
with the address and the numbers filled in, and leave a blank for whoever signs them."""

from __future__ import annotations

from poprocks import power, waits
from poprocks.plants import KINDS

SIGNED = "Thank you,\n[Your name]\n[Your phone and email]"


def paper(*parts: str) -> str:
    return "\n\n".join(p for p in parts if p)


def opens(by: str | None) -> str:
    return f" They want it running by {waits.spell(by)}." if by else ""


def to_owner(owner: dict | None, place: str, plant: dict, ask: list[str], by: str | None) -> str:
    """On paper, since a parcel map has an address for the owner and never a phone number. The place follows the word
    building, as in "at 12 Elm Street"."""
    named = owner and owner["name"]
    lot = f" (parcel {owner['parcel']})" if owner and owner["parcel"] else ""
    wants = (
        f"I have a client who wants to run {KINDS[plant['kind']]['one']} in about {plant['sqft']:,} square feet, and"
    )
    if named and owner["aside"]:  # it holds the title, and somebody else runs the building
        asks = (
            f"{wants} the building {place}{lot} could suit them.{opens(by)} The title is in your name. Could you tell me "
            "which company has the lease, and who to ask there? These are my questions for them:"
        )
    else:
        asks = (
            f"{wants} your building {place}{lot} could suit them.{opens(by)} What they can run there comes down to its "
            "power, so I'd like to ask:"
        )
    return paper(
        f"{owner['name']}\n{owner['mail']}".strip() if named else "[The owner's name and address]",
        f"Subject: Your building {place}",
        "Hello,",
        asks,
        "\n".join(ask),
        "A photo of the label on the main switchgear would answer most of this." if "rated for" in ask[0] else "",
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
        "\n".join(ask),
        "If you need a load form filled in for this, please send it and I will.",
        SIGNED,
    )
