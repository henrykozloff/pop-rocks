"""Reads a broker's own list of buildings: rows copied out of a spreadsheet, a file, or an email with one address a line.
Only plain rules, the same ones that read a single listing. Nothing here knows about the map yet."""

from __future__ import annotations

import csv
import io
import re
import zipfile
from functools import lru_cache
from xml.etree import ElementTree

from poprocks import listing, service
from poprocks.names import STATES

MOST = 200  # rows in one list
CELLS = 200  # columns worth reading
TOP = 40  # how far down the names of the columns can be

# ---------- one line ----------

BULLET = re.compile(r"^\s*(?:[-*•‣▪]|\d{1,3}[.)])\s+")
PLAIN = re.compile(r"^\s*(\d{1,6}\s+[A-Za-z][A-Za-z0-9 .'’-]{2,40}?)\s*(?:,|\t|$)")  # "1300 S Campus"
STATED = re.compile(r",?\s[A-Z]{2}\b(?:\s+\d{5})?")  # what has to follow one of those outside a table
# "3 miles from Highway 60", "4 drive-in doors" and "200,000 SF on Main Street" aren't addresses
NOT_ONE = re.compile(
    r"\d+\s+(?:miles?|mi|min\w*|blocks?|acres?|sf|sq|square|feet|foot|ft|dock|doors?|trailer|car|amps?|volts?|x"
    r"|drive[\s-]?(?:ins?|thrus?|ups?)|grade|overhead|level\w*|ramps?|rail|bays?|units?|suites?|spaces|stalls?|parking"
    r"|years?|buildings?|stor(?:y|ies)|tons?|cranes?|phase|percent|employees)\b",
    re.I,
)
SIZE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*([km]\b)?", re.I)
OPEN = re.compile(r"(?:avail\w*|vacan\w*|suite|unit)\W+(?:\w+\W+){0,2}$", re.I)
OPEN_AFTER = re.compile(r"^\W*(?:is |are )?(?:avail|vacan|suite|unit|for lease|space)", re.I)
SUITE = re.compile(
    r"\b((?:suites?|ste|units?|bldg|building|bay)\.?\s*#?\s*(?=[\w-]*\d|(?-i:[A-Z])\b)"
    r"(?![\w-]*(?:[.,]\d|\s*(?:amps?|sf|sq|volts?|kva|mw|k|x)\b))[\w-]+|#\s*[\w-]+)",
    re.I,
)
GOODBYE = re.compile(
    r"^\W*(?:(?:many |with )?thanks|thank you|(?:all the |all my )?best|(?:kind |warm |best )?regards|sincerely|cheers)\b[\s\w]{0,12}[,!.]*\s*$",
    re.I,
)
CONTACT = re.compile(r"@|\(\d{3}\)\s*\d{3}|\b\d{3}[.-]\d{3}[.-]\d{4}\b|\blic(?:ense)?\b|\bdre\b", re.I)


def size(cell: str) -> int | None:
    """ "200,000 SF", "200k" and "50,000 - 200,000" are all sizes. A range means its bigger end."""
    found = [listing.number(n) * {"k": 1e3, "m": 1e6}.get(k.lower(), 1) for n, k in SIZE.findall(cell)]
    return round(max(found)) if found and max(found) >= 1000 else None


def street(line: str, cell: bool = False) -> str:
    """The street address in a line, or in a `cell` of an address column, which needs less proof."""
    at = 0
    while m := listing.STREET.search(line, at):
        if not NOT_ONE.match(line, m.start()):
            return " ".join(m[1].split()).rstrip(".")
        at = m.start() + len(re.match(r"\d+", m[1])[0])
    m = PLAIN.match(BULLET.sub("", line))
    return " ".join(m[1].split()) if m and not NOT_ONE.match(m[1]) and (cell or STATED.search(line[m.end(1) :])) else ""


