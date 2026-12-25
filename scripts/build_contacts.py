"""Builds data/app/contacts.json: how to reach each utility about new or bigger electric service.

Every row of data/truth/contacts.csv was read on the utility's own website: the phone number with the words around it and
the page that prints it, the page about new service, and the month. A number that couldn't be read there is left empty,
never filled in from anywhere else.

Usage (from the repo root):
  python scripts/build_contacts.py            # check the rows and pack them for the app
  python scripts/build_contacts.py --check    # open every page again and list the numbers that are gone from it
"""

import csv
import html
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROWS, OUT = ROOT / "data" / "truth" / "contacts.csv", ROOT / "data" / "app" / "contacts.json"
KEEP = ("utility", "state", "phone", "phone_for", "phone_page", "page", "page_about", "site", "read")
PHONE_FOR = {"new service", "business customers", "customer service", "main office"}
PAGE_ABOUT = {"new business service", "new service", "business customers", "contact"}
BROWSER = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) pop-rocks-data/1.0"}


def wrong(r: dict) -> str:
    """What is the matter with a row, or nothing."""
    if r["phone"] and not re.fullmatch(r"[2-9]\d\d-[2-9]\d\d-\d{4}", r["phone"]):
        return "not a phone number"
    if r["phone"] and digits(r["phone"]) not in digits(r["quote"]):
        return "the words around the number don't have it"
    if bool(r["phone"]) != (r["phone_for"] in PHONE_FOR) or bool(r["phone"]) != bool(r["phone_page"]):
        return "a number needs a page and says what it is for"
    if bool(r["page"]) != (r["page_about"] in PAGE_ABOUT):
        return "a page needs to say what it is about"
    if any(r[k] and not re.match(r"https?://[^\s/]+\.[a-z]+", r[k]) for k in ("phone_page", "page", "site")):
        return "not a web address"
    if not re.fullmatch(r"20\d\d-[01]\d", r["read"]):
        return "the month it was read should look like 2026-12"
    return ""


def digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def gone(r: dict) -> str:
    """Why a number can't be seen on its page any more, or nothing."""
    try:
        with urllib.request.urlopen(urllib.request.Request(r["phone_page"], headers=BROWSER), timeout=40) as page:
            text = html.unescape(page.read().decode("utf8", "replace"))
    except Exception as e:
        return f"the page didn't open ({e})"
    return "" if digits(r["phone"]) in digits(re.sub(r"<[^>]*>", "", text)) else "the number isn't on the page"


def main():
    rows = list(csv.DictReader(ROWS.open()))
    problems = [f"{r['utility']}, {r['state']}: {why}" for r in rows if (why := wrong(r))]
    if len({(r["utility"], r["state"]) for r in rows}) < len(rows):
        problems.append("a utility is in there twice")
    if problems:
        sys.exit("\n".join(problems))
    called = [r for r in rows if r["phone"]]
    if "--check" in sys.argv:
        with ThreadPoolExecutor(16) as pool:
            for r, why in zip(called, pool.map(gone, called)):
                if why:
                    print(f"{r['utility']}, {r['state']}: {why}, {r['phone_page']}")
        return
    packed = [{k: r[k] for k in KEEP} for r in rows if r["phone"] or r["page"] or r["site"]]
    OUT.write_text(json.dumps({"rows": packed}, separators=(",", ":"), ensure_ascii=False))
    print(f"{len(packed)} utilities, {len(called)} with a phone number, {OUT.stat().st_size / 1e3:.0f} KB")


if __name__ == "__main__":
    main()
