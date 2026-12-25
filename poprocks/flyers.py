"""The words in a broker's PDF, so a flyer can be read like a listing somebody pasted. The file is read here and kept
nowhere."""

from __future__ import annotations

import io
import logging
import re
import time
from collections import Counter

from pypdf import PageObject, PdfReader
from pypdf.errors import LimitReachedError

from poprocks import columns, listing, service
from poprocks.roster import CONTACT, GOODBYE, LEGAL, TOWN, Unread, lead

LARGEST = 80_000_000  # bytes. A brochure full of photos can be big
LONGEST = 400_000  # characters. A flyer has a few thousand, and a report about fifty buildings can have a page for each
PAGES = 120
SECONDS = 20
FEW = 30  # letters. A scan has none, or only those of a stamp on it
SCAN = "That PDF is a picture, without any words Pop Rocks could read. Type its address, and the amps if it says them."
LOCKED = "That PDF has a password on it. Save a copy without one, or paste its text."
BROKEN = "That PDF couldn't be opened. Copy its text and paste that instead."

logging.getLogger("pypdf").setLevel(logging.ERROR)  # it has a lot to say about what is wrong with a file


def words(file: bytes) -> str:
    """The text of the first pages, in the order somebody would read them, with a blank line between two pages."""
    try:
        pdf = PdfReader(io.BytesIO(file))
        if pdf.is_encrypted and not pdf.decrypt(""):  # most only ask not to be changed, and open without a password
            raise Unread(LOCKED)
        start, pages, names, tables = time.monotonic(), [], [], []
        for page in pdf.pages[:PAGES]:
            try:
                plain = page.extract_text() or ""
                lines, names = tabled(page, names)
            except LimitReachedError:  # a site plan with a million lines in it
                plain, lines = "", []
            tables += [lines] if lines else []
            pages.append(lines or typed(plain))
            if time.monotonic() - start > SECONDS or sum(len(line) for page in pages for line in page) > LONGEST:
                break
    except Unread:
        raise
    except Exception:  # there is no end to what can be wrong inside someone's file
        raise Unread(BROKEN)
    if len(tables) >= len(pages) / 2:  # a list with a cover, and not a flyer that ends with the buildings around it
        pages = tables
    text = "\n\n".join("\n".join(lines) for lines in without_office(once(pages)) if lines)[:LONGEST]
    if len(re.sub(r"\W", "", text)) < FEW:
        raise Unread(SCAN)
    return text


def tabled(page: PageObject, names: list) -> tuple[list[str], list]:
    """The lines of a page with a table on it, with a tab between two cells, and the names of its columns for the next
    page. Nothing when it has no table."""
    wide = page.extract_text(extraction_mode="layout")
    rows, names, at = columns.table(wide, names)
    if not rows:
        return [], names
    return [*typed("\n".join(wide.splitlines()[:at])), "\t".join(n[2] for n in names), *map("\t".join, rows)], names


def is_office(street: str, pages: list[list[str]]) -> bool:
    """Whether an address is the broker's own, with a phone number or an email near it wherever it stands."""
    at = [
        lines[max(0, i - 5) : i + 6] for lines in pages for i, line in enumerate(lines) if lead(line).lower() == street
    ]
    return all(CONTACT.search("\n".join(near)) for near in at)


POWER = re.compile(r"\d\s*(?:amp|a\b|kva|kw|mw|v\b|volt)", re.I)  # two buildings can both say this
# "11912 Industrial Direct 2,550" is a suite in the table of a listing service, and not an address
A_SPACE = re.compile(r"\S+ (?:industrial|office|flex|retail) (?:direct|sublet|sublease|relet|new)\b", re.I)
# How a PDF writes two letters that are printed as one
JOINED = str.maketrans({"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\u00ad": ""})


A_WAY = re.compile(rf"(\d+)([NSEW](?=[A-Z]{{4}}))?([A-Z]{{3,}}?)({listing.WAY})", re.I)