def whole_cell(cell: str) -> str:
    """An address cell up to its first comma, for a street no rule knows, like "375 Higway 203"."""
    s = " ".join(SUITE.sub(" ", cell.split(",")[0]).split())
    return s if re.match(r"\d{1,6}(?:-\d+)?\s+\S*[A-Za-z]", s) and len(s) <= 60 and not NOT_ONE.match(s) else ""


def around(line: str) -> list[str]:
    """What follows the street and what comes before it. One of them usually names the town."""
    line = " ".join(line.split())
    before, s, after = line.partition(street(line, True) or "\n")
    return (
        [t for t in (SUITE.sub(" ", after)[:90].strip(" ,.-:"), BULLET.sub("", before)[-60:].strip(" ,.-:")) if t]
        if s
        else []
    )


def suite(text: str) -> str:
    m = SUITE.search(text)
    return " ".join(m[1].split()) if m else ""


def without_address(text: str) -> str:
    """The words about the building alone. "1200 A Street" and "Suite 200A" aren't amps."""
    if s := street(text, True):
        text = re.sub(re.escape(s).replace(r"\ ", r"\s+"), " ", text)
    return SUITE.sub(" ", text)


# ---------- a table ----------

# Columns about somebody else, or about something other than the building
OTHERS = re.compile(
    r"\bowner|broker|\bagent|leasing|contact|e-?mail|\bphone|\bfax\b|manager|management|tenant|landlord|seller|buyer"
    r"|lender|developer|architect|mailing|compan(?:y|ies)|website|\burl\b",
    re.I,
)
PRICE = re.compile(r"\brents?\b|\brental\b|\brates?\b|price|psf|\bcost|\bnnn\b|\$|/ ?s\.?f|\btax|\bcam\b", re.I)
SECOND = re.compile(r"(?:address|addr|street)\W*(?:line)?\W*(?:2|two|ii)\b", re.I)
AREA = re.compile(r"\bs\.?f\b|\br\.?s\.?f\b|sq\.? ?f|square f|size|\barea\b|footage|\brba\b|\bgla\b", re.I)
NOT_AREA = re.compile(
    r"acre|\blot\b|\bland\b|office|clear|parking|\bsite\b|parcel|yard|mezz|\bbays?\b|market|truck|ratio|\bfar\b|typical|\bmin",
    re.I,
)
# How well the name of a column fits what we look for, the best fit first
NAMES = {
    "zip": [r"\bzip|postal"],
    "state": [r"^\W*(?:property|prop|bldg|building|site)?\W*(?:state|st)\W*(?:prov\w*|code|abbr\w*)?\W*$"],
    "city": [r"\bcity\b", r"\b(?:town|municipality)\b"],
    "volts": [r"\bvolt"],
    "amps": [r"\bamp", r"\bk\.?v\.?a\b|\bmw\b", r"power|electric", r"switchgear", r"\bservice\b"],
    "suite": [r"^\W*(?:suite|ste|unit|space|bay)\W*(?:#|no|num\w*|name|id|/)?\W*(?:suite|unit)?\W*$"],
    "address": [r"address", r"\bstreet\b", r"location", r"propert|building|\bsite\b|premises"],
}
NAMES = {role: [re.compile(p, re.I) for p in ways] for role, ways in NAMES.items()}
KNOWN = [AREA, *(p for ways in NAMES.values() for p in ways)]
SPACE = re.compile(r"avail|for lease|vacan|\bsuite|\bunit|\bspace|divisible", re.I)
WHOLE_AREA = re.compile(r"building|bldg|total|gross|\brba\b|\bgla\b|rentable", re.I)
NOT_POWER = re.compile(r"utility|provider|supplier|\brail|water|sewer|\bfire\b|\bgas\b|type|solar|lighting", re.I)
UNIT = re.compile(r"\b(kva|mva|mw|kw)\b", re.I)
SUM = re.compile(r"\b(?:sub)?totals?\b|\baverage\b|\bcount\b|^\W*sum\b", re.I)


