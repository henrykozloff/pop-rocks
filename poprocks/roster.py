"""Reads a broker's own list of buildings: rows copied out of a spreadsheet, a file, or an email with one address a line.
Only plain rules, the same ones that read a single listing. Nothing here knows about the map yet."""

from __future__ import annotations

import csv
import io
import re
import zipfile
from xml.etree import ElementTree

from poprocks import listing, service
from poprocks.buildings import is_factory

MOST = 200  # rows in one list
CELLS = 40  # columns worth reading
# What a column holds, by the words at its top. The first that fits wins
PRICE = re.compile(
    r"rent|rate|price|psf|cost|nnn|\$|/ ?s\.?f|tax|\bcam\b|acre|\blot\b|\bland\b|office|clear|parking", re.I
)
AREA = r"(?:\bs\.?f\b|\brsf\b|sq\.? ?f|square f|size|area|footage)"
ROLES = {
    "zip": re.compile(r"\bzip|postal", re.I),
    "state": re.compile(r"^\s*(state|st)\s*$", re.I),
    "city": re.compile(r"\b(city|town|municipality)\b", re.I),
    "volts": re.compile(r"\bvolt", re.I),
    "amps": re.compile(r"\bamp|power|electric|switchgear|\bservice\b|\bkva\b|\bmw\b", re.I),
    "space": re.compile(rf"(?:avail|suite|space|vacan|unit|divisible).*{AREA}|{AREA}.*avail", re.I),
    "sqft": re.compile(rf"{AREA}|\brba\b|\bgla\b", re.I),
    "address": re.compile(r"address|street|location|propert|building|\bsite\b|premises", re.I),
}
UNIT = re.compile(r"\b(kva|mva|mw|kw)\b", re.I)
BULLET = re.compile(r"^\s*(?:[-*•‣▪]|\d{1,3}[.)])\s+")
PLAIN = re.compile(r"^\s*(\d{1,6}\s+[A-Za-z][A-Za-z0-9 .'’-]{2,40}?)\s*(?:,|\t|$)")  # "1300 S Campus"
STATED = re.compile(r",?\s[A-Z]{2}\b(?:\s+\d{5})?")  # what has to follow one of those outside a table
# "3 miles from Highway 60" and "200,000 SF on Main Street" aren't addresses
NOT_ONE = re.compile(
    r"\d+\s+(?:miles?|mi|min\w*|blocks?|acres?|sf|sq|square|feet|ft|dock|doors?|trailer|car|amps?|x)\b", re.I
)
SIZE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*([km]\b)?", re.I)
OPEN = re.compile(r"(?:avail\w*|vacan\w*|suite|unit)\W+(?:\w+\W+){0,2}$", re.I)
OPEN_AFTER = re.compile(r"^\W*(?:is |are )?(?:avail|vacan|suite|unit|for lease|space)", re.I)


def size(cell: str) -> int | None:
    """ "200,000 SF", "200k" and "50,000 - 200,000" are all sizes. A range means its bigger end."""
    found = [listing.number(n) * {"k": 1e3, "m": 1e6}.get(k.lower(), 1) for n, k in SIZE.findall(cell)]
    return round(max(found)) if found and max(found) >= 1000 else None


def columns(row: list[str]) -> dict[str, int]:
    """Which column holds what, if this row is the top of a table."""
    at = {}
    for i, head in enumerate(row[:CELLS]):
        if not head.strip() or len(head) > 60 or re.search(r"\d{3}", head) or PRICE.search(head):
            continue
        role = next((r for r, says in ROLES.items() if says.search(head)), None)
        if role == "address" and "address" in at and "address" not in head.lower():
            continue  # "Property address" beats "Building name"
        if role and (role not in at or role == "address"):
            at[role] = i
    return at


def table(text: str) -> dict | None:
    """The text as rows and columns, when it has a line that names the columns."""
    best = None
    for mark in "\t", ",", ";", "|":
        try:
            rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), delimiter=mark, strict=False)]
        except csv.Error:
            continue
        rows = [r for r in rows if any(r)]
        for i, r in enumerate(rows[:12]):
            at = columns(r)
            if "address" in at and len(at) > 1 and (best is None or len(at) > len(best["at"])):
                best = {"at": at, "head": r, "rows": rows[i + 1 :], "above": " ".join(" ".join(t) for t in rows[:i])}
    return best


def from_table(t: dict) -> list[dict]:
    at, out = t["at"], []
    unit = UNIT.search(t["head"][at["amps"]]) if "amps" in at else None
    for cells in t["rows"]:
        cell = lambda role: cells[at[role]] if role in at and at[role] < len(cells) else ""
        if not cell("address"):
            continue
        amps, volts = cell("amps"), cell("volts")
        if re.fullmatch(r"[\d,.]+", amps):
            amps += f" {unit[1] if unit else 'amps'}"
        if re.fullmatch(r"[\d,./ ]+", volts):
            volts += " volts"
        everything = "; ".join(c for c in cells if c)
        out.append(
            {
                "text": cell("address"),
                "street": street(cell("address"), True),
                "town": " ".join(v for v in (cell("city"), cell("state"), cell("zip")) if v) or after(cell("address")),
                "sqft": size(cell("sqft")),
                "space": size(cell("space")),
                "power": f"{amps}, {volts}" if amps else everything,
                "cells": cells,
            }
        )
    return out


def street(line: str, cell: bool = False) -> str:
    """The street address in a line, or in a `cell` of an address column, which needs less proof."""
    for m in listing.STREET.finditer(line):
        if not NOT_ONE.match(m[1]):
            return " ".join(m[1].split()).rstrip(".")
    m = PLAIN.match(BULLET.sub("", line))
    return " ".join(m[1].split()) if m and not NOT_ONE.match(m[1]) and (cell or STATED.search(line[m.end(1) :])) else ""