def closed_up(line: str) -> str:
    """A heading with a space between its letters: "7 3 8 N H I G H L A N D AV E , A U R O R A , I L 6 0 5 0 6"."""
    parts = line.split()
    if len(parts) < 8 or sum(len(p) == 1 for p in parts) < 0.7 * len(parts) or sum(p.isalpha() for p in parts) < 5:
        return line
    words = re.split(r"[,|]", "".join(parts))
    if m := A_WAY.fullmatch(words[0]):
        words[0] = " ".join(filter(None, m.groups()))
    return ", ".join(re.sub(r"^([A-Z]{2})(\d{5})$", r"\1 \2", word) for word in words)


# Words with a shadow under them are in there twice
SHADOW = re.compile(r"^(.{4,}?)\s?\1$|^(.{10,}?)\s?\2(?=\s)")


# The names over the numbers of one building: "TOTAL SF OFFICE SF DOCK DOORS CLEAR HEIGHT"
OVER = re.compile(
    rf"(?=.*\b(?:office|dock|door|clear|rate|warehouse)\b)(?:(?:total|building|available) )?{listing.FEET}(?-i:(?: [A-Z(/&][^\s\d]*){{3,}})",
    re.I,
)


# "SITE PLAN1637 Birch Parkway", two headings that a PDF keeps without a space between them
STUCK = re.compile(r"(?<=[A-Za-z]{3})(?=\d{2,5} (?:[NSEW]\.? )?[A-Z])")
A_DRAWING = re.compile(r"\.(?:dwg|dgn|rvt|indd)\b|\\[^\\\s]+\\", re.I)  # the name of the file a plan was drawn in


def unstuck(line: str) -> str:
    """The line with a space before an address that is tied to the word in front of it."""
    if (m := STUCK.search(line)) and not lead(line) and lead(line[m.start() :]):
        return f"{line[: m.start()]} {line[m.start() :]}"
    return line


def typed(page: str) -> list[str]:
    """The lines of one page the way somebody would type them."""
    out, sized = [], False
    for line in page.translate(JOINED).splitlines():
        line = SHADOW.sub(r"\1\2", closed_up(" ".join(line.split()).lstrip("> ")))  # which isn't a quoted email here
        if A_DRAWING.search(line):
            continue
        line = unstuck(line)
        line = re.sub(r"(\d) (?=\.\d+ (?:miles?|acres?|hours?)\b)", r"\1", line)
        listed = re.match(
            r"\d{1,2}[.)]? (\d{2,5}\b.*)", line
        )  # "3 1200 Main St", its place in the list and its address
        line = listed[1] if listed and lead(listed[1]) else line
        if OVER.fullmatch(line):
            sized = True
            continue
        sized = sized and not lead(line)
        if sized:  # "21,877 10,730 5 1 20'"
            line = re.sub(r"^(\d{1,3},\d{3})(?= [\d,]+\b)", r"\1 SF", line)
        if line and not A_SPACE.match(line) and not LEGAL.match(line) and not GOODBYE.match(line):
            out.append(line)
    return unwrapped(out)


# "Building 1-3614 Preston Highway" is number 3614
OF_PARK = re.compile(r"\b((?:building|bldg)\.? \w{1,3}) ?- ?(\d{3,5} [A-Z].*)$", re.I)
TIED_ON = re.compile(r"(?<=[a-z])-(?=\d{3,5} [A-Z])")  # "I-265 Logistics Center-5919 Highway 31"
ENDS = re.compile(r"\b\d{2,6}(?: [\w.'’]+){1,4}$|[a-z]-\d{3,5}$")  # "1004 E Blue", with "Lick Road" on the next line
WAY_ON = re.compile(rf"(?:[A-Z][\w.'’]* ){{0,2}}{listing.WAY}\b\.?(?: \d{{1,3}})?$", re.I)
UNIT_ON = re.compile(r"(?:amps?|volts?|kva|sq\.? ?ft|s\.?f|square f(?:ee|oo)t)\b", re.I)
UNFINISHED = re.compile(r"(?:\b(?:to|of|with|and|for|the|an?|in|at|by|or|is|up|from)|[,&/])$", re.I)
GOES_ON = re.compile(r"(?:to|of|with|and|for|or|by|from|per)\b")
TWO_WORDS = re.compile(r"\b(?:drive|cross|pre|non|multi|single|high|three|two|all|build|built|semi|owner|well)-$", re.I)