def roles(head: list[str], rows: list[list[str]]) -> dict[str, list[int]]:
    """Which columns hold what, the likeliest first: the name says what to expect, and the cells have to agree."""
    out: dict[str, list[tuple]] = {}
    cells = lambda i: [r[i] for r in rows[:60] if i < len(r) and r[i]]
    fits = lambda i, ok: (sum(map(bool, map(ok, c))) / len(c)) if (c := cells(i)) else 0
    add = lambda role, i, rank: out.setdefault(role, []).append((rank, i))
    for i in range(min(CELLS, max(map(len, [head, *rows[:60]]), default=0))):
        name = head[i] if i < len(head) else ""
        if len(name) > 60 or re.search(r"\d{3}", name) or OTHERS.search(name):
            continue
        ranks = {role: next((k for k, p in enumerate(ways) if p.search(name)), None) for role, ways in NAMES.items()}
        if SECOND.search(name):
            add("suite", i, 1)
            continue
        if ranks["suite"] is not None:
            add("suite", i, 0)
        if ranks["zip"] is not None:
            add("zip", i, 0)
        elif ranks["volts"] is not None and not re.search(r"\bamp", name, re.I):
            add("volts", i, 0)
        elif PRICE.search(name):
            continue
        elif AREA.search(name) and not re.search(r"\bamp", name, re.I):
            if not NOT_AREA.search(name) and fits(i, size) >= 0.5:
                space = SPACE.search(name)
                add(
                    "space" if space else "sqft",
                    i,
                    0 if (space and "avail" in name.lower()) or WHOLE_AREA.search(name) else 1,
                )
            continue
        elif ranks["amps"] is not None and not NOT_POWER.search(name) and fits(i, lambda c: re.search(r"\d", c)) > 0:
            add("amps", i, ranks["amps"])
        elif ranks["city"] is not None and fits(i, lambda c: re.search(r"[a-z]{3}", c, re.I) and not size(c)) >= 0.5:
            add("city", i, ranks["city"])
        elif ranks["state"] is not None or (cells(i) and fits(i, lambda c: c.upper() in STATES) >= 0.8):
            if fits(i, lambda c: c.upper().strip(". ") in STATES or c.title() in STATES.values()) >= 0.5:
                add("state", i, 0 if ranks["state"] is not None else 1)
        # The address is the column that really has addresses in it, whatever the others are called
        share = fits(i, lambda c: street(c, True))
        if ranks["address"] is not None or share >= 0.5:
            rank = 9 if ranks["address"] is None else ranks["address"]
            add("address", i, rank if share >= 0.5 else 20 + rank)
    return {role: [i for _, i in sorted(found)] for role, found in out.items()}


