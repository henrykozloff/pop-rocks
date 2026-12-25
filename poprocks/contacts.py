"""The phone number of each utility and its page for new or bigger business service, every one read on the utility's own
website. data/truth/contacts.csv is the list and scripts/build_contacts.py checks it and packs it for the app."""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache

from poprocks.atlas import APP_DATA


@lru_cache
def _book() -> dict[tuple[str, str], dict]:
    rows = json.loads((APP_DATA / "contacts.json").read_bytes())["rows"]
    return {(r.pop("utility"), r.pop("state")): {**r, "read": month(r["read"])} for r in rows}


def month(read: str) -> str:
    """2026-12 the way the app says it."""
    return f"{date.fromisoformat(read + '-01'):%B %Y}"


def of(utility: str | None, state: str | None) -> dict | None:
    """How to reach a utility in a state. None where nothing about it is confirmed, and an empty phone where only its
    website is."""
    return _book().get((utility, state))