def unwrapped(lines: list[str]) -> list[str]:
    """The lines with the ones that go on on the next one put together. A flyer is often set in narrow columns."""
    out = []
    for line in lines:
        before = out[-1] if out and len(out[-1]) < 1000 else ""  # no paragraph is longer
        if re.search(r"[a-z]-$", before) and re.match("[a-z]", line):  # "ware-", then "house"
            out[-1] = (before if TWO_WORDS.search(before) else before[:-1]) + line
        elif (
            (UNIT_ON.match(line) and re.search(r"[a-z].* \d[\d,]*$", before, re.I))
            or (ENDS.search(before) and WAY_ON.match(line) and not lead(before))
            or (len(before) > 25 and re.match(r"[a-z]{2}|\d", line) and UNFINISHED.search(before))
            or (len(before) > 25 and GOES_ON.match(line))
            or (before and TOWN.match(line) and (before.endswith(" in") or line.startswith("In ")))
        ):
            out[-1] = f"{before} {line}"
        else:
            out.append(line)
    return [TIED_ON.sub(" - ", OF_PARK.sub(r"\2, \1", line)) for line in out]


# In a name, and not in "your legal advisors"
A_FIRM = re.compile(
    r"\b(?:Realty|Realtors?|Real Estate|Brokerage|Advisors|Associates|Partners|Company|Co\.|Inc|Group|Headquarters|Colliers"
    r"|Cushman|Newmark|Commercial Propert\w+|Presented By|Chamber|Economic Development|Authority|Architects?"
    r"|REALTY|REAL ESTATE|BROKERAGE|ADVISORS|ASSOCIATES|PARTNERS|COMPANY|INC|LLC|LLP|GROUP|HEADQUARTERS|COLLIERS|CUSHMAN|CBRE"
    r"|JLL|NEWMARK|NAI|RE/MAX|COMMERCIAL PROPERT\w+|PRESENTED BY|CHAMBER|ECONOMIC DEVELOPMENT|AUTHORITY|ARCHITECTS?)\b"
)
A_PHONE = re.compile(r"\blicen[sc]e (?:no\.? *)?#|\(\d{3}\) ?\d{3}|\b\d{3}[. -]\d{3}[. -]\d{4}\b|\+1[ -]?\d{3}|@", re.I)
A_SITE = re.compile(r"\bwww\.|(?<![@\w.-])[\w-]{3,}\.(?:com|net|org|us|biz)\b", re.I)
AN_OFFICE = re.compile(r"[.,| ]*(?:(?:(?:suite|ste|floor|fl)\b\.? *#?|# ?)\d|\d{1,2}(?:st|nd|rd|th) floor\b)", re.I)
ASK_US = re.compile(r"\bcontact:?\W*\Z", re.I)  # "For information, please contact:", right over the office
A_FIELD = re.compile(r"\W*(?:phone|tel|cell|fax|e-?mail)\b", re.I)  # "Phone:", "Email:", and then "Address:"


def same(street: str) -> str:
    """What two ways to write one address have in common: "4658 S. CUSTER RD" and "4658 South Custer Road"."""
    words = re.sub(r"[^\w ]", "", street.lower()).split()
    name = [
        w for w in words[1:] if w not in ("n", "s", "e", "w", "nw", "ne", "sw", "se", "north", "south", "east", "west")
    ]
    return f"{words[0]} {name[0][:4] if name else ''}"