@lru_cache(maxsize=4)
def table(text: str) -> dict | None:
    """The text as rows and columns, when it has a line that names the columns and the lines under it agree."""
    best = None
    for mark in "\t", ",", ";", "|":
        if mark not in text:
            continue
        rows = [r for r in cut(text, mark) if any(r)]
        for i, head in enumerate(rows[:TOP]):
            under, named = rows[i + 1 :], sum(map(bool, head))
            if not under or named < 2:
                continue
            wide = sorted(sum(map(bool, r)) for r in under[:60])[len(under[:60]) // 2]
            if wide > 1.5 * named + 1:  # a sentence with a comma in it, over lines with many
                continue
            known = [c for c in head if 0 < len(c) <= 60 and any(p.search(c) for p in KNOWN)]
            if len(known) < 2 or any(street(c, True) for c in head):
                continue
            at = roles(head, under)
            called = any(p.search(c) for c in known for p in NAMES["address"])
            if "address" in at and len(at) > (1 if called else 3) and (best is None or len(at) > len(best["at"])):
                best = {
                    "at": at,
                    "head": head,
                    "rows": under,
                    "above": "\n".join(" ".join(filter(None, r)) for r in rows[:i]),
                }
    return best


def cut(text: str, mark: str) -> list[list[str]]:
    """The cells of every line. A quote someone forgot to close ends with its line instead of swallowing the rest."""
    tidy = lambda rows: [[" ".join(c.split()) for c in r] for r in rows]
    try:
        return tidy(csv.reader(io.StringIO(text), delimiter=mark, strict=True))
    except csv.Error:
        out = []
        for line in text.splitlines():
            try:
                out += csv.reader([line], delimiter=mark, strict=True)
            except csv.Error:
                out.append([c.strip().strip('"') for c in line.split(mark)])
        return tidy(out)


COUNT = r"(?:\(?(\d{1,2})\)?\s*[x×]\s*|\((\d{1,2})\)\s*)?"
BARE = re.compile(
    rf"^\W*{COUNT}(\d{{1,3}}(?:,\d{{3}})+|\d+(?:\.\d+)?)\s*(k)?\s*\+?\s*(?:$|(?:a\b)?[\s/,-]+(\d{{3}}(?:\s*[/y]+\s*\d{{3}})?)\s*v?\b.*$)",
    re.I,
)


def said_power(cell: str, unit: str) -> dict:
    """What a cell of a power column says. "4,000+", "4k", "2 x 2000" and "4000/480V" all leave out the word amps."""
    if (m := BARE.match(cell)) and not re.search(r"\b(?:amps?|kva|mva|mw|kw)\b", cell, re.I):
        n = listing.number(m[3]) * (1000 if m[4] else 1)
        cell = f"{m[1] or m[2] or ''}{'x ' if m[1] or m[2] else ''}{n:g} {unit}{f', {m[5]} volts' if m[5] else ''}"
    return listing.power(cell)


def from_table(t: dict) -> list[dict]:
    at, out, last = t["at"], [], None
    get = lambda cells, i: cells[i] if i < len(cells) else ""
    taken = {i for role in ("address", "suite", "sqft", "space", "zip") for i in at.get(role, ())}
    speaks = [i for i, h in enumerate(t["head"]) if i not in taken and not PRICE.search(h) and not OTHERS.search(h)]
    for cells in t["rows"]:
        first = lambda role: next((c for i in at.get(role, ()) if (c := get(cells, i))), "")
        sized = lambda role: next((s for i in at.get(role, ()) if (s := size(get(cells, i)))), None)
        line, sqft, space = get(cells, at["address"][0]), sized("sqft"), sized("space")
        words = " ".join(c for c in cells if c)
        if not line and last and (sqft or space) and not SUM.search(words) and not _sums(cells, at, t["rows"]):
            line = last  # one address merged over its suites
        if not line or (SUM.search(line) and not street(line, True)):
            out.append({"text": words[:90], "street": "", "cells": cells, "aside": True})
            continue
        last = line
        told, unread, named = None, "", ""
        for i in at.get("amps", ()):
            if cell := get(cells, i):
                named = get(t["head"], i)
                unit = "amps" if re.search(r"\bamp", named, re.I) else (UNIT.search(named) or ["", "amps"])[1]
                got = said_power(cell, unit)
                if got["amps"]:
                    told = {**got, "quote": cell if len(cell) <= 90 else got["quote"]}
                    break
                unread = unread or (cell if re.search(r"\d{3}|\dk", cell) else "")
        told = told or listing.power(without_address("; ".join(get(cells, i) for i in speaks if get(cells, i))))
        if (v := first("volts")) and (volts := listing.volts(v if re.search(r"v", v, re.I) else f"{v} volts")):
            told = {**told, "volts": max([x for x in volts if x <= 600] or volts)}
        town = " ".join(v for v in (first("city"), _state(first("state")), first("zip")) if v)
        extra = " ".join(get(cells, i) for i in at.get("suite", ()))
        out.append(
            {
                "text": line,
                "street": street(line, True) or whole_cell(line),
                "cell": whole_cell(line),
                "suite": suite(line)
                or suite(extra)
                or (f"Suite {extra}" if re.fullmatch(r"\w{1,6}", extra) else extra[:24]),
                "towns": [town] if town else around(line),
                "sqft": sqft,
                "space": space,
                **told,
                "unread": "" if told["amps"] else unread[:40],
                "own": bool(re.search(r"suite|unit|space", named, re.I)),
                "cells": cells,
            }
        )
    return out


def _state(cell: str) -> str:
    return next((k for k, name in STATES.items() if cell.strip(". ").lower() in (k.lower(), name.lower())), cell)


def _sums(cells: list[str], at: dict, rows: list[list[str]]) -> bool:
    """A last row that adds up a column, with nothing to say so."""
    for i in (*at.get("sqft", ()), *at.get("space", ())):
        sizes = [size(r[i]) or 0 for r in rows if i < len(r) and r is not cells]
        if i < len(cells) and len(sizes) > 1 and abs((size(cells[i]) or 0) - sum(sizes)) <= len(sizes):
            return True
    return False


# ---------- an email, or lines without names over the columns ----------


def groups(text: str) -> tuple[list[list[str]], list[str], list[str]]:
    """The lines about each building, with the one that has its address first. Then the words above the list, and the
    lines after a goodbye. A heading over an address belongs to the building under it."""
    parts, tail, over = [[]], [], False
    for line in text.splitlines():
        line = BULLET.sub("", line).strip()
        over = over or (bool(GOODBYE.match(line)) and any(street(x) for p in parts for x in p))
        if over:
            tail.append(line)
        elif line:
            parts[-1].append(line)
        elif parts[-1]:
            parts.append([])
    found, above, loose = [], [], []
    sized = lambda lines: any(listing.SQFT.search(x) for x in lines)
    for part in filter(None, parts):
        on = [i for i, line in enumerate(part) if street(line)]
        if not on:
            # Details set apart by an empty line go to the building over them, unless it already has its own
            if found and not sized(found[-1]):
                found[-1] += part
            else:
                loose += part
            continue
        lead = on[0]
        heads = lead and on[-1] == len(part) - 1 and all(b - a - 1 == lead for a, b in zip(on, on[1:]))
        start = len(found)
        for a, b in zip(on, [*on[1:], len(part)]):
            found.append([part[a], *([] if heads and len(on) > 1 else part[a + 1 : b])])
        if heads and len(on) > 1:
            for k, i in enumerate(on):
                found[start + k] += part[i - lead : i]
        elif lead and (start or len(on) == 1 and sized(part[:lead])):
            found[start] += part[:lead]
        else:
            above += part[:lead]
        if loose:
            if sized(loose) and not sized(found[start]):
                found[start] += loose
            elif start:
                found[start - 1] += loose
            else:
                above += loose
            loose = []
    if found:
        found[-1] += loose
    else:
        above += loose
    return found, above, tail


def from_lines(text: str) -> tuple[list[dict], str]:
    found, above, _ = groups(text)
    some = any(listing.SQFT.search(x) for lines in found for x in lines)
    out = []
    for lines in found:
        whole = "\n".join(lines)
        about = without_address(lines[0]) + "\n" + "\n".join(map(without_address, lines[1:]))
        sizes = [(listing.number(m[1]), m) for m in listing.SQFT.finditer(whole)]
        told = listing.power(about)
        if some and not sizes and not told["amps"] and CONTACT.search(whole):  # the broker's own office
            out.append({"text": lines[0][:90], "street": "", "cells": [" ".join(whole.split())], "aside": True})
            continue
        most = max((s for s, _ in sizes), default=None)
        part = [
            s for s, m in sizes if s < most and (OPEN.search(whole[: m.start()]) or OPEN_AFTER.match(whole[m.end() :]))
        ]
        named = street(lines[0])
        out.append(
            {
                "text": lines[0],
                "street": named,
                "cell": "",
                "suite": suite(lines[0].partition(named)[2]),
                "towns": [*around(lines[0]), *(x[:90] for x in lines[1:3])],
                "sqft": most and round(most),
                "space": round(max(part)) if part else None,
                **told,
                "unread": "",
                "own": False,
                "cells": [" ".join(whole.split())],
            }
        )
    return out, "\n".join(above)


def read(text: str) -> dict:
    """The rows of a list, the words above it, and what its columns were called. Rows without an address are kept
    `aside`, so nothing goes missing without a word."""
    if t := table(text):
        rows, head, above = from_table(t), t["head"], t["above"]
        wide = max(map(len, [head, *(r["cells"] for r in rows)]))
        head = [*head, *[""] * wide][:wide]
    else:
        rows, above = from_lines(tidy(text))
        head = ["Your list"]
    real = [r for r in rows if not r.get("aside")]
    _shared(real)
    return {
        "rows": real[:MOST],
        "aside": [r for r in rows if r.get("aside")],
        "left": max(0, len(real) - MOST),
        "head": head,
        "above": above,
    }


def _shared(rows: list[dict]) -> None:
    """Suites of one building with different amps have their own service. The same amps on each is the building's."""
    same = {}
    for r in rows:
        if r["street"] and r["amps"]:
            same.setdefault((r["street"].lower(), *r["towns"][:1]), []).append(r)
    for group in same.values():
        for r in group:
            r["own"] = r["own"] or len({g["amps"] for g in group}) > 1 or bool(r["suite"] and len(group) == 1)


def tidy(text: str) -> str:
    """Cells copied without the row that names them: a bare "200,000" between tabs is a size."""
    bare = lambda c: f"{c.strip()} SF" if re.fullmatch(r"\s*(\d{1,3}(,\d{3})+|\d{6,7})\s*", c) else c.strip()
    return "\n".join(", ".join(map(bare, line.split("\t"))) if "\t" in line else line for line in text.splitlines())


def is_one(text: str) -> bool:
    """A single listing names one building, and maybe the broker's own office. A list is mostly addresses."""
    if table(text):
        return False
    lines = [line for line in text.splitlines() if line.strip()]
    return sum(bool(street(line)) for line in lines) < max(2, 0.3 * len(lines))


# ---------- what a row means for the building it is about ----------

WHOLE = 0.85  # a size this close to the roof's means the whole building
SMALL = 50_000  # square feet. Under this nobody publishes what a building usually has


def terms(r: dict, row: dict, how: str) -> tuple[dict, list[str]]:
    """What to ask of a building's page so that it answers for this row, and what a reader should know about it.
    `share_of` is the building's amps when the row's own number is only a part of them."""
    roof, amps, notes = row["sqft"], r["amps"], []
    fit = {"amps": amps, "volts": r["volts"] if r["volts"] != service.VOLTS else None, "space": None, "main": None}
    whole, space, share_of = r["sqft"], r["space"], None
    if space and whole and space >= WHOLE * whole:
        space = None
    if not whole or (not space and 5000 <= whole < WHOLE * roof):
        whole, space, alone = roof, space or whole, True  # one size, smaller than the roof
    else:
        alone = False
    if space and not 5000 <= space < WHOLE * roof:
        space = None
    big = whole > roof / WHOLE
    if big and how != "town":
        notes.append(
            f"Your list says {whole:,} sq ft, but this roof covers {roof:,}. The rest may be next door or upstairs."
        )
    if space:
        fit["space"] = space
        part = round(amps * space / whole, -1) if amps else 0
        if amps and (alone or r["own"]):
            if part < 0.8 * amps:
                notes.append(
                    f"{amps:,.0f} amps was read as this space's own. If it is the whole building's, an even share is {part:,.0f}."
                )
        elif amps and (big or whole < WHOLE * roof):
            fit["amps"], share_of = float(max(50, part)), amps
        elif amps:
            fit.update(amps=None, main=amps)
    elif amps and big:
        fit["amps"], share_of = float(max(50, round(amps * roof / whole, -1))), amps
    return {**fit, "share_of": share_of}, notes


def unplaced(r: dict, spot: dict | None) -> tuple[dict | None, str]:
    """A row that isn't on the map still gets an answer when it says how big it is and where."""
    said, amps = r["space"] or r["sqft"], r["amps"]
    if not spot:
        return None, "It isn't on the map, and the line doesn't name a town or a state Pop Rocks knows."
    if not said:
        return None, "It isn't on the map, and the line doesn't say how big it is."
    if said < 5000 or (said < SMALL and not amps):
        return None, "Pop Rocks only knows buildings of 50,000 square feet or more. Add its amps to get an answer."
    blank = {"id": 0, "use": "", "name": "", "zip": "", "height": None, "street": ""}
    return {**blank, **spot, "sqft": max(said, r["sqft"] or 0), "address": r["street"] or r["text"][:60]}, "town"


# ---------- spreadsheets ----------

SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def from_sheet(file: bytes) -> dict:
    """The sheet of an Excel workbook that has a list of buildings in it, as text with a tab between cells: the first one
    in plain sight with a column of addresses, or else the first with anything in it. A workbook is a zip of XML."""
    try:
        with zipfile.ZipFile(io.BytesIO(file)) as z:
            if sum(i.file_size for i in z.infolist()) > 80_000_000:
                raise ValueError("That workbook is too big. Copy the rows you need and paste them instead.")
            names = z.namelist()
            read_xml = lambda name: ElementTree.fromstring(z.read(name))
            words = lambda e: "".join(t.text or "" for t in e.iter(f"{SHEET}t"))
            shared = [words(e) for e in read_xml("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in names else []
            full = []
            for title, name in _sheets(names, read_xml):
                rows = [_row(r, shared, words) for r in read_xml(name).iter(f"{SHEET}row")]
                if any(any(r) for r in rows):
                    out = io.StringIO()
                    csv.writer(out, delimiter="\t", lineterminator="\n").writerows(rows)
                    full.append({"text": out.getvalue(), "sheet": title})
            if full:
                pick = next((f for f in full if table(f["text"])), full[0])
                return {**pick, "sheet": pick["sheet"] if len(full) > 1 else ""}
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, IndexError):
        raise ValueError("That file couldn't be opened as a spreadsheet. Copy the rows and paste them instead.")
    raise ValueError("That workbook has no rows in it.")


def _sheets(names: list[str], read_xml) -> list[tuple[str, str]]:
    """The name and the file of each sheet, in the order of their tabs, without the hidden ones."""
    if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
        files = {r.get("Id"): r.get("Target", "").lstrip("/") for r in read_xml("xl/_rels/workbook.xml.rels")}
        found = [
            (s.get("name", ""), f if f.startswith("xl/") else f"xl/{f}")
            for s in read_xml("xl/workbook.xml").iter(f"{SHEET}sheet")
            if s.get("state", "visible") == "visible" and (f := files.get(s.get(REL), ""))
        ]
        if found := [s for s in found if s[1] in names]:
            return found
    files = [n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)]
    return [("", n) for n in sorted(files, key=lambda n: int(re.search(r"\d+", n)[0]))]


def _row(row, shared: list[str], words) -> list[str]:
    out = []
    for c in row.iter(f"{SHEET}c"):
        at = 0
        for letter in re.match(r"[A-Z]*", c.get("r") or "")[0]:
            at = at * 26 + ord(letter) - 64
        if at > CELLS:
            break
        out += [""] * (max(at, 1) - 1 - len(out))
        v = c.find(f"{SHEET}v")
        if c.get("t") == "inlineStr":
            value = words(c)
        elif v is None or v.text is None:
            value = ""
        elif c.get("t") == "s":
            value = shared[int(v.text)]
        else:
            value = re.sub(r"\.0+$", "", v.text)
        out.append(" ".join(value.split()))
    return out