def after(line: str) -> str:
    """What follows the street, where the town usually is."""
    s = street(line, True)
    return " ".join(line.split()).partition(s)[2][:90].strip(" ,.-") if s else ""


def from_lines(text: str) -> tuple[list[dict], str]:
    """One building starts at every line with a street address, and the lines under it belong to it."""
    above, groups = [], []
    for line in text.splitlines():
        line = BULLET.sub("", line).strip()
        if not line:
            continue
        if street(line):
            groups.append([line])
        elif groups:
            groups[-1].append(line)
        else:
            above.append(line)
    out = []
    for lines in groups:
        whole = "\n".join(lines)
        sizes = [(listing.number(m[1]), m) for m in listing.SQFT.finditer(whole)]
        most = max((s for s, _ in sizes), default=None)
        part = [
            s for s, m in sizes if s < most and (OPEN.search(whole[: m.start()]) or OPEN_AFTER.match(whole[m.end() :]))
        ]
        out.append(
            {
                "text": lines[0],
                "street": street(lines[0]),
                "town": after(lines[0]) or (lines[1][:90] if len(lines) > 1 else ""),
                "sqft": most and round(most),
                "space": round(max(part)) if part else None,
                "power": whole,
                "cells": [" ".join(whole.split())],
            }
        )
    return out, " ".join(above)


def read(text: str) -> dict:
    """The rows of a list, the words above it, and what its columns were called."""
    if t := table(text):
        rows, head, above = from_table(t), t["head"], t["above"]
    else:
        rows, above = from_lines(tidy(text))
        head = ["Your list"]
    for r in rows:
        told = listing.power(r.pop("power"))
        r.update(amps=told["amps"], volts=told["volts"], quote=told["quote"])
    return {"rows": rows[:MOST], "left": max(0, len(rows) - MOST), "head": head, "above": above}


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
    """What to ask of a building's page so that it answers for this row, and what a reader should know about it."""
    roof, said, amps, notes = row["sqft"], r["space"] or r["sqft"], r["amps"], []
    fit = {"amps": amps, "volts": r["volts"] if r["volts"] != service.VOLTS else None, "space": None, "main": None}
    if how == "street":
        notes.append("Found by its street and size, so check that it is the right roof.")
    if how == "town":
        notes.append(
            f"Not on the map. This comes from its size and the weather {f'in {row["city"]}' if row['city'] else 'in the middle of its state'}."
        )
        return fit, notes
    if said and 5000 <= said < WHOLE * roof:
        fit["space"] = said
        whole = service.usual_amps(roof, None, r["volts"] or service.VOLTS, is_factory(row))
        if amps and amps >= 0.75 * whole:  # more than a part of a building gets, so it is the building's
            fit.update(amps=None, main=amps)
            notes.append(f"{amps:,.0f} amps was read as the whole building's, and this space gets an even share.")
    elif said and said > roof / WHOLE:
        notes.append(
            f"The list says {said:,} sq ft, but this roof covers {roof:,}. The rest may be next door or upstairs."
        )
        if amps:
            fit["amps"] = float(max(50, round(amps * roof / said, -1)))
            notes.append(f"This roof gets its share of the {amps:,.0f} amps.")
    return fit, notes


def unplaced(r: dict, town: dict | None) -> tuple[dict | None, str]:
    """A row that isn't on the map still gets an answer when it says how big it is and where."""
    said = r["space"] or r["sqft"]
    if not town:
        return None, "It isn't on the map, and the line doesn't name a town Pop Rocks knows."
    if not said:
        return None, "It isn't on the map, and the line doesn't say how big it is."
    if said < 5000 or (said < SMALL and not r["amps"]):
        return None, "Pop Rocks only knows buildings of 50,000 square feet or more. Add its amps to get an answer."
    city, _, state = town["label"].rpartition(", ")
    spot = {"id": 0, "lon": town["lon"], "lat": town["lat"], "sqft": said, "address": r["street"] or r["text"][:60]}
    blank = {"use": "", "name": "", "zip": "", "height": None, "street": ""}
    return {**blank, **spot, "city": city, "state": state}, "town"


# ---------- spreadsheets ----------

SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def from_sheet(file: bytes) -> str:
    """The first sheet of an Excel workbook with rows in it, as text with a tab between cells. A workbook is a zip of XML."""
    try:
        with zipfile.ZipFile(io.BytesIO(file)) as z:
            if sum(i.file_size for i in z.infolist()) > 80_000_000:
                raise ValueError("That workbook is too big. Copy the rows you need and paste them instead.")
            names = z.namelist()
            read_xml = lambda name: ElementTree.fromstring(z.read(name))
            words = lambda e: "".join(t.text or "" for t in e.iter(f"{SHEET}t"))
            shared = [words(e) for e in read_xml("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in names else []
            sheets = sorted(
                (n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
                key=lambda n: int(re.search(r"\d+", n)[0]),
            )
            for name in sheets:
                rows = [_row(r, shared, words) for r in read_xml(name).iter(f"{SHEET}row")]
                if any(any(r) for r in rows):
                    out = io.StringIO()
                    csv.writer(out, delimiter="\t", lineterminator="\n").writerows(rows)
                    return out.getvalue()
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, IndexError):
        raise ValueError("That file couldn't be opened as a spreadsheet. Copy the rows and paste them instead.")
    raise ValueError("That workbook has no rows in it.")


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