def whose(lines: list[str], i: int) -> float:
    """How much an address looks like the office of whoever made the flyer, and not like the building in it."""
    line, street = lines[i], lead(lines[i])
    stop = next((n for n in range(i + 1, min(i + 5, len(lines))) if lead(lines[n])), min(i + 5, len(lines)))
    here = line.replace(street, " ")
    after, above = "\n".join([here, *lines[i + 1 : stop]]), "\n".join(lines[max(0, i - 2) : i])
    if any(map(lead, lines[max(0, i - 6) : i])):  # the phone number over it belongs to the address over that
        above = ""
    near = "\n".join([here, *lines[max(0, i - 2) : i], *lines[i + 1 : min(stop, i + 3)]])
    beside = "\n".join([here, *lines[i + 1 : min(stop, i + 2)]])
    return (
        bool(AN_OFFICE.match(line.partition(street)[2]) or AN_OFFICE.match(lines[i + 1] if i + 1 < stop else ""))
        + bool(A_PHONE.search(after))
        + bool(A_SITE.search(after))
        + bool(A_FIRM.search(f"{here}\n{above}") or ASK_US.search(above))
        + bool(A_PHONE.search(beside) and A_SITE.search(beside)) / 2  # both at once is a letterhead
        + (1 if any(map(A_FIELD.match, above.splitlines())) else 0.5) * bool(A_PHONE.search(above))
        - 1.5 * bool(listing.sizes(near))
    )


def spelled(name: str) -> str:
    """The name of a file in words: "147-LincolnDrive_Flyer.pdf" is about 147 Lincoln Drive."""
    name = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=\d)(?=[A-Z][a-z])", " ", re.sub(r"\.\w{1,5}$", "", name))
    return " ".join(re.sub(r"[_+.-]|%20", " ", name).split())


def is_single(text: str) -> bool:
    """Whether a flyer is about one address, however often it says it."""
    return "\t" not in text and len({same(street) for line in text.splitlines() if (street := lead(line))}) == 1


def without_office(pages: list[list[str]]) -> list[list[str]]:
    """The pages without the address of the broker's own office, or of the architect or the town that made the plan."""
    seen = {}
    for lines in pages:
        for i, line in enumerate(lines):
            if "\t" not in line and (street := lead(line)):
                seen.setdefault(same(street), []).append(whose(lines, i))
    if not seen:
        return pages
    looks = {street: sum(all_of) / len(all_of) - (street == next(iter(seen))) / 2 for street, all_of in seen.items()}
    # In a long list the brokers' phone numbers are everywhere, and an office has no size, so it does no harm
    building, sure = min(looks.values()), 1 if len(looks) < 4 else 1.5 if len(looks) < 8 else 9
    offices = {s for s, n in looks.items() if n >= 1 and n - building >= sure or n >= 2.5}
    out = []
    for lines in pages:
        kept = []
        for i, line in enumerate(lines):
            street = "" if "\t" in line else lead(line)
            town_of_it = i and TOWN.match(line) and lead(lines[i - 1]) and same(lead(lines[i - 1])) in offices
            if street and same(street) in offices:
                line = line.replace(street, "") if POWER.search(line) or listing.sizes(line) else ""
            if line and not town_of_it:
                kept.append(line)
        out.append(kept)
    return out


def once(pages: list[list[str]]) -> list[list[str]]:
    """The pages, with what stands on top or at the bottom of most of them only the first time. An address on every page
    would read like a building on every page."""
    said = lambda line: lead(line).lower() or line.lower()
    on = Counter(words for lines in pages for words in {said(line) for line in lines})
    often = {words for words, n in on.items() if n >= max(2, len(pages) / 2) and not POWER.search(words)}
    streets = [street for line in sum(pages, []) if (street := lead(line).lower()) in often]
    others = set(streets[1:]) - set(streets[:1])
    if not streets or not all(is_office(street, pages) for street in others):
        return pages  # a page for each building, and what those have in common is said about each
    seen, out = set(), []
    for lines in pages:
        out.append([line for line in lines if said(line) not in seen])
        seen |= often & set(map(said, lines))
    return out


def line(r: dict) -> str:
    """A building in one line of a list: what it is `called`, its size and its power, as far as somebody said them."""
    size = r["sqft"] or r["space"]
    size = size and (f"{r['space']:,} of {size:,} SF" if (r["space"] or size) < size else f"{size:,} SF")
    amps = r["amps"] and f"{r['amps']:,.0f} amps at {r['volts'] or service.VOLTS:,.0f} volts"
    return ", ".join(filter(None, (r["called"], r.get("suite"), size, amps and amps + " for the suite" * r["own"])))
