"""Reads a broker's own list of buildings: rows copied out of a spreadsheet, a file, or an email with one address a line.
Only plain rules, the same ones that read a single listing. Nothing here knows about the map yet."""

from __future__ import annotations

import csv
import io
import re
import zipfile
from bisect import bisect_right
from collections import Counter
from datetime import date, timedelta
from functools import lru_cache
from xml.etree import ElementTree

from poprocks import listing, service
from poprocks.buildings import key
from poprocks.names import STATES
from poprocks.places import abroad, plain

MOST = 200  # rows in one list
CELLS = 200  # columns worth reading
TOP = 40  # how far down the names of the columns can be

# ---------- one line ----------

BULLET = re.compile(r"^\s*(?:[-*•‣▪]|\d{1,3}[.)])\s+")
NUMBERED = re.compile(r"^\W*(\d{1,3})\s+(?=\d{1,6}(?:-\d+)?\s+\S*[A-Za-z])")  # "1 6207 Cajon Blvd", out of a PDF
# "1300 S Campus", and only the start of "8500 Mercury - 71,000 SF"
PLAIN = re.compile(r"^\s*(\d{1,6}\s+[A-Za-z](?:(?!\s-\s*\d)[A-Za-z0-9 .'’-]){2,40}?)\s*(?:,(?!\d)|\t|$)")
STATED = re.compile(r",?\s(?!SF\b)([A-Z]{2})\b(?:\s+\d{5})?")  # what has to follow one of those outside a table
# "3 miles from Highway 60", "4 drive-in doors" and "200,000 SF on Main Street" aren't addresses
NOT_ONE = re.compile(
    r"\d+\s+(?:miles?|mi|min(?:ute)?s?|blocks?|acres?|sf|sq|square|feet|foot|ft|docks?|doors?|trailers?|cars?|trucks?|(?:ex|in)terior|offices?|days?|weeks?|months?|amps?|volts?|v|x"
    r"|drive[\s-]?(?:ins?|thrus?|ups?)|grade|overhead|level\w*|ramps?|rail|bays?|units?|suites?|spaces|stalls?|parking"
    r"|years?|buildings?|stor(?:y|ies)|tons?|cranes?|phase|percent|employees|pounds|lbs|(?:million|billion)\s+sq\w*)\b",
    re.I,
)
# but "13010 Bay Industrial Dr" and "1200 Square Lake Rd" are, when nothing about the building is in between
NAMED = re.compile(
    r"\d{2,}\s+(?!(?:acres?|sf|sq|amps?|volts?|x|phase|percent|employees|tons?|suites?|spaces|stalls?|doors?|parking)\b"
    r"|(?:square|sq)\s+f)(?-i:[A-Z])(?:(?!\b(?:from|on|off|to|at|in|with|and|near|high|truck|doors?|parking|stalls?|spaces"
    r"|clear|overhead|concrete)\b).)*$",
    re.I,
)
YEAR = re.compile(
    r"(?:19|20)\d\d\s+(?:construct|expan|built|renovat|vintage|addition|deliver|availab|building|warehouse)"
    rf"(?!\w*\s+{listing.WAY}\b)",  # but "2031 Warehouse Road" is one
    re.I,
)
SIZE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*([km]\b)?", re.I)
DAY = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")
# "Suites 100, 110 and 120", "Units A & B", "Suite 4 and 5" and then "Suite 100", "Building 2" and "#12"
_ID = r"#?(?:\d{1,4}[A-Z]?|(?-i:[A-Z]))(?![\w.]|,\d|\s*(?:amps?|sf|sq|volts?|kva|mw|k|x|docks?|doors?)\b)"
_AND = r"\s*(?:,?\s*(?:&|\band\b)|[+/–-]|\bto\b|\bthrough\b)\s*"
SUITE = re.compile(
    rf"((?:\b(?:suites|units|bldgs|buildings|bays)\s*{_ID}(?:(?:{_AND}{_ID}|\s*,\s*{_ID}(?!(?<=\d)\s+(?!and\b)[a-z]))+))"
    rf"|(?:\b(?:suite|ste|unit|bldg|building|bay)\.?\s*{_ID}(?:\s*(?:&|\band\b)\s*{_ID}(?=\s*(?:$|[,;:|()\t–—-])))+)"
    r"|(?:\b(?:suites?|ste|units?|bldg|building|bay)\.?\s*#?\s*(?=[\w-]*\d|(?-i:[A-Z])\b)"
    r"(?![\w-]*(?:[.,]\d|\s*(?:amps?|sf|sq|volts?|kva|mw|k|x)\b))[\w-]+)|(?<!\w)#\s*[\w-]+)",
    re.I,
)
# "Thanks!", "Best," and "Thank you - Jane Doe", but not "Best option"
GOODBYE = re.compile(
    r"^\W*(?:(?:(?:many |with )?thanks|thank you|(?:kind |warm |best )?regards|sincerely|cheers)\b[\s\w]{0,12}"
    r"|(?:all the |all my )?best(?: wishes)?)[,!.]*\s*(?:(?<=[,!.\s])[–—-]?\s*(?-i:[A-Z][\w.'’-]+(?: [A-Z][\w.'’-]+)?))?\s*$",
    re.I,
)
# What a mail server puts under one: "CONFIDENTIALITY NOTICE: This email"
LEGAL = re.compile(
    r"^\W*(?:confidential(?:ity)?\b|disclaimer|this e-?mail\b|(?:although|all|the) information (?:has been|contained|herein|in this))",
    re.I,
)
# "Let me know which ones you want to tour."
CLOSING = re.compile(
    r"^\W*(?:please|let me know|let us know|happy to|feel free|(?:i )?look(?:ing)? forward|(?:if you have )?any questions|call me|hope)\b",
    re.I,
)
# "Requirement is 100,000 SF and 2,000 amps", which is about the client and not about the building over it
WANTED = re.compile(
    r"^\W*(?:(?:the |our |my |client )?(?:requirement|req|target|search criteria)s?\b(?! met)"
    r"|(?:(?:the|our|my|this) )?(?:clients?|tenants?|users?|buyers?|company|group|we|they) (?:is |are )?(?:need|want|requir|look|seek|must have)"
    r"|(?:needs?|needing|looking for|seeking|wants?|must have)\b)",
    re.I,
)
# and a row of a table about it: "REQUIREMENT | Bay Area | 80,000 | 1,000"
WANTED_ROW = re.compile(
    r"\W*(?:(?:our|the|my|client'?s?)\W+)?(?:requirements?|targets?|needs?|criteria|ideal)\W*", re.I
)
# "Total: 310,000 SF", "Grand total 5,500 amps" and "310,000 SF combined" under a list
IN_ALL = re.compile(
    r"^\W*(?:(?:grand|portfolio|sub|overall|combined)[\s-]*)*(?:totals?|totall?ing|combined|sum|portfolio|altogether|in all)\b"
    r"|\b(?:in total|totals?|combined|altogether|in all)\W*$",
    re.I,
)
CONTACT = re.compile(r"@|\(\d{3}\)\s*\d{3}|\b\d{3}[. -]\d{3}[. -]\d{4}\b|\blic(?:ense)?\b|\bdre\b", re.I)


# "Memphis, TN" and "DALLAS, TEXAS 75201:" alone on a line
TOWN = re.compile(
    rf"^\W*([A-Za-z][A-Za-z .'’/&-]{{1,34}}?),?\s+(?-i:({'|'.join(STATES)})|({'|'.join(STATES.values())}|"
    rf"{'|'.join(name.upper() for name in STATES.values())}))\.?(?:\s+(\d{{5}})(?:-\d{{4}})?)?\W*(?:\([^)]*\)\W*)?$",
    re.I,
)
A_NAME = re.compile(r"^[A-Za-z][A-Za-z .'’/&-]{2,30}:?$")  # "Dallas:" or "Airport Center"


def uncounted(lines: list[str]) -> list[str]:
    """The lines without their row numbers, when those count up down the list."""
    at = {i: int(m[1]) for i, line in enumerate(lines) if (m := NUMBERED.match(line)) and lead(line[m.end() :])}
    counts = [*at.values()]
    if len(counts) < 2 or not all(0 < b - a <= 3 or b - a == 100 == counts[0] for a, b in zip(counts, counts[1:])):
        return lines
    return [NUMBERED.sub("", line) if i in at else line for i, line in enumerate(lines)]


def size(cell: str, name: str = "") -> int | None:
    """ "200,000 SF", "200k" and "50,000 - 200,000" are all sizes. A range means its bigger end, and square meters are
    turned into feet, whether the cell or the `name` over it says so."""
    found = [listing.number(n) * {"k": 1e3, "m": 1e6}.get(k.lower(), 1) for n, k in SIZE.findall(DAY.sub(" ", cell))]
    feet, meters = listing.IN_FEET.search, listing.IN_METERS.search
    says = cell if feet(cell) or meters(cell) else name
    metric = meters(says) and not feet(says)
    most = max(found, default=0) * (listing.SQFT_IN_SQM if metric else 1)
    return round(most) if most >= 1000 else None


# "3 curb cuts on 74th Street", "1 Drive Bay" and "5 tenants in place" are about the building, whatever is capitalized
A_FEATURE = re.compile(
    rf"(?:\d{{1,2}}|\d[\d,]*(?=\s+(?-i:[a-z])))\s+(?:(?:(?!{listing.WAY}\b)[\w-]+\s+){{1,4}}?(?:on|off|along|near|from|at|to|with)\s|(?:[\w-]+\s+){{1,4}}?in\s+place\b"
    rf"|{listing.WAY}\s+(?:bays?|access|frontage|points?|doors?|entr\w+|exits?|signage|visibility|exposure|parking)\b"
    r"|(?:truck|trailer)\s+courts?\b|(?:access|entry|exit)\s+(?:points?|doors?)\b|(?:curb|bridge)\s+(?:cuts?|cranes?)\b"
    r"|(?:entrances|exits|tenants|(?<!\d\d\d )lanes?|rooftop|vpd|points)\b)",
    re.I,
)


# "12601 farm to market 1472", "2116 gulf to bay blvd" and "5020 glades cut off rd"
A_ROAD = re.compile(
    rf"\d+\s+(?:{listing.SIDE}\s+)?(?:{listing.ROUTE}|farm\s+to\s+market|gulf\s+to|(?:[\w-]+\s+){{1,2}}cut\s*off\s+(?:rd|road)\b)",
    re.I,
)


# "The 405 Freeway", "22 and 405 Freeway" and "Exit 2 of Route 3" are what a building is near
A_FREEWAY = re.compile(
    r"\d+\s+(?:(?:freeway|fwy|expressway|expy|interstate|toll\s*(?:road|way))\b\.?(?:\s+[NSEW]\b)?\Z|minutes?\s+drive\b"
    r"|(?:and|&)\s+(?:i-?)?\d+\s+(?:freeway|fwy|expressway|expy)\b|(?:and|of|or|to|from|between)\s+(?!\d{3})"
    # and "1 oversized drive-in door" and "6 docks and 2 drive-ins" are what it has. "1200 Commerce Drive in Dallas" isn't
    r"|(?<!\d\d\d )(?:[\w&-]+\s+){0,6}?drive[\s-]?(?:ins?|thrus?|ups?)\b)",
    re.I,
)


# "2 way", "3 drive" and the "30 ST. S.E." of a site plan have no name in them
NO_NAME = re.compile(rf"\d{{1,2}}\s+{listing.WAY}\b\.?(?:\s+[NSEW.]{{1,4}})?", re.I)
TWO_LABELS = re.compile(
    r"\d+\s+(?:rd|ln|blvd|pkwy|cir)\b\.?\s+(?!\d)\S", re.I
)  # "Unnamed 39 Rd", "Chenault Rd" on a map


def is_street(words: str, after: str = "") -> bool:
    """Whether a number and some words can be an address, given what comes after them: "2 drive" isn't before "ins"."""
    if NO_NAME.fullmatch(words) or TWO_LABELS.match(words):
        return False
    if YEAR.match(words) or re.match(r"\d+\s+sq\w*\.?$", words, re.I) and re.match(r"\s*f(?:ee|oo)?t\b", after, re.I):
        return False  # "2005 construction" and the end of "100,000 Square Feet"
    near = A_FREEWAY.match(words) or A_FREEWAY.match(words + after[:9])
    if (near or A_FEATURE.match(words + after)) and not A_ROAD.match(words):
        return False
    return not NOT_ONE.match(words + after) or bool(NAMED.match(words))


def is_size(cell: str) -> bool:
    """Nothing but a size: "52,000 SF", "52000", "60k" or "20,000 - 52,000", and not a date, a year or a suite."""
    plain = re.sub(
        rf"(?:rentable|(?:{listing.FEET}|{listing.METERS}|sq(?:uare|\.)?)\b\.?|\+/-|[±+~]|\bto\b)",
        " ",
        cell,
        flags=re.I,
    )
    return bool(
        re.fullmatch(r"\s*(?:(?:\d{1,3}(?:,\d{3})+|\d{4,7}|\d+(?:\.\d+)?\s*[km])[\s–-]*){1,2}", plain, re.I)
    ) and ((size(cell) or 0) >= 2100 or plain != cell)


def street(line: str, cell: bool = False) -> str:
    """The street address in a line, or in a `cell` of an address column, which needs less proof."""
    at = 0
    while m := listing.STREET.search(line, at):
        if is_street(m[1], line[m.end(1) :]):
            return " ".join(m[1].split()).rstrip(".")
        at = m.start() + len(re.match(r"\d+", m[1])[0])
    m = PLAIN.match(BULLET.sub("", line))
    return " ".join(m[1].split()) if m and is_street(m[1]) and (cell or STATED.search(line[m.end(1) :])) else ""


def whole_cell(cell: str) -> str:
    """An address cell up to its first comma, for a street no rule knows, like "375 Higway 203"."""
    s = " ".join(SUITE.sub(" ", cell.split(",")[0]).split())
    return s if re.match(r"\d{1,6}(?:-\d+)?\s+\S*[A-Za-z]", s) and len(s) <= 60 and is_street(s) else ""


def around(line: str) -> list[str]:
    """What follows the street and what comes before it. One of them usually names the town."""
    line = " ".join(line.split())
    before, s, after = line.partition(street(line, True) or "\n")
    return (
        [t for t in (SUITE.sub(" ", after)[:90].strip(" ,.-:"), BULLET.sub("", before)[-60:].strip(" ,.-:")) if t]
        if s
        else []
    )


LONG_NAME = 60  # letters, for what a space is called


NOT_A_SUITE = re.compile(
    r"\b(?:cell|phone|mobile|tel|fax|ext|call|text|lock ?box|gate|key|code|mls|apn|parcel|permit|listing|offer|deal|lot|job|po|ref"
    r"|id|file|case|our|my|his|her|their)\b[ .:]*(?:is|no|number)?[ .:]*\Z",
    re.I,
)
AN_AMOUNT = re.compile(r"\s*(?:%|(?:years?|yrs?|months?|mos?|weeks?|days?|deals?|offers?|tours?)\b)", re.I)


def suite(text: str) -> str:
    """The part of a building a line names. A # can also be a phone or a lockbox, and "unit 3 months behind" is no unit."""
    for m in SUITE.finditer(text):
        a_phone = m[0][0] == "#" and (re.search(r"\d{5}|\d-\d", m[0]) or NOT_A_SUITE.search(text[: m.start()]))
        if not a_phone and not AN_AMOUNT.match(text, m.end()):
            return " ".join(m[1].split())
    return ""


def space_name(cell: str) -> str:
    """What a cell of its own calls the space, in whole words: "200" is Suite 200, and a sentence names nothing."""
    cell = " ".join(cell.split())
    if re.fullmatch(r"\w{1,6}", cell):
        return f"Suite {cell}"
    return cell if len(cell) <= LONG_NAME else suite(cell)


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
AREA = re.compile(
    r"\bs\.?f\b|\br\.?s\.?f\b|sq\.? ?f|square f|size|\barea\b|footage|\brba\b|\bgla\b" rf"|\b{listing.METERS}\b", re.I
)
NOT_AREA = re.compile(
    r"(?<!sf/)acre|\blot\b|\bland\b|office|clear|parking|\bsite\b|parcel|yard|mezz|\bbays?\b|market|truck|ratio|\bfar\b|typical|\bmin|divi[sd]|demis",
    re.I,
)
# How well the name of a column fits what we look for, the best fit first
NAMES = {
    "zip": [r"\bzip|postal"],
    "state": [r"^\W*(?:property|prop|bldg|building|site)?\W*(?:state|st)\W*(?:prov\w*|code|abbr\w*)?\W*$"],
    "city": [r"\bcity\b", r"\b(?:town|municipality)\b"],
    "market": [r"\bmarket\b"],
    "volts": [r"\bvolt"],
    "amps": [r"\bamp", r"\bk\.?v\.?a\b|\bmw\b", r"power|electric", r"switchgear", r"\bservice\b", r"\bpanel"],
    "suite": [r"^\W*(?:suite|ste|unit|space|bay)\W*(?:#|no|num\w*|name|id|/)?\W*(?:suite|unit|bay)?\W*$"],
    "address": [r"address", r"\bstreet\b", r"location", r"propert|building|\bsite\b|premises"],
}
NAMES = {role: [re.compile(p, re.I) for p in ways] for role, ways in NAMES.items()}
KNOWN = [AREA, *(p for ways in NAMES.values() for p in ways)]
# A name for a column has only words like these in it: "Bldg Sq Ft", and not "Gateway Building 3"
PLAIN_NAME = re.compile(
    r"\W*(?:\b(?:address|addr|street|st|property|prop|building|bldg|site|location|name|city|town|state|zip|code|postal|suite"
    r"|ste|unit|floor|space|sq|square|s|f|r|sf|rsf|sqft|ft|feet|foot|footage|size|area|rba|gla|total|gross|net|rentable|available"
    r"|avail|amps?|amperage|power|electric(?:al|ity)?|service|volts?|voltage|phase|kva|mw|land|lot|acres?|year|built|type"
    r"|asking|price|rent|rate|id|no|number|main|max|min|clear|height|status|notes?|and|approx\w*|est\w*)\b\W*)+",
    re.I,
)
SPACE = re.compile(
    r"avail|for lease|vacan|\bsuite|\bunit|\bspace|contiguous|square feet (?:they'd take|to automate)", re.I
)
WHOLE_AREA = re.compile(r"building|bldg|total|gross|\brba\b|\bgla\b|rentable", re.I)
NOT_POWER = re.compile(r"utility|provider|supplier|\brail|water|sewer|\bfire\b|\bgas\b|type|solar|lighting", re.I)
# A number of something else, and power that isn't there now
NOT_AMPS = re.compile(
    r"\b[kmg]w\W?h|\buse\b|\busage\b|consum|demand|\bload\b|\bbill|meter|generat|back-? ?up|annual|monthly|charg"
    r"|\baccount|^(?!.*\bamp).*(?:#|\bnumber\b|\bno\b)",
    re.I,
)
NOT_NOW = re.compile(
    r"proposed|planned|future|potential|\bmax|expan|upgrad|spare|surplus|\bup to\b"
    r"|additional\W+(?:amp|power|elec|serv|cap)|requir|\bneed|target|desired|\bmin(?:imum)?\b",
    re.I,
)
DATED = re.compile(r"\bdate|\bas of\b|\byear\b|\byr\b", re.I)
FEET = re.compile(rf"\bs\.?f\b|\bsq|square|foot|\barea\b|\b{listing.METERS}\b", re.I)
JUST_SIZE = re.compile(
    r"\W*(?:size|area|s\.?f\.?|sq\.? ?f(?:ee)?t\.?|square (?:feet|footage))\W*(?:s\.?f\.?|sq\.? ?ft\.?)?\W*", re.I
)
UNIT = re.compile(r"\b(kva|mva|mw|kw)\b", re.I)
# The columns Pop Rocks writes itself. When one of its spreadsheets comes back, these are its own answers and not
# something the broker knows
ANSWERS = re.compile(
    r"rank|found|building on the map|name on the map|marked (?:as|on the map as)|square feet of roof|feet to the roof"
    r"|roof height in feet|share of the floor its power can run.*|floor its power could run|with roof solar and a battery"
    r"|amps it (?:has|takes)|amps (?:the whole floor takes|they'd likely get|your client asks for)(?:, at 480 volts)?"
    r"|your client asks for|in amps at (?:480 volts|the volts it has)"
    r"|where (?:its|those) amps come from|does its power cover it"
    r"|square feet it likely runs on an even share of its power|can the grid (?:outside )?bring more \(estimated\)"
    r"|how long that usually takes|why|by [a-z]+ \d{4}|spare room the utility publishes \(mw\)|supply voltage \(kv\)"
    r"|miles to (?:it|supply)|closest substation or line|utility|automation|mw that takes|owner|landlord behind it"
    r"|where its tax bill goes|parcel|parcel's county|map|note",
    re.I,
)
# and the ones that nobody else has
ONLY_OURS = re.compile(
    r"building on the map|share of the floor its power can run.*|floor its power could run|with roof solar and a battery"
    r"|amps it (?:has|takes)|amps (?:the whole floor takes|they'd likely get|your client asks for)(?:, at 480 volts)?"
    r"|your client asks for|in amps at (?:480 volts|the volts it has)"
    r"|where (?:its|those) amps come from|does its power cover it"
    r"|square feet it likely runs on an even share of its power|can the grid (?:outside )?bring more \(estimated\)",
    re.I,
)
LINES = "Your list"  # what a spreadsheet of ours calls the lines of a list that came without columns
AMPS_OURS, SAID_BY = "amps it has", "where those amps come from"
AMPS = re.compile(r"\d[\d,]*")
TYPED = re.compile(
    r"you typed them|even share of the (?:[\d,]+ )?amps (?:you typed|in your list|in a note)|your list|a note", re.I
)
SAID = re.compile(
    r"you typed them|your list|a note.*|(?:an )?even share of .*|a city permit.*|its (?:own|power) .*|what its meter .*|guessed .*",
    re.I,
)
# The link to the map that each of those rows has, which says exactly where the building is
SPOT = re.compile(r"google\.com/maps/@(-?\d+\.\d+),(-?\d+\.\d+)")
SUM = re.compile(r"\b(?:sub)?totals?\b|\baverage\b|\bcount\b|^\W*sum\b", re.I)
JUST_SUM = re.compile(r"\W*(?:grand\W*)?(?:(?:sub\W*)?totals?|average|count|sum)\W*", re.I)


def answers(head: list[str], rows: list[list[str]]) -> set[int]:
    """The columns that Pop Rocks filled in, when these rows are from a spreadsheet of its own. A list it ranked has its
    notes at the end, and they quote what was there."""
    if sum(bool(ONLY_OURS.fullmatch(h)) for h in head) < 2 and not any(map(spot, rows)):
        return set()
    ours = {i for i, h in enumerate(head) if ANSWERS.fullmatch(h)}
    return ours | ({len(head) - 1} if "Found" in head and head[-1] == "Notes" else set())


def typed_before(cells: list[str], head: list[str]) -> dict:
    """The amps and volts in a spreadsheet of ours that somebody typed, and not the ones Pop Rocks came up with. A saved
    list that was ranked has those columns twice."""
    get = lambda i: cells[i] if i < len(cells) else ""
    names = [h.lower() for h in head]
    for i, name in enumerate(names):
        if name != SAID_BY or not TYPED.match(get(i)):
            continue
        near = lambda name: max((k for k in range(i) if names[k] == name), default=len(cells))
        if amps := AMPS.match(get(near(AMPS_OURS))):
            volts = AMPS.match(get(near("volts")))
            return {"amps": listing.number(amps[0]), "volts": volts and float(listing.number(volts[0]))}
    return {}


def copied(rows: list[list[str]]) -> list[dict]:
    """Rows copied out of a spreadsheet of ours without the line over them. The link to the map is in every one."""
    has = [r for r in rows if spot(r)]
    if not has or 2 * len(has) < len(rows):
        return []
    names = [""] * max(map(len, rows))
    most = lambda i, ok: 0 <= i < len(names) and all(i < len(r) and ok(r[i]) for r in has)
    called = next((i for i in range(len(names)) if most(i, lambda c: re.search("[a-z]{3}", c, re.I))), 0)
    link = next(i for i in range(len(names)) if any(spot(r[i : i + 1]) for r in has))
    names[called], names[link] = "Building", "Map"
    if most(link + 1, AMPS.fullmatch) and most(link + 2, AMPS.fullmatch):
        names[link + 1 : link + 3] = "Square feet", "Square feet they'd take"
    if said := next((i for i in range(2, len(names)) if most(i, SAID.fullmatch) and most(i - 2, AMPS.fullmatch)), 0):
        names[said - 2 : said + 1] = AMPS_OURS, "volts", SAID_BY
    others = {i for i, name in enumerate(names) if not name}
    skip = answers(names, rows) | others
    return [{"at": roles(names, rows, skip), "head": names, "rows": rows, "from": 0, "to": len(rows), "skip": skip}]


def roles(head: list[str], rows: list[list[str]], skip: set[int] = frozenset()) -> dict[str, list[int]]:
    """Which columns hold what, the likeliest first: the name says what to expect, and the cells have to agree."""
    out: dict[str, list[tuple]] = {}
    cells = lambda i: [r[i] for r in rows[:60] if i < len(r) and r[i]]
    fits = lambda i, ok: (sum(map(bool, map(ok, c))) / len(c)) if (c := cells(i)) else 0
    add = lambda role, i, rank: out.setdefault(role, []).append((rank, i))
    for i in range(min(CELLS, max(map(len, [head, *rows[:60]]), default=0))):
        name = head[i] if i < len(head) else ""
        if len(name) > 60 or re.search(r"\d{3}", name) or OTHERS.search(name) or i in skip:
            continue
        if DATED.search(name) and not AREA.search(name) and not re.search(r"\bamp", name, re.I):
            continue
        ranks = {role: next((k for k, p in enumerate(ways) if p.search(name)), None) for role, ways in NAMES.items()}
        if SECOND.search(name):
            add("suite", i, 1)
            continue
        share = fits(i, lambda c: street(c, True))
        if ranks["address"] is not None and share >= 0.5:  # "Address, City, State, Zip" with all of it in one cell
            ranks.update(zip=None, city=None, state=None, market=None)
        sizes = fits(i, is_size) >= 0.5
        if ranks["suite"] is not None and not sizes:
            add("suite", i, 0)
        if ranks["market"] is not None:
            add("market", i, 0)
        if ranks["zip"] is not None:
            add("zip", i, 0)
        elif ranks["volts"] is not None and not re.search(r"\bamp", name, re.I):
            add("volts", i, 0)
        elif PRICE.search(name) or ranks["amps"] is not None and (NOT_AMPS.search(name) or NOT_NOW.search(name)):
            continue
        elif (
            ranks["amps"] is not None
            and not NOT_POWER.search(name)
            and (ranks["amps"] == 0 or not FEET.search(name))
            and fits(i, lambda c: re.search(r"\d", c)) > 0
        ):
            add("amps", i, ranks["amps"])
        elif AREA.search(name) and fits(i, listing.amps_in) < 0.5:
            if not NOT_AREA.search(name) and fits(i, lambda c: size(c, name)) >= 0.5:
                space = SPACE.search(name)
                add(
                    "space" if space else "sqft",
                    i,
                    0 if (space and "avail" in name.lower()) or WHOLE_AREA.search(name) else 1,
                )
            continue
        elif SPACE.search(name) and sizes:
            add("space", i, 1)
        elif ranks["city"] is None and fits(i, TOWN.match) >= 0.5:  # "Toledo, OH", whatever it is called
            add("city", i, 5)
        elif (
            ranks["city"] is not None
            and fits(i, lambda c: TOWN.match(c) or re.search(r"[a-z]{3}", c, re.I) and not size(c)) >= 0.5
        ):
            add("city", i, ranks["city"])
        elif ranks["state"] is not None or (cells(i) and fits(i, lambda c: c.upper() in STATES) >= 0.8):
            said = lambda c: (
                c.upper().strip(". ") in STATES or c.title() in STATES.values() or abroad(f"Town, {_state(c)}")
            )
            if fits(i, said) >= 0.5:
                add("state", i, 0 if ranks["state"] is not None else 1)
        # The address is the column that really has addresses in it, whatever the others are called
        if ranks["address"] is not None or share >= 0.5:
            rank = 9 if ranks["address"] is None else ranks["address"]
            add("address", i, rank if share >= 0.5 else 20 + rank)
    # A plain "Size" beside the size of the building is what is for lease
    whole = [i for rank, i in out.get("sqft", ()) if rank == 0]
    if whole and "space" not in out:
        part = [(rank, i) for rank, i in out["sqft"] if rank and i < len(head) and JUST_SIZE.fullmatch(head[i])]
        if part:
            out["space"], out["sqft"] = part, [x for x in out["sqft"] if x not in part]
    return {role: [i for _, i in sorted(found)] for role, found in out.items()}


@lru_cache(maxsize=4)
def tables(text: str) -> list[dict]:
    """The text as rows and columns, when it has a line that names the columns and the lines under it agree. A paste can
    hold more than one, each with names of its own."""
    best, text = [], upright(text)
    text = re.sub(r"(?m)^[ \t]*\|?[ \t:|-]*-[ \t:|-]*\|[ \t:|-]*$", "", text)  # the line under a header in Markdown
    for mark, text in [*((mark, text) for mark in "\t,;|"), ("\t", spaced(text))]:
        if mark not in text:
            continue
        rows, found = two_rows(whole_streets([r for r in cut(text, mark) if any(r)])), []
        heads = [i for i, r in enumerate(rows) if _names_columns(r, mark == ",")][:TOP]
        for i, end in zip(heads, [*heads[1:], len(rows)]):
            under = rows[i + 1 : end]
            if not under or (not found and i > TOP):
                continue
            head, named = rows[i], sum(map(bool, rows[i]))
            if LINES in head and (skip := answers(head, under)):
                at = {"address": [head.index(LINES)]}
                return [
                    {
                        "at": at,
                        "head": head,
                        "rows": under,
                        "from": i,
                        "to": end,
                        "skip": skip,
                        "above": "",
                        "mark": mark,
                    }
                ]
            wide = sorted(sum(map(bool, r)) for r in under[:60])[len(under[:60]) // 2]
            if wide > 1.5 * named + 1:  # a sentence with a comma in it, over lines with many
                continue
            notes = [
                r for r in under if mark == "," and _is_note(r)
            ]  # kept for the reader, but no guide to the columns
            skip = answers(head, under)
            at = roles(head, [r for r in under if r not in notes] or under, skip)
            called = any(p.search(c) for c in head if len(c) <= 60 for p in NAMES["address"])
            if "address" in at and len(at) > (1 if called else 3):
                found.append({"at": at, "head": head, "rows": under, "from": i, "to": end, "skip": skip})
        if not found:
            found = copied(rows) or _unnamed(rows, mark, text)
        if len(max((t["at"] for t in found), key=len, default={})) > len(
            max((t["at"] for t in best), key=len, default={})
        ):
            whole = lambda s: re.sub(r"(\d), (\d{3})\b", r"\1,\2", s) if mark == "," else s  # "249,700" was two cells
            line = lambda r: whole(", ".join(filter(None, r)))
            above = "\n".join(map(line, rows[: found[0]["from"]]))
            best = [{**t, "above": above, "mark": mark} for t in found]
    return best


def whole_streets(rows: list[list[str]]) -> list[list[str]]:
    """The rows, with a house number and a street in cells of their own put in one, under "Address", and with the names a
    database gives its columns, like "building_sf", in plain words."""
    for i, head in enumerate(rows[:TOP]):
        if any(re.search(r"[a-z]_[a-z]", c, re.I) for c in head) and not any(re.search(r"\d", c) for c in head):
            head = rows[i] = [c.replace("_", " ") for c in head]
        a = next((k for k, c in enumerate(head) if HOUSE_NUMBER.fullmatch(c)), None)
        b = a
        while b is not None and b + 1 < len(head) and OF_STREET.fullmatch(head[b + 1]):
            b += 1
        if (
            b != a
            and any("name" in c.lower() or re.fullmatch(r"\W*(?:street|road)\W*", c, re.I) for c in head[a + 1 : b + 1])
            and not any(re.match(r"\d+ [A-Za-z]", r[a + 1]) for r in rows[i + 1 :] if len(r) > b)
        ):  # it has its number
            put = lambda r: [*r[:a], " ".join(filter(None, r[a : b + 1])), *r[b + 1 :]]
            return [*rows[:i], [*head[:a], "Address", *head[b + 1 :]], *map(put, rows[i + 1 :])]
    return rows


def two_rows(rows: list[list[str]]) -> list[list[str]]:
    """The rows, with names that take two of them in one: "Available" over "SF" and "Power" over "Amps"."""
    out = [*rows]
    for i, (a, b) in enumerate(zip(rows[:TOP], rows[1:])):
        named = all(not c or PLAIN_NAME.fullmatch(c) for c in [*a, *b]) and (_names_columns(a) or _names_columns(b))
        if named and len(a) == len(b) and sum(bool(x and y) for x, y in zip(a, b)) > 1:
            out[i], out[i + 1] = [f"{x} {y}".strip() for x, y in zip(a, b)], []
    return [r for r in out if r]


HOUSE_NUMBER = re.compile(r"\W*(?:street|st|house|building|bldg|address|addr)\W*(?:#|no|num|number|nbr)\W*", re.I)
OF_STREET = re.compile(r"\W*(?:(?:pre|post|street|st|road)\W*)?(?:dir|direction|name|suffix|type|street|road)\W*", re.I)


def one_cell_a_line(text: str) -> str:
    """A table out of a PDF that has every cell on a line of its own, "Address", "City", "SF" and then "2850 Main St",
    "Reno", "34,000", with its rows put back on one line. Empty when a text is something else."""
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    wide = next((i for i, x in enumerate(lines) if not PLAIN_NAME.fullmatch(x)), 0)
    if wide < 3 or len(lines) % wide or len(lines) < 3 * wide or not _names_columns(lines[:wide]):
        return ""
    rows = [lines[i : i + wide] for i in range(0, len(lines), wide)]
    at = next((k for k, c in enumerate(rows[1]) if street(c, True)), None)
    alike = at is not None and all(street(row[at], True) for row in rows[1:])
    return "\n".join(map("\t".join, rows)) if alike else ""


def upright(text: str) -> str:
    """A sheet that compares buildings side by side, with the names down its first column and a building in each of the
    others, turned so that every building has a line of its own. Any other text stays as it is."""
    if cells := one_cell_a_line(text):
        return cells
    pdf = "" if "\t" in text else re.sub(r" {2,}", "\t", text)
    for mark, whole in [*((mark, text) for mark in "\t|;,"), ("\t", pdf)]:
        rows = [r for r in cut(whole, mark) if sum(map(bool, r)) > 1] if mark in whole else []
        if whole is pdf and len(set(map(len, rows))) > 1:  # an empty cell, and nobody can tell which
            continue
        for r in rows[:TOP]:
            named = PLAIN_NAME.fullmatch(r[0]) and any(p.search(r[0]) for p in NAMES["address"])
            if named and sum(bool(street(c, True)) for c in r[1:]) > 1:
                wide = min(CELLS, max(map(len, rows)))
                return "\n".join("\t".join(r[i] if i < len(r) else "" for r in rows) for i in range(wide))
    return text


def spaced(text: str) -> str:
    """A table copied out of a PDF, with a tab for every run of spaces between its columns. In a row with an empty cell,
    each of the others belongs to the name it stands under. Nothing when that can't be told."""
    head, out = [], []
    for line in [] if "\t" in text else text.splitlines():
        spans = [m.span() for m in re.finditer(r"\S+(?: \S+)*", line)]
        cells = [line[a:b] for a, b in spans]
        if len(cells) > 2 and _names_columns(cells):
            head = spans
        elif head and 1 < len(cells) != len(head):
            off = lambda a, b, name: min(abs(a - name[0]), abs(b - name[1]))
            under = {min(range(len(head)), key=lambda i: off(a, b, head[i])): line[a:b] for a, b in spans}
            if len(under) < len(cells):
                return ""
            cells = [under.get(i, "") for i in range(len(head))]
            for i, (cell, after) in enumerate(
                zip(cells, cells[1:])
            ):  # "Grand Prairie 72,250", where the town ran into it
                if not after and (ran := re.fullmatch(r"(.*[A-Za-z]\.?) (\d{1,3}(?:,\d{3})+(?: ?SF)?)", cell)):
                    cells[i : i + 2] = ran.groups()
        out.append("\t".join(cells))
    return "\n".join(out) if head else ""


def _names_columns(cells: list[str], commas: bool = False) -> bool:
    """Whether a line names the columns. "Gateway Building 3, Fontana, CA, 60,000 SF" has their words in it, but a state or
    a bare number goes under a name, unless other cells are plainly names. A sentence can have `commas` too."""
    known = [c for c in cells if 0 < len(c) <= 60 and any(p.search(c) for p in KNOWN)]
    filled = [c for c in cells if c in STATES or re.fullmatch(r"\d+|\d{3} ?(?:sf|sq.*|a|amps?\b.*)", c, re.I)]
    plainly = sum(bool(PLAIN_NAME.fullmatch(c)) for c in known if c not in filled)
    if len(known) < 2 or plainly < (2 if filled else 1 if commas else 0):
        return False
    return not any(street(c, True) or is_size(c) for c in cells if c not in filled)


def _is_note(cells: list[str]) -> bool:
    """ "Requirement: 100,000 SF, 2,000 amps" under a table with commas between its cells, cut in the middle of a number.
    A row with an address in it never is one, whatever "Building 3", "119,800" and "800 amps" look like."""
    unit = re.compile(rf"\d{{3}}\s*(?:{listing.FEET}|amps?|a)\b", re.I)
    broken = any(re.search(r"(?:^|[^\d,])\d{1,3}$", a) and unit.match(b) for a, b in zip(cells, cells[1:]))
    begins = re.search(r":|[A-Za-z]\W*\d{1,3}$", cells[0])
    return bool(broken and begins) and not any(street(c, True) for c in cells)


SERVICES = {
    100,
    200,
    225,
    400,
    600,
    800,
    1000,
    1200,
    1500,
    1600,
    1800,
    2000,
    2400,
    2500,
    3000,
    3200,
    3500,
    3600,
    4000,
    5000,
}
SERVICES |= {6000, 8000, 10_000, 12_000, 16_000}
VOLTAGE = {120, 208, 240, 277, 347, 480, 600, 4160, 12_470}
PAIR = re.compile(
    r"(?<![\d,.])(120|208|240|277|347|480|600)\s*v?(?:olts?)?\s*[/yY&-]+\s*(120|208|240|277|347|480|600)(?!\d|,\d)\s*(?:v(?:olts?|ac)?\b)?",
    re.I,
)
ONE_VOLT = re.compile(r"(?<![\d,.])(?:\d{3,5}|\d{1,2},\d{3}|\d{1,2}(?:\.\d+)?\s*k)\s*-?\s*v(?:olts?|ac)?\b", re.I)
TOGETHER = ({120, 208}, {120, 240}, {277, 480}, {347, 600}, {240, 480})


def _unnamed(rows: list[list[str]], mark: str, text: str) -> list[dict]:
    """Rows copied without the line over them. What is in a column says what it is: two capital letters are states, 480
    after 480 are volts, and the usual sizes of a service are amps."""
    if mark == "," and re.search(r"\d,\d{3}(?!\d)", re.sub(r'"[^"\n]*"', "", text)):  # "200,000SF" isn't two cells
        return []
    usual = sorted(len(r) for r in rows)[len(rows) // 2] if rows else 0
    if usual < 4 or sum(len(r) >= usual - 1 for r in rows) < max(1 if mark == "\t" else 2, 0.6 * len(rows)):
        return []
    column = lambda i: [r[i] for r in rows if i < len(r) and r[i]]
    names = [""] * max(map(len, rows))
    whole = lambda c: float(c.replace(",", "")) if re.fullmatch(r"\d{1,3}(?:,\d{3})+|\d+", c) else None
    big, some = [], []
    for i in range(len(names)):
        cells = column(i)
        most = lambda ok: bool(cells) and sum(map(bool, map(ok, cells))) >= 0.8 * len(cells)
        before = names[max(0, i - 2) : i]
        if most(lambda c: street(c, True) or whole_cell(c)) and "Address" not in names:
            names[i] = "Address"
        elif most(lambda c: c.upper() in STATES):
            names[i] = "State"
            if i and not names[i - 1] and not any(map(whole, column(i - 1))):
                names[i - 1] = "City"
        elif most(TOWN.match):
            names[i] = "City"
        elif most(lambda c: re.fullmatch(r"\d{5}(-\d{4})?", c)) and "State" in before:
            names[i] = "Zip"
        elif most(lambda c: whole(c) in VOLTAGE or (m := PAIR.match(c)) and {int(m[1]), int(m[2])} in TOGETHER):
            names[i] = "Volts"
        elif most(lambda c: listing.power(c)["amps"]):
            names[i] = "Amps"
        elif most(is_size) and not all(whole(c) in SERVICES for c in cells):
            big.append(i)
        elif cells and all(whole(c) in SERVICES for c in cells):
            some.append(i)
        elif most(lambda c: re.match(r"\$|\d{1,2}\.\d\d$", c)):
            names[i] = "Rent"
    if "Address" not in names:
        return []
    # Five digits after a state are a ZIP code, unless they are all round and nothing else is a size
    if not big and "Zip" in names and all(whole(c) and whole(c) % 100 == 0 for c in column(names.index("Zip"))):
        big, names[names.index("Zip")] = [names.index("Zip")], ""
    big.sort(key=lambda i: -sum(size(c) or 0 for c in column(i)))
    for i, name in zip(big, ("Building SF", "Available SF")):
        names[i] = name
    if some and "Amps" not in names:
        near = names.index("Volts") if "Volts" in names else names.index("Address")
        names[min(some, key=lambda i: abs(i - near))] = "Amps"
    at = roles(names, rows)
    return [{"at": at, "head": names, "rows": rows, "from": 0, "to": len(rows), "guessed": True}] if len(at) > 1 else []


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


COUNT = r"(?:\(?(\d{1,2})\)?\s*[x×@]\s*|\((\d{1,2})\)\s*)?"
BARE = re.compile(
    rf"^\W*{COUNT}(\d{{1,3}}(?:,\d{{3}})+|\d+(?:\.\d+)?)\s*(k)?\s*\+?\s*(?:a\b)?[\s/,;@-]*(\d{{3}})?\W*$", re.I
)
VOLTS_THEN_AMPS = re.compile(r"\W*(\d{3})\s*/\s*(\d{1,2},\d{3}|[1-9]\d{0,2}00)\W*")
PHASES = re.compile(r"\b(?:3|three|1|single)\W*(?:phase|ph|p|ø)\b\.?|\b[34]\W*w(?:ires?)?\b|\bheavy\b|\bpower\b", re.I)


def said_power(cell: str, unit: str, amps: bool = True) -> dict:
    """What a cell of a power column says. "4,000+", "4k", "2 x 2000" and "4000/480V" all leave out the word amps, and
    "480/277V" says nothing about them. A bare 480 is volts too, unless the column is called `amps`. `unread` is what was
    there and couldn't be used."""
    rest, told = cell, []
    for m in [m for m in PAIR.finditer(cell) if {int(m[1]), int(m[2])} in TOGETHER]:
        told.append(float(max(int(m[1]), int(m[2]))))
        rest = rest.replace(m[0], " ")
    for m in ONE_VOLT.finditer(rest):
        told += listing.volts(m[0])
    if not amps and cell.strip() in ("208", "277", "480"):
        told, rest = [float(cell)], ""
    low = [v for v in told if v <= 600]
    volts = max(low or told, default=None)
    rest = PHASES.sub(" ", ONE_VOLT.sub(" ", rest))
    rest = re.sub(r"(?<=\d{3})\s*/\s*[13]\W*$", "", rest)  # "2,500 / 480 / 3"
    if (m := VOLTS_THEN_AMPS.fullmatch(rest)) and int(m[1]) in VOLTAGE:  # "480/2,000"
        volts, rest = volts or float(m[1]), m[2]
    if re.search(r"\d\s*k?\s*-?\s*(?:a|amps?|amperes?|kva|mva|mw|kw)\b", rest, re.I) and not BARE.match(rest):
        got = listing.power(cell)
    elif m := BARE.match(rest):
        n = listing.number(m[3]) * (1000 if m[4] else 1)
        if m[5] and int(m[5]) in VOLTAGE:
            volts = volts or float(m[5])
        many = m[1] or m[2]
        got = listing.power(f"{f'{many} x ' if many else ''}{n:g} {unit}{f', {volts:g} volts' if volts else ''}")
    else:
        got = listing.power(rest)
    if not got["amps"]:
        return {"amps": None, "volts": volts, "quote": "", "unread": cell[:40] if re.search(r"\d{3}|\dk", rest) else ""}
    return {**got, "volts": volts or got["volts"], "quote": cell if len(cell) <= 90 else got["quote"], "unread": ""}


ZIP = r"\s+\d{5}(?:-\d{4})?"
NAMELESS = re.compile(rf"\b(?:{'|'.join(STATES)})\b(?!{ZIP}\W*$)(?:{ZIP}\b)?[ ,|-]+(\d[\d ,.|]*)$", re.M)


def unused(text: str) -> str:
    """Amps that a line names and that aren't its service today, like "up to 4,000 amps"."""
    for m in listing.amps_in(text):
        if listing.number(m[2]) >= 100 and m[0][-2:] != " a":
            start = max(text.rfind("\n", 0, m.start()), text.find(" ", max(0, m.start() - 18), m.start()), 0)
            return " ".join(text[start : m.end() + 12].split())
    return ""


def nameless(text: str) -> str:
    """The numbers after a state that don't say what they are, like "830,750 40 400" in a row copied out of a PDF."""
    return next((m[1].strip() for m in NAMELESS.finditer(text) if re.search(r"\d{3}|\d,", m[1])), "")


# "35,000 / 71,000" and "35,000 of 71,000 SF" are what is for lease and the whole building
A_PART = re.compile(
    rf"\W*({listing.N[1:-1]})\s*(?:{listing.FEET})?\s*(?:/|(?:out )?of)\s*({listing.N[1:-1]})\s*(?:{listing.FEET})?\W*",
    re.I,
)


def spot(cells: list[str]) -> tuple[float, float] | None:
    """Where a row's own link to the map says it is."""
    m = SPOT.search(" ".join(cells))
    return (float(m[2]), float(m[1])) if m else None


def from_table(t: dict, under: tuple[str, ...] = ()) -> tuple[list[dict], tuple[str, ...]]:
    """`under` is the town in the last heading, for the rows below it that don't name one."""
    at, out, last, sums, over = t["at"], [], {}, Sums(t), False
    get = lambda cells, i: cells[i] if -1 < i < len(cells) else ""
    skip = t.get("skip", set())
    taken = skip | {i for role in ("address", "suite", "sqft", "space", "zip") for i in at.get(role, ())}
    head = t["head"]
    silent = lambda h: any(p.search(h) for p in (PRICE, OTHERS, NOT_AMPS, NOT_NOW))
    speaks = [i for i, h in enumerate(head) if i not in taken and not silent(h)]
    later = [i for i, h in enumerate(head) if i not in skip and NOT_NOW.search(h) and not PRICE.search(h)]
    powers = lambda i: any(p.search(head[i]) for p in NAMES["amps"])
    ours = {head[i].lower(): i for i in skip}
    for cells in t["rows"]:
        if LINES in head and skip:
            out.append(from_ours(cells, head, ours))
            continue
        first = lambda role: next((c for i in at.get(role, ()) if (c := get(cells, i))), "")
        sized = lambda role: next((s for i in at.get(role, ()) if (s := size(get(cells, i), get(head, i)))), None)
        line, sqft, space = get(cells, at["address"][0]), sized("sqft"), sized("space")
        for i in (*at.get("sqft", ()), *at.get("space", ())):
            if (m := A_PART.fullmatch(get(cells, i))) and min(
                both := [round(listing.number(n)) for n in m.groups()]
            ) >= 1000:
                space, sqft = sorted(both)
        full = [c for c in cells if c]
        # What follows a goodbye is about whoever wrote it
        over = over or bool(out) and len(full) == 1 and bool(GOODBYE.match(full[0]) or LEGAL.match(full[0]))
        if over:
            out.append({"text": " ".join(full)[:90], "street": "", "cells": cells, "aside": True})
            continue
        if len(full) == 1 and not street(full[0], True) and (TOWN.match(full[0]) or A_NAME.match(full[0])):
            if TOWN.match(full[0]):  # "TOLEDO, OH" over the buildings in it
                under = (full[0].strip(" :"),)
                continue
            under = (full[0].strip(" :"), *under[-1:])
        like = False
        extra = " ".join(get(cells, i) for i in at.get("suite", ()))
        there = spot(cells)
        summed = not there and sums.adds_up(cells, bool(line or extra))
        state = _state(first("state"))
        comma = "," if abroad(f"Town, {state}") else ""  # "Hamilton, ON" can't be read as a town of ours
        beside = around(line)[0] if "city" not in at and around(line) else ""  # "Address & City", then "State"
        city = " ".join(v for v in (first("city") + comma, state, first("zip")) if v and v not in beside.split())
        city = f"{beside} {city}".strip() if state or first("zip") else city
        if not line and last and (sqft or space or extra) and not summed and (not city or city == last["city"]):
            line, city, sqft = last["line"], last["city"], sqft or (space and last["sqft"])  # merged over its suites
        if (
            not line
            or summed
            or (t["mark"] == "," and _is_note(cells))
            or (WANTED_ROW.fullmatch(full[0]) and not street(line, True))
            or (re.match(r"\W*notes?\b\W", line, re.I) and not street(line, True))
            or (SUM.search(line) and not street(line, True))
            or not (there or sqft or space or city or whole_cell(line) or street(line, True) or listing.amps_in(line))
            or len(full) == 1
            and not street(line, True)
        ):
            out.append({"text": " ".join(full)[:90], "street": "", "cells": cells, "aside": True})
            continue
        if not city and not around(line) and last and "city" in at:  # a town merged over its buildings
            city, like = last["city"], bool(last["city"])
        last = {"line": line, "city": city, "sqft": sqft}
        told, unread, named = None, "", ""
        for i in at.get("amps", ()):
            if cell := get(cells, i):
                named = get(head, i)
                unit = "amps" if re.search(r"\bamp", named, re.I) else (UNIT.search(named) or ["", "amps"])[1]
                got = said_power(cell, unit, bool(re.search(r"\bamp", named, re.I)))
                told = got if got["amps"] or not told else told
                if got["amps"]:
                    break
                unread = unread or got["unread"]
        if told and told["amps"] and not re.search(r"\d\s*k?v\b|\d{3}\s*/\s*\d{3}", told["quote"], re.I):
            low = [v for i in at["amps"] for v in listing.volts(get(cells, i)) if v <= 600]  # "480V 3Ph" beside "1,600"
            told["volts"] = max(low, default=told["volts"])
        if not told or not told["amps"]:
            words = without_address("; ".join(get(cells, i) for i in speaks if get(cells, i)))
            got = listing.power(words)
            unread = unread or unused(words)[:40]
            for i in later:  # "Proposed Amps" says what could be there, so it is only quoted
                if not unread and re.search(r"\d{3}|\dk", c := get(cells, i)) and (powers(i) or listing.amps_in(c)):
                    unread = f"{head[i]}: {c}"[:40]
            told = {**got, "volts": got["volts"] or (told or {}).get("volts")}
        if (v := first("volts")) and (volts := listing.volts(v if re.search(r"v", v, re.I) else f"{v} volts")):
            told["volts"] = max([x for x in volts if x <= 600] or volts)
        own = bool(told.get("own") or re.search(r"suite|unit|space", named, re.I))
        if SAID_BY in ours and not told["amps"]:
            told |= typed_before(cells, head) or {"amps": None, "volts": None}
            own = bool(told["amps"])
        has = street(line, True) or whole_cell(line)
        out.append(
            {
                "text": line,
                "name": "" if has else line,
                "spot": there,
                "unsure": get(cells, ours.get("found", -1)).startswith("Closest match"),
                "street": has,
                "cell": whole_cell(line),
                "suite": suite(line) or space_name(extra),
                "towns": [*([city] if city else around(line)), *under, *([m] if (m := first("market")) else [])],
                "sqft": sqft,
                "space": space,
                **told,
                "unread": "" if told["amps"] else unread,
                "amps": told.get("own") or told["amps"],
                "own": own,
                "like": like,
                "cells": cells,
            }
        )
    return out, under


NOT_OURS = {"ontario": "ON", "new brunswick": "NB", "newfoundland": "NL", "mexico": "MX"}


def _state(cell: str) -> str:
    """The code for a state. Ontario is a town in California too, but not in a column of states."""
    word = cell.strip(". ").lower()
    return next((k for k, name in STATES.items() if word in (k.lower(), name.lower())), NOT_OURS.get(word, cell))


class Sums:
    """Tells a row that adds up the ones above it, whether or not it says so."""

    def __init__(self, t: dict):
        self.columns = [*t["at"].get("sqft", ()), *t["at"].get("space", ())]
        self.all, self.since, self.here = [], [], []  # the rows so far, since the last sum, and at the last address

    def adds_up(self, cells: list[str], named: bool) -> bool:
        words = " ".join(cells)
        numbers = not re.search(r"[a-z]{3}", re.sub(r"amps?|volts?|sq|ft|feet", "", words, flags=re.I), re.I)
        here = {i: size(cells[i]) or 0 if i < len(cells) else 0 for i in self.columns}
        same = lambda rows, i: rows and here[i] and abs(here[i] - sum(r[i] for r in rows)) <= len(rows)
        of = [self.all, self.since, self.here]
        # "Total" in the notes is about the building, so the word has to come first or stand alone
        first = next(filter(None, cells), "")
        total = SUM.search(first) or any(map(JUST_SUM.fullmatch, cells))
        total = total and not any(street(c, True) for c in cells)
        if total or not named and numbers and any(same(rows, i) for rows in of for i in self.columns):
            self.since, self.here = [], []
            return True
        if any(street(c, True) for c in cells):
            self.here = []
        for rows in of:
            rows.append(here)
        return False


# ---------- an email, or lines without names over the columns ----------


# "3534 Broadway", "4495 Dallas Ft Worth Turnpike", "13604 Interstate 35" and "5247 Camino Ruiz", with nothing else in the
# line. In the middle of one these are mostly directions
ALONE = re.compile(
    rf"\d{{3,6}}(?:-\d+)?\s+(?:{listing.SIDE}\s+)?(?:(?:interstate|i\s?h?)[\s-]?\d{{1,3}}"
    r"|(?:(?!(?:of|from|to|near|off|at|on|and|access|frontage|exit|miles?|min\w*|hours?|yards?|blocks?|via)\b)[\w.'’-]+\s+){0,4}?"
    r"(?:turnpike|tpke|causeway|cswy|trafficway|plaza|plz|broadway|path|cove|mall|wy|bl|pw|pky)"
    rf"|(?:via|(?:el\s+)?camino|avenida|calle|paseo)(?:\s+[\w.'’-]+){{1,4}}?)(?:\s+{listing.SIDE})?",
    re.I,
)


def alone(line: str) -> bool:
    known = ALONE.fullmatch(line.strip()) and is_street(line.strip()) and not street(line)
    return bool(known) and not NOT_OWN.search(line) and not re.search(r"\s[a-z]", line)


def lead(line: str) -> str:
    """The address a line starts with. "7550 Broadway - 100,000 SF - 2,000 amps" has one no rule knows, but what follows
    it gives it away."""
    if s := street(line):
        return s
    line = BULLET.sub("", line)
    if alone(line):
        return line.strip()
    told = listing.sizes(line), listing.amps_in(line)
    start = re.split(r",|\s[-–|]\s|\t|:|\s\(", line)[0].strip()
    if (all(told) or any(told) and STATED.search(line)) and re.match(
        r"[NSEW]?\d{2,6}\s+(?:[NSEW]\.?\s+)?\S*[A-Za-z]{3}", start
    ):
        rare = listing.RARE_WAY.match(start)  # "4055 International Plz Fort Worth"
        return rare[1] if rare else start if is_street(start) and len(start) <= 45 and not is_size(start) else ""
    return ""


def joined(lines: list[str]) -> list[str]:
    """The lines, with the town put behind a street no rule knows: "221 South Brooklyn" at the start of its part, then
    "Monroe, UT", and then its size or its amps."""
    lines, gone = [*lines], set()
    for i, (line, town, after) in enumerate(zip(lines, lines[1:], lines[2:])):
        plainly = re.fullmatch(r"\W*(\d{2,6} +(?=.*[A-Za-z]{3})\w[\w .'’-]{2,40})", line)
        if (
            plainly
            and not (i and lines[i - 1].strip())
            and not lead(line)
            and TOWN.match(town)
            and tells([after])
            and not lead(after)
        ):
            several = re.search(
                r"\b(?:options|properties|sites|listings|buildings|warehouses|spaces|locations)\b", line, re.I
            )
            if is_street(plainly[1]) and not (several or NOT_OWN.search(line) or re.match(r"\W*(?:19|20)\d\d\b", line)):
                lines[i] = f"{line.rstrip()}, {town.strip()}"
                gone.add(i + 1)
    return [line for i, line in enumerate(lines) if i not in gone]


def tells(lines: list[str]) -> bool:
    return any(listing.sizes(x) or listing.amps_in(x) for x in lines)


def headings(lines: list[str], named: set[int]) -> dict[int, str]:
    """The lines that only name a town for the buildings under them, and not for the one address above them. `named` are
    the ones about a building that has only a name."""
    on = {i for i, line in enumerate(lines) if lead(line)} | named
    towns = [i for i, line in enumerate(lines) if TOWN.match(line)]
    first = bool(towns) and towns[0] < min(on, default=0)  # the paste starts with a town, so towns come first in it
    out, filled = {}, [i for i, line in enumerate(lines) if line]
    for i, line in enumerate(lines):
        at = bisect_right(filled, i)
        after = filled[at : at + 2]
        alone = i == 0 or not lines[i - 1]
        if on.isdisjoint(after) or i in on:
            continue
        if i in towns:
            bare = i - 1 in on and (re.search(r"\d{5}\W*$", line) or not first)
            if alone or first and not bare:
                out[i] = line.strip(" :")
        elif alone and A_NAME.match(line) and after[0] in on:
            out[i] = line.strip(" :")
    return out


def groups(text: str, known) -> tuple[list[dict], list[str]]:
    """What is said about each building: its `lines`, with the one that has its address first, and `under`, the towns in
    the headings over it. An `office` is an address right under a name and a phone number. Then the words above the
    list. A heading over an address belongs to the building under it."""
    lines, over = [], False
    for line in joined(uncounted(text.splitlines())):
        line = BULLET.sub("", line).strip()
        over = over or (bool(GOODBYE.match(line) or LEGAL.match(line)) and any(map(lead, lines)))
        if over:  # what follows a goodbye is about whoever wrote it
            break
        lines.append(line)
    named = by_name(lines, known)
    over_all, parts, under = headings(lines, set(named)), [[]], ()
    for i, line in enumerate(lines):
        if i in over_all:
            town = bool(TOWN.match(line))
            under = (over_all[i],) if town else (over_all[i], *under[-1:])
            if parts[-1]:
                parts.append([])
            if town:
                continue
        if line:
            called = [x for x in lines[max(0, i - 4) : i] if x]
            office = any(CONTACT.search(x) and not lead(x) and not tells([x]) for x in called)
            parts[-1].append((line, under, office, named.get(i, "")))
        elif parts[-1]:
            parts.append([])
    found, above, loose, over = [], [], [], False  # `over` is whether the details stand over their address
    sized = lambda lines: any(map(listing.sizes, lines))
    powered = lambda lines: any(map(listing.amps_in, lines))
    flat = lambda parts: sum(parts, [])
    last = lambda: next((g for g in reversed(found) if not g["office"]), None)
    for part in filter(None, parts):
        said = [line for line, *_ in part]
        on = owners(part)
        if len(on) > 1 and not headed(said, on):  # not a heading over each address, so none of the lines is one
            on = owners(part, heading=False)
        if not on:
            # Details set apart by an empty line go to the building over them, unless it already has its own
            if (g := last()) and not sized(g["lines"]):
                g["lines"] += said
            else:
                loose.append(said)
            continue
        top, heads, start, before = on[0], headed(said, on), len(found), last()
        for a, b in zip(on, [*on[1:], len(part) + heads]):
            mine = [said[a], *said[a + 1 : b - heads], *said[a - heads : a]]
            called = part[a][2] or found and CONTACT.search("\n".join(mine))
            office = bool(called) and not tells(mine)
            found.append({"lines": mine, "under": part[a][1], "office": office, "named": part[a][3]})
        if heads:
            above += said[: top - heads]
        elif top and (start or len(on) == 1 and sized(said[:top])):
            found[start]["lines"] += said[:top]
        else:
            above += said[:top]
        if loose:
            # Details between two buildings are about the one over them, unless the first one had its own over it too.
            # Then what has the size and all that follows is about the next one, but not amps the one before still lacks
            new, i = found[start], max((i for i, x in enumerate(loose) if sized(x)), default=None)
            its = i is not None and not sized(new["lines"]) and not new["office"]
            if its and before:
                lacking = powered(flat(loose[i:])) and not powered(before["lines"] + flat(loose[:i]))
                its = over and not lacking
            i = (i if before else 0) if its else len(loose)
            over = over or its
            (before["lines"] if before else above).extend(flat(loose[:i]))
            new["lines"] += flat(loose[i:])
            loose = []
    g = last()
    (g["lines"] if g else above).extend(flat(loose))
    return without_sums(found), above


def without_sums(found: list[dict]) -> list[dict]:
    """The buildings without the lines under a list that are about all of them, or about what a client wants."""
    most = lambda lines: max((s for x in lines for s, _ in listing.sizes(x)), default=0)
    amps = lambda lines: listing.power("\n".join(map(without_address, lines)))["amps"] or 0
    sums = [[x for x in g["lines"][1:] if IN_ALL.search(x) and tells([x]) and not lead(x)] for g in found]
    for g, own in zip(found, sums):
        rest = [
            x for x in g["lines"][1:] if not (WANTED.match(x) and tells([x]) or CLOSING.match(x) and not tells([x]))
        ]
        # When more than one building has a total, each is its building's own
        if len(found) > 1 and len(own) == 1 and sum(map(bool, sums)) == 1:
            others = [g["lines"][0], *(x for x in rest if x not in own)]
            size, its, rows = most(own), most(others), [others if o is g else o["lines"] for o in found]
            # A little more than the warehouse is the warehouse with its office
            sums_up = abs(size - sum(map(most, rows))) < 0.02 * size or size > 1.25 * its
            if its and sums_up if size else amps(others) and abs(amps(own) - sum(map(amps, rows))) < 50:
                rest = others[1:]
        g["lines"] = [g["lines"][0], *rest]
    return found


def headed(lines: list[str], on: list[int]) -> int:
    """How many lines over each address, the ones at `on`, are about it and not about the building before it."""
    top, pairs = on[0], [*zip(on, on[1:])]
    if not top or not pairs:
        return 0
    if on[-1] == len(lines) - 1 and all(b - a - 1 == top for a, b in pairs):
        return top
    # "Haven Center - 166,300 SF" over every address, up to two lines higher, and the last address has fewer sizes under
    # it than the others
    has = [bool(listing.sizes(x)) for x in lines]
    if sum(has[on[-1] :]) >= min(sum(has[a:b]) for a, b in pairs):
        return 0
    for n in range(1, min(top, 3) + 1):
        alike = all(has[i - n] and not any(has[i - n + 1 : i + 1]) for i in on)
        if alike and len({is_size(lines[i - n]) for i in on}) == 1:
            return n
    return 0


CODES = "|".join(STATES)
SPELLED = "|".join([*STATES.values(), *map(str.upper, STATES.values())])
CODE_OF = {name.upper(): code for code, name in STATES.items()}
# "Gateway Center, Fontana, CA" is a name, then its town. A state spelled out has a comma before it
IN_TOWN = re.compile(
    r"(?:^|[,;:|(\t–—•]| - )\s*((?:[^\W\d][\w.'’-]* ){0,3}[^\W\d][\w.'’-]*)"
    rf"(?:(,? )({CODES})|(, ?)({SPELLED}))\b(?!['’-])"
)
# What a line can be about besides a building: "Sublease from Walmart, Bentonville, AR - 200,000 SF"
NOT_OWN = re.compile(
    r"availab|listing|portfolio|\bproperties|require|\bsearch|market|report|\b(?:sub)?leas|\brent|tenant|\bpower|\bdrive|minutes"
    r"|\bsold|\bsales?\b|client|total|\bbuildings\b|update|\btour\b|construction|\bdeliver(?!y station)|vintage|transformer"
    r"|switchgear|owner|landlord"
    r"|broker|contact|\bclear\b|\bclass\b|\bspaces?\b|\bsites\b|locations|opportunit",
    re.I,
)


def is_state(line: str, code: str, comma: bool, end: int) -> bool:
    """In a line all in capitals, IN and OR are words, unless a comma or what is around them says otherwise. "Home Depot
    DC" is a distribution center."""
    if code == "DC" and not comma:
        return bool(re.search(r"\bwashington\W+$", line[: end - 2], re.I))
    if code not in ("IN", "OR", "ME", "OK") or comma or line != line.upper():
        return code in STATES
    town = not re.search(r"(?:\d|\bSF|\bFEET|\bAMPS|\bVOLTS)\W*$", line[: end - 2])  # "1,600 AMPS OR 2,000 AMPS"
    return town and bool(re.match(r"\s*(?:\d{5}\b|\d{1,3},\d{3}|[,;|(–-]|$)", line[end:]))


def town_in(line: str) -> str:
    """The town a line says it is in, "fontana ca", or nothing."""
    line = line.replace(street(line) or "\n", ",")  # "5350 C Ave NE" isn't in Nebraska
    told = ((m[1], m[3] or CODE_OF[m[5].upper()], "," in (m[2] or m[4]), m.end()) for m in IN_TOWN.finditer(line))
    return plain(next((f"{town} {code}" for town, code, comma, end in told if is_state(line, code, comma, end)), ""))


def names_state(line: str) -> bool:
    line = re.sub(r"\bID ?[:#]", "", line)
    short = any(is_state(line, m[1], m[0][0] == ",", m.end(1)) for m in STATED.finditer(line))
    return short or bool(re.search(rf", ?(?:{SPELLED})\b", line))


# "Victory Packaging, Austell, GA", "Building on Kennedy Road - Forest Park, GA 30297 - 120,000 SF" and "Prologis, Inc.
# (Dallas, Texas) 90,000 SF"
A_BUILDING = re.compile(
    r"\W*(\w(?:[^,|\t]|,(?=\s*(?:inc|llc|ltd|l\.?p|corp|co)\b)){1,59}?)\s*(?:[,|\t(–—]|\s-(?=\s))\s*"
    rf"((?!(?:{CODES})\b)[^\W\d](?:(?!\s-\s)[\w .'’/-]){{1,34}}?(?:,?\s+(?-i:{CODES})|,\s*(?:{SPELLED}))\b"
    r"(?:\s+\d{5}(?:-\d{4})?)?)[\s.)]*(?:[,|\t(–—-].*|\d.*)?",
    re.I,
)
NOT_A_NAME = re.compile(
    r"\b(?:avail\w*|listings?|portfolio|require\w*|search|report|(?:sub)?-?leas(?:e|es|ed|ing)|rents?|tenants?|minutes|sold|sales?"
    r"|clients?|totals?|buildings|updated?|tours?|under construction|deliver(?:s|ed|ing)|vintage|transformers?|switchgear"
    r"|owners?|landlord|broker|contact|clear|class|spaces?|sites|locations|opportunit\w*)\b"
    # "Power by MLGW" and "Submarket: Airport", but not "Power Systems" and "Market Center"
    r"|\b(?:power|service|electric\w*|gas|water|served|owned|managed|built|marketed) (?:is |comes )?(?:by|from)\b"
    r"|\b(?:utilit\w+|power|electric\w*|service|(?:sub)?market|county|region|area|zoning|zoned)\s*:",
    re.I,
)
OURS_ON = "Building on "  # what Pop Rocks calls one without a name or an address


def named_in(line: str) -> tuple[str, str]:
    """What a line without an address calls its building, and the town it puts behind that."""
    m = A_BUILDING.fullmatch(BULLET.sub("", line))
    name = m[1].strip() if m else ""
    fine = name and re.search(r"[^\W\d]{2}|^\d[A-Z]", name) and not (NOT_ONE.match(name) or tells([name]))
    return (name, m[2]) if fine else ("", "")


def its_name(line: str) -> str:
    """The name, unless the line is more likely about something else: "Sublease from Walmart, Bentonville, AR"."""
    name, _ = named_in(line)
    return name if name.startswith(OURS_ON) or not NOT_A_NAME.search(name) else ""


def start_of(line: str) -> str:
    """A line up to its first comma or dash, where the town is on another one: "Building on Elm Road, 90,000 SF"."""
    start = re.split(r"\s*[,|\t(–—]|\s-\s", BULLET.sub("", line))[0].strip()
    return start if 2 < len(start) <= 60 and re.search(r"[^\W\d]{2}", start) and not tells([start]) else ""


def by_name(lines: list[str], known) -> dict[int, str]:
    """The lines that name a building of their own, and its name. A list can have one on every line, or in a block with
    its town and its size under it. A name that stands over or under an address is about that one. `known` says whether
    the map has a building of that name in a town."""
    out, run, over, block = {}, [], "", 0  # `run` is lines after each other that each could be a building
    for i, line in [*enumerate(lines), (len(lines), "The end")]:
        if not line or TOWN.match(line):
            block += not line
            if line and (not i or not lines[i - 1]):
                over = line  # the town for the ones under it
            continue
        below = [*lines[i + 1 : i + 3], "", ""]
        name, town = named_in(line)
        whole = not (i and lines[i - 1]) and TOWN.match(below[0]) and tells([below[1]])  # a block of its own
        if not name and (start := start_of(line)):
            name, town = start, below[0] if TOWN.match(below[0]) else over
        ours = name.startswith(OURS_ON) and bool(town)
        sure = bool(name and town) and (ours or bool(known(name, town)) or whole and bool(out or run or block))
        at = {
            "i": i,
            "name": name,
            "address": bool(lead(line)),
            "town": town_in(line) or plain(town),
            "bare": not tells([line]),
            "sqft": max((n for n, _ in listing.sizes(line)), default=0),
            "sure": sure and not lead(line),
            "block": block,
        }
        if at["address"] or at["sure"] or its_name(line):
            up = run[-1] if run else at
            # What the address over it leaves out, like "Miller Center, Memphis, TN, 200,000 SF", is about that one
            left_out = up["address"] and up["bare"] and up["town"] in ("", at["town"])
            if at["address"] or at["bare"] or at["sure"] or not left_out:
                run.append(at)
            continue
        out |= _own(run)
        run = []
    return out


def _own(run: list[dict]) -> dict[int, str]:
    """Which of these lines name a building of their own, and not the one at the address beside them. One that the map
    has can't be that one when both say how big they are and it isn't the same."""
    other = lambda x, y: x["sure"] and x["sqft"] and y["sqft"] and not 0.9 < x["sqft"] / y["sqft"] < 1.1
    near = lambda x, y: y["address"] and y["town"] in ("", x["town"]) and not other(x, y)
    blocks = {x["block"]: [y for y in run if y["block"] == x["block"]] for x in run}
    for pair in blocks.values() if len(blocks) > 1 else ():  # a name and an address, apart from the others
        names = [x for x in pair if not x["address"]]
        if len(pair) == 2 and len(names) == 1 and any(near(names[0], x) for x in pair) and any(x["bare"] for x in pair):
            run = [x for x in run if x is not names[0]]
    names = [k for k, x in enumerate(run) if not x["address"]]
    beside = lambda k, step: 0 <= k + step < len(run) and near(run[k], run[k + step])
    if any(all(beside(k, step) for k in names) for step in (1, -1)):  # every one of them is
        if 2 * len(names) == len(run) or names == [0] and not run[0]["sure"]:
            return {}
    return {run[k]["i"]: run[k]["name"] for k in names if len(run) > 1 or run[k]["sure"]}


def owners(part: list[tuple], heading: bool = True) -> list[int]:
    """Which lines of a part are each about a building of their own. Most have its address. The others name it and its
    state: "Airport Center, Memphis, TN, 200,000 SF, 2,000 amps". One of those can also be the `heading` of the address
    under it, when that one says nothing more, or be about the address above it."""
    lines, count = [line for line, *_ in part], len(part)
    leads = [bool(lead(line)) for line in lines]
    told = [(bool(listing.sizes(line)), bool(listing.amps_in(line))) for line in lines]
    bare = lambda i: i < count and leads[i] and not any(told[i])
    # Every address without a number has the line about it right below
    paired = all(i + 1 < count and any(told[i + 1]) and not leads[i + 1] for i in range(count) if bare(i))
    on, has, above = [], (False, False), ""  # what the building so far says of its size and amps, and its town
    for i, line in enumerate(lines):
        own = leads[i] or bool(part[i][3])
        if not own and any(told[i]) and names_state(line):
            here = town_in(line)
            apart = bool(above and here) and not above.endswith(here) and not here.endswith(above)
            if all(told[i]):
                if on and not any(has):
                    own = apart and not paired and not NOT_OWN.search(line) and not (heading and bare(i + 1))
                else:
                    own = not bare(i + 1) or not heading and apart
            elif not on:  # "Gateway Building 3, Fontana, CA, 60,000 SF" over addresses with a size of their own
                next_town = town_in(lines[i + 1]) if i + 1 < count and leads[i + 1] else ""
                alike = next_town and any(a and b for a, b in zip(told[i], told[i + 1]))
                own = bool(alike) and here and here != next_town and not NOT_OWN.search(line)
            elif apart:
                name = re.split(r",|\s[-–—|•]\s", line)[0].strip()
                named = re.match(r"[^\W\d].{2,59}$", name) and not here.startswith(plain(name))
                again = told[i][0] and has[0] or told[i][1] and has[1] or any(told[on[-1]])
                if named and not (tells([name]) or SUITE.match(name) or NOT_OWN.search(line)):
                    own = (again or bare(i + 1) and not any(has) and not paired) and not (heading and bare(i + 1))
        if own:
            on.append(i)
            has, above = told[i], town_in(line) or next(filter(None, map(town_in, part[i][1])), "")
        else:
            has = has[0] or told[i][0], has[1] or told[i][1]
            above = above or on and i == on[-1] + 1 and town_in(line) or ""
    return on


def suites(lines: list[str]) -> list[list[str]]:
    """The lines about each suite, when a building has a line for every one of them, over what is said of all."""
    starts = [
        i for i, x in enumerate(lines) if i and (m := SUITE.search(x)) and not x[: m.start()].strip(" -") and tells([x])
    ]
    if len(starts) < 2:
        return [lines]
    shared = lines[: starts[0]]
    return [[*shared[:1], *lines[a:b], *shared[1:]] for a, b in zip(starts, [*starts[1:], len(lines)])]


def told_in(lines: list[str], name: str = "") -> dict:
    """What the lines about one building, or one suite of it, say. The first one has its address or its `name`."""
    whole, named = "\n".join(lines), lead(lines[0])
    about = without_address(lines[0]) + "\n" + "\n".join(map(without_address, lines[1:]))
    sizes, told = listing.sizes(whole), listing.power(about)
    return {
        "text": lines[0],
        "name": "" if named else name or its_name(lines[0]),
        "street": named,
        "cell": "",
        "suite": suite(lines[0].partition(named)[2] if named else lines[0]),
        "towns": [*(around(lines[0]) if named else [lines[0]]), *(x[:90] for x in lines[1:3])],
        "sqft": listing.its_size(whole, sizes),
        "space": listing.space(whole, sizes),
        **told,
        "unread": "" if told["amps"] else (unused(about) or nameless(about))[:40],
        "cells": [" ".join(whole.split())],
    }


def settled(r: dict) -> dict:
    """A row with the amps it is about: its suite's own, where someone said them."""
    return {**r, "amps": r["own"] or r["amps"], "own": bool(r["own"])}


def nobody(_name: str, _town: str) -> bool:
    """What a list is read with when there is no map at hand."""
    return False


def from_lines(text: str, known=nobody) -> tuple[list[dict], str]:
    found, above = groups(text, known)
    some = any(tells(g["lines"]) for g in found)
    out = []
    for g in found:
        split = suites(g["lines"])
        for lines in split:
            r = told_in(lines, g["named"])
            if len(split) > 1:
                r["suite"] = suite(lines[1])
                if r["amps"] and not r["own"]:  # the building's amps on top, and the suite's here
                    here = [without_address(x) for x in lines[1:] if not all(x in part for part in split)]
                    amps = listing.power("\n".join(here))["amps"]
                    r["own"] = amps if amps and amps < r["amps"] else None
            whole = "\n".join(lines)
            office = g["office"] or CONTACT.search(whole) or alone(lines[0])  # "1290 Broadway" under a name
            if some and not r["sqft"] and not r["amps"] and office:  # the broker's own
                out.append({"text": lines[0][:90], "street": "", "cells": r["cells"], "aside": True})
                continue
            r["towns"] += g["under"]
            out.append(settled(r) | {"listed": bool(g["named"])})
    return out, "\n".join(above)


def from_ours(cells: list[str], head: list[str], ours: dict[str, int]) -> dict:
    """A line of a list that came without columns, back from the spreadsheet Pop Rocks made of it."""
    get = lambda name: cells[ours[name]] if ours.get(name, len(cells)) < len(cells) else ""
    r, called = told_in([cells[head.index(LINES)]]), get("building on the map")
    if not r["street"] and not r["name"] and called:  # "Building on Elm Road, Dayton, OH"
        r |= {k: v for k, v in told_in([called]).items() if k in ("name", "street", "towns")}
    if not r["amps"]:
        r |= typed_before(cells, head)
    return settled(r) | {
        "cells": cells,
        "spot": spot(cells),
        "unsure": get("found").startswith("Closest match"),
    }


def read(text: str, known=nobody) -> dict:
    """The rows of a list, the words above it, and what its columns were called. Rows without an address are kept
    `aside`, so nothing goes missing without a word. `guessed` names the columns that came without a name. `known` says
    whether the map has a building of some name in some town."""
    guessed = ""
    if found := tables(text):
        rows, head, under = [], [*found[0]["head"]], ()
        for t in found:
            some, under = from_table(t, under)
            # A second table keeps its cells under the first one's names, and brings the names only it has
            spots = []
            for name in t["head"]:
                same = [i for i, h in enumerate(head) if name and h.lower() == name.lower() and i not in spots]
                if t is found[0]:
                    same = [len(spots)]
                elif not same:
                    head.append(name)
                    same = [len(head) - 1]
                spots.append(same[0])
            for r in some:
                if t is not found[0]:
                    cells = [""] * len(head)
                    for i, c in enumerate(r["cells"]):
                        if i < len(spots):
                            cells[spots[i]] = c
                    r["cells"] = cells
            rows += some
            if t.get("guessed"):
                guessed = ", ".join(dict.fromkeys(filter(None, t["head"])))
        # A list that starts without its columns named, and names them further down
        above = found[0]["above"]
        early, _ = from_lines(above)
        listed = {r["street"].lower() for r in rows}
        rows = [
            r for r in early if not r.get("aside") and r["street"].lower() not in listed and _is_row(r["text"])
        ] + rows
        wide = max(map(len, [head, *(r["cells"] for r in rows)]))
        head = [*head, *[""] * wide][:wide]
    else:
        rows, above = from_lines(tidy(text), known)
        head = ["Your list"]
    real = [r for r in rows if not r.get("aside")]
    _shared(real)
    return {
        "rows": real[:MOST],
        "aside": [r for r in rows if r.get("aside")],
        "left": max(0, len(real) - MOST),
        "head": head,
        "above": above,
        "guessed": guessed,
    }


def _is_row(line: str) -> bool:
    """A building over the names of the columns: its address, then its size or amps. "2026 Site Survey, 100,000+ SF" and
    "4550 Industrial Pkwy is the best one, 250,000 SF" are only words about the list."""
    line = BULLET.sub("", line).strip()
    m = listing.STREET.match(line)
    said = re.search(r"\b(?:is|are|was|were|has|have|needs?|will|here|min|minimum)\b", line, re.I)
    return bool(m and is_street(m[1], line[m.end(1) :]) and tells([line])) and not said and not NOT_OWN.search(line)


def _shared(rows: list[dict]) -> None:
    """Suites of one building with different amps have their own service. The same amps on each is the building's."""
    same = {}
    for r in rows:
        if r["street"] and r["amps"]:
            same.setdefault((r["street"].lower(), *r["towns"][:1]), []).append(r)
    for group in same.values():
        for r in group:
            r["own"] = r["own"] or len({g["amps"] for g in group}) > 1 or bool(r["suite"] and len(group) == 1)


NAME_THEN_NUMBER = re.compile(
    r"^[^\w\n]*([A-Za-z][A-Za-z ./()]{1,28}?)(?:[ \t]+|[ \t]*\n[ \t]*)(\d{1,3}(?:,\d{3})+)(?=[ \t]*$)", re.M
)


SHORTHAND = re.compile(r"(?<= [-–|] )(\d{2,4})k(?=[ \t]*(?:[-–|]|$))", re.M | re.I)  # "Lenexa KS - 120k - 1600a"


# "2,000 amps, 480V" and nothing else
JUST_AMPS = re.compile(r"\W*[\d,]{3,6}\s*(?:a|amps?)\b[\s\d/,vol–-]*(?:ph\w*)?\W*", re.I)


def side_by_side(text: str) -> str:
    """A table that came out of a PDF one column at a time: the addresses, then as many sizes, then as many amps. Turned
    back into a line for each building when every column counts the same."""
    runs = []
    for line in filter(str.strip, text.splitlines()):
        kind = "size" if is_size(line) else "amps" if JUST_AMPS.fullmatch(line) else "at" if lead(line) else ""
        kind = kind or ("at" if street(line, True) and around(line) else "")
        runs.append([kind, []]) if not runs or runs[-1][0] != kind else None
        runs[-1][1].append(line.strip())
    columns = {kind: lines for kind, lines in runs if kind}
    count = len(columns.get("at", ()))
    if count < 2 or len(columns) < 2 or len(columns) != sum(bool(kind) for kind, _ in runs):
        return text
    if any(len(lines) != count for lines in columns.values()) or runs[0][0] and runs[0][0] != "at":
        return text
    said = [line for kind, lines in runs if not kind for line in lines if not PLAIN_NAME.fullmatch(line)]
    bare = lambda kind, c: (
        c if kind != "size" or listing.IN_FEET.search(c) or listing.IN_METERS.search(c) else f"{c} SF"
    )
    rows = [", ".join(bare(kind, lines[i]) for kind, lines in columns.items()) for i in range(count)]
    return "\n".join([*said, *rows])


BARE_CELL = re.compile(r"[\d,/ ]+")
# "Suite Size Office Loading Power Rate" over "100 14,400 SF 2,100 SF 2 docks 400 amps $9.25", out of a PDF
SUITE_NAMES = re.compile(
    r"\s*(?:suite|unit|space|bay)s?\b[ #]*(?:(?:size|sf|s\.f\.|sq\.? ?ft\.?|area|office|clear|height|docks?|doors?|loading"
    r"|power|amps|volts|rate|rent|price|available|availability|dh|gl|grade|level|nnn|type|use)\b\W*){2,}",
    re.I,
)
SUITE_ROW = re.compile(
    rf"\s*#?([A-Z]{{0,2}}\d{{0,4}}(?:-?[A-Z\d]{{1,3}})?)\s+(\d{{1,3}},\d{{3}})\b(?:\s*{listing.FEET}(?!\w))?", re.I
)


A_SUITE_LINE = re.compile(r"[ ]*(?:suite|ste|unit|space|bay)?[^\w\t]*[\w-]{0,6} {2,}\S[^\t]*\Z", re.I)


def suite_rows(text: str) -> str:
    """A table of suites under the address of their building, with what each number is written behind it, so that every
    row reads by itself: "Suite 100 - 44,000 SF - 800 amps"."""
    out, at, spaced_out, floors = [], None, False, False
    for line in text.splitlines():
        if A_SUITE_LINE.match(line) and "|" not in line:
            line = re.sub(r" {2,}", "\t", line.strip())
        cells = [c.strip() for c in (line if "\t" in line else line.strip(" |").replace("|", "\t")).split("\t")]
        if (
            len(cells) > 2
            and re.fullmatch(r"floor|fl\.?|level|no\.?|#|\d{1,2}|[A-Z]", cells[0], re.I)
            and (floors or any(p.search(cells[1]) for p in NAMES["suite"]))
        ):
            cells, floors = cells[1:], True  # "Floor" before "Suite"
        if (
            len(cells) > 1
            and any(p.search(cells[0]) for p in NAMES["suite"])
            and not any(street(c, True) for c in cells)
        ):
            find = lambda *ways: next((i for i, c in enumerate(cells) if any(p.search(c) for p in ways)), None)
            feet = next(
                (i for i, c in enumerate(cells) if AREA.search(c) and not NOT_AREA.search(c) and not PRICE.search(c)),
                None,
            )
            amps = find(*NAMES["amps"][:1]) or find(*NAMES["amps"][1:3])
            volts = find(*NAMES["volts"])
            at = (feet, amps, volts if volts != amps else None) if feet is not None else None
        elif (
            at
            and len(cells) > max(i or 0 for i in at)
            and re.fullmatch(r"(?:(?:suite|unit)\s*)?#?[\w-]{1,6}", cells[0], re.I)
        ):
            named = cells[0] if re.match(r"suite|unit", cells[0], re.I) else f"Suite {cells[0]}"
            says = lambda i, unit: (
                ""
                if i is None or not re.search(r"\d", cells[i])
                else f" - {cells[i]}{unit * bool(BARE_CELL.fullmatch(cells[i]))}"
            )
            size = cells[at[0]] + " SF" * (not listing.IN_FEET.search(cells[at[0]]))
            line = f"{named} - {size}{says(at[1], ' amps')}{says(at[2], ' volts')}"
        elif spaced_out and (m := SUITE_ROW.match(line)):
            line = f"Suite {m[1]} - {m[2]} SF{line[m.end() :]}"
        elif line.strip() and not (at and street(line) and not tells([line])):  # the address can stand under the names
            at, spaced_out = None, bool(SUITE_NAMES.fullmatch(line) and AREA.search(line))
        out.append(line)
    return "\n".join(out)


A_SENTENCE = re.compile(r"(?<=[.;])\s+(?=[A-Z\d(])|\s+(?=\(?\d{1,2}\)\s)")


def one_a_line(line: str) -> str:
    """Several buildings, or several suites, told in one paragraph, with a line for each: "First is 2400 Spiegel Drive,
    332,300 SF with 3,000 amps. Next would be 4555 Creekside Parkway". Any other line stays as it is."""

    def streets(words: str) -> list[int]:
        found = [m for m in listing.STREET.finditer(words) if is_street(m[1], words[m.end(1) :])]
        return [m.start(1) for m in {m[1].split()[0]: m for m in reversed(found)}.values()][::-1]

    def begins(words: str) -> bool:
        m = SUITE.search(words)
        return bool(m and not words[: m.start()].strip(" -•*") and listing.sizes(words) and listing.amps_in(words))

    at = streets(line)
    said = A_SENTENCE.split(line)
    if len(at) < 2 and sum(map(begins, said)) < 2:
        return line
    starts = begins if len(at) < 2 else streets
    parts = [""]
    for words in said:
        parts.append(words) if starts(words) else parts.append(f"{parts.pop()} {words}".strip())
    # One sentence with all of them in it, each with its own numbers behind it
    if len(at) > 1 and any(len(streets(words)) > 1 for words in parts) and not tells([line[: at[0]]]):
        parts = [line[: at[0]], *(line[a:b] for a, b in zip(at, [*at[1:], len(line)]))]
    first, own = (parts[0], parts[1:]) if not starts(parts[0]) else ("", parts)
    whole = sum(tells([p]) for p in own) > 1 and all(tells([p]) or not CONTACT.search(p) for p in own)
    alone = len(at) < 2 or all(len(streets(p)) == 1 for p in own)
    return "\n".join(filter(None, [first, *own])) if whole and alone else line


OVER_VOLTS = re.compile(r"\s*\n\s*volts?\b(?!\s*\n\s*(?:\d{3}\s*/\s*)?\d{3}\b)", re.I)
# The columns of a header line out of a PDF, "Address City Bldg SF Avail SF Clear Height Amps", where only spaces part them
COLUMN = (
    r"(?:(?:building|bldg|total|rentable|available|avail\.?|office|warehouse|land|lot|max|min)\s+){0,2}"
    r"(?:sq\.?\s*ft\.?|square\s+(?:feet|footage)|r?s\.?f\.?|size|rba|gla)(?=\s|$)%s"
    r"|(?:clear|ceiling|dock|drive-?in|lease|asking|year|lot|land)\s+(?:height|ht\.?|doors?|rate|rent|price|built|size|acres?)"
    r"|\S+"
)
COLUMNS = [re.compile(COLUMN % more, re.I) for more in (r"(?:\s+avail(?:able)?\b(?!\s+(?:s|area)))?", "")]
IN_WORDS = re.compile(
    r"(?:address|street|property|building|bldg|site|location|name|city|town|state|(?:sub)?market|county|no\.?|#|id|suite|unit|/)\W*",
    re.I,
)
A_SIZE = re.compile(r"\bsq|\br?s\.?f\b|\bsize\b|\brba\b|\bgla\b|^avail\w*\W*$", re.I)
PART_SIZE = re.compile(r"office|warehouse|\bland\b|\blot\b|\bmax|\bmin", re.I)
TO_NUMBERS = re.compile(r"[^\d$]*\s")
A_NUMBER = re.compile(
    rf"(?:[$±]?\d[\d,.]*(?:\s?(?:{listing.FEET}|amps?|a|volts?|v)(?![\w/]))?['’\"%]?|-|–|n/a|tbd)(?=\s|$)\s*", re.I
)


def _run(line: str, zips: bool) -> list[tuple[int, int]]:
    """Where the numbers behind an address stand, as long as nothing comes in between."""
    street, out = lead(line) or (m := listing.STREET.search(line)) and m[0] or "", []
    behind = street and re.search(r"\s+".join(map(re.escape, street.split())), line)
    behind = behind and (re.compile(r"\W*" + SUITE.pattern, re.I).match(line, behind.end()) or behind)
    after = TO_NUMBERS.match(line, behind.end()) if behind else None
    at = after.end() if after else len(line)
    while m := A_NUMBER.match(line, at):
        out.append((at, at + len(m[0].rstrip())))
        at = m.end()
    zipped = not zips and out and re.search(r"\b[A-Z]{2}\s+\d{5}$", line[: out[0][1]])
    return out[1:] if zipped else out


def _says(name: str) -> str:
    """What the numbers under this name are, when it is one of the four we read."""
    name = name.lower()
    if A_SIZE.search(name):
        return "" if PART_SIZE.search(name) else "space" if "avail" in name else "sqft"
    return "amps" if name in ("amp", "amps", "amperage", "power") else "volts" if name.startswith("volt") else ""


def _below(i: int, end: int, lines: list[str], runs: dict) -> dict:
    """The rows that stand right under line i, with no more than two other lines in between, and as long as most are."""
    found, others = {}, 0
    for j in range(i + 1, end):
        if j in runs:
            found[j], others = runs[j], 0
        elif lines[j].strip():
            others += 1
        if others > 2:
            break
    usual, times = Counter(map(len, found.values())).most_common(1)[0] if found else (0, 0)
    return {j: run for j, run in found.items() if len(run) == usual} if times > 1 else {}


def under_names(text: str) -> str:
    """Rows out of a PDF, "8500 Mercury Ln Pico Rivera 71,000 24 1,600" under "Address City SF Clear Amps". The numbers
    behind the town stand under the names behind "City", so the sizes, the amps and the volts get their words."""
    lines, zips = uncounted(text.splitlines()), bool(re.search(r"\bzip\b", text, re.I))
    runs = {i: run for i, line in enumerate(lines) if "\t" not in line and (run := _run(line, zips))}
    units = {"sqft": " SF", "space": " SF available", "amps": " amps", "volts": " volts"}
    fine = {"sqft": (1000, 1e7), "space": (1000, 1e7), "amps": (100, 1e4), "volts": (120, 600)}
    value = lambda cell: listing.number(re.sub(r"[^\d.]", "", cell).strip(".") or "0")
    fits = lambda role, cell: fine[role][0] <= value(cell) <= fine[role][1] or role != "sqft" and value(cell) == 0
    heads = [i for i, n in enumerate(lines) if not re.search(r"\d", n) and any(p.search(n) for p in NAMES["address"])]
    for i, end in zip(heads, [*heads[1:], len(lines)]) if len(runs) > 1 else []:
        rows = _below(i, end, lines, runs)
        cells = {j: [lines[j][a:b] for a, b in run] for j, run in rows.items()}
        for columns in COLUMNS if rows else []:
            names = columns.findall(lines[i].strip())
            words = next((k for k, name in enumerate(names) if not IN_WORDS.fullmatch(name)), len(names))
            names = names[words : words + max(map(len, cells.values()))]
            called = [_says(name) for name in names]
            if "sqft" not in called and "space" in called:
                called[called.index("space")] = "sqft"
            at = {role: called.index(role) for role in units if role in called}
            if not words or "sqft" not in at or not all(fits(k, row[at[k]]) for row in cells.values() for k in at):
                continue
            pairs = [pair for row in cells.values() for pair in zip(names, row)]
            if any(listing.IN_FEET.search(cell) and not A_SIZE.search(name) for name, cell in pairs):
                continue  # "Building Size Available" is two names when two sizes stand under it
            for j, row in cells.items():
                for role, k in at.items():
                    if value(row[k]):
                        row[k] = re.sub(r"\s*[a-z.]+$", "", row[k], flags=re.I) + units[role]
                start, end = rows[j][0][0], rows[j][-1][1]
                lines[j] = f"{lines[j][:start]}{', '.join(row)}{lines[j][end:]}"
            break
    return "\n".join(lines)


def tidy(text: str) -> str:
    """Cells copied without the row that names them: a bare "200,000" between tabs is a size, unless the only other cell
    says what it is: "Amps", then "2,000". The same goes for "Building SF" with "121,000" behind it or on the next line."""
    bare = lambda c: f"{c.strip()} SF" if re.fullmatch(r"\s*(\d{1,3}(,\d{3})+|\d{6,7})\s*", c) else c.strip()

    def joined_up(line: str) -> str:
        cells = [c for c in line.split("\t") if c.strip()]
        if len(cells) == 2 and PLAIN_NAME.fullmatch(cells[0].strip()) and re.match(r"\W*\d", cells[1]):
            return f"{cells[0].strip(' :')}: {cells[1].strip()}"
        return ", ".join(map(bare, line.split("\t")))

    text = suite_rows(under_names(side_by_side(text)))
    text = "\n".join(joined_up(line) if "\t" in line else one_a_line(line) for line in text.splitlines())
    named = lambda m: AREA.search(m[1]) or re.search(r"\bamp", m[1], re.I)
    # but in "120,000", "SF Available", "2,000", "amps" every number stands over its own words
    over = lambda m: listing.CALLOUT.match(text, m.end()) or OVER_VOLTS.match(text, m.end())
    plainly = lambda m: f"{m[1]}: {m[2]}" if PLAIN_NAME.fullmatch(m[1]) and named(m) and not over(m) else m[0]
    text = NAME_THEN_NUMBER.sub(plainly, text)
    return SHORTHAND.sub(r"\1k SF", text)


def is_one(text: str, known=nobody, single: bool = False) -> bool:
    """A single listing names one building, and maybe the broker's own office. A list is mostly addresses, or has two
    that each say their own size or amps. `single` is for a text that surely has one address, and maybe suites."""
    if tables(text):
        return False
    rows = [
        r for r in from_lines(tidy(text), known)[0] if not r.get("aside") and (r["sqft"] or r["amps"] or r["listed"])
    ]
    rows = [r for r in rows if r["street"] or not r["text"].lstrip().startswith(">")]  # what an older email asked for
    if (
        not single
        and len({r["name"] if r["listed"] else (r["street"] or r["text"]).split()[0].lower() for r in rows}) > 1
    ):
        return False
    offices = re.search(r"(?im)^\W*(?:suite|unit|building|bldg)\b.*\boffice", text)
    whole = offices or any(r["amps"] for r in rows)  # what one building says about itself, suite by suite
    if len({r["suite"] for r in rows if r["suite"] and (r["sqft"] or r["space"]) and (r["amps"] or not whole)}) > 1:
        return False  # a flyer with several suites is a list of them. Its offices and its warehouse are one building
    if single:
        return True
    lines = [line for line in text.splitlines() if line.strip()]
    on = [line for line in lines if lead(line) and not alone(line)]
    said = {re.sub(r"\b(?:[nsew]|north|south|east|west)\b\.?\s*", "", lead(line).lower()) for line in on}
    if len({" ".join(street.split()[:2]) for street in said}) == len({suite(line) for line in on}) == 1:
        return True  # said twice, in the subject and in the text
    return len(on) < max(2, 0.3 * len(lines))


# ---------- what a row means for the building it is about ----------

WHOLE = 0.85  # a size this close to the roof's means the whole building
PARK = 1.5  # and one this many times as big means more buildings than this one. Up to that it can be an upper floor
# "Suite 200", "Ste B" and "Unit 4", but not "Units 1", "unit heaters" or "Building 2"
A_SUITE = re.compile(
    r"\b(?:suites?|ste\.?|unit)\s*#?\s*(?:\d{1,4}[A-Z]?|(?-i:[A-Z])(?:-?\d{1,4})?)"
    r"(?![\w'’]|[.,]\d|\s*(?:amps?|sf|sq|volts?|kva|mw|k|x|docks?|doors?|months?)\b)",
    re.I,
)
ONE_OF_SEVERAL = re.compile(r"\W*(?:bldgs?|buildings?|tower)\b", re.I)


def whose(roof: int, size: int | None, space: int | None, suite: bool, building: bool = False) -> str | None:
    """Whose amps a listing gives when they may not be this building's: those of one "suite", or of an "other" building
    or a whole park. `suite` is whether it speaks of one, and `building` whether it names one of several."""
    if size and size > PARK * roof or building and not size:
        return "other"
    if space:
        return None  # its amps and the building's are apart already
    return "suite" if suite or size and size < 5000 else None


def speaks_of_a_suite(text: str, street: str, streets: dict[str, list[str]], sized: bool) -> bool:
    """Whether a listing is about one suite at a `street`. The broker's own one behind another address doesn't count, and
    when the listing gives the size of a whole building, only one right beside its address does."""
    apart = lambda words: r"\s*".join(map(re.escape, " ".join(words).split()))
    for other in streets.keys() - {street}:
        text = re.sub(apart([other, *streets[other]]), " ", text)
    at = re.search(apart([street]), text)
    if sized and at:
        text = text[max(0, at.start() - 20) : at.end() + 60]
    return bool(A_SUITE.search(text) or at and re.search(apart([street]) + r"\W{0,3}#\s*\d{1,4}[A-Z]?\b", text))


SMALL = 50_000  # square feet. Under this nobody publishes what a building usually has


def terms(r: dict, row: dict, how: str) -> tuple[dict, list[str]]:
    """What to ask of a building's page so that it answers for this row, and what a reader should know about it.
    `share_of` is the building's amps when the row's own number is only a part of them, and `listed` its size in the list
    when that isn't the roof's."""
    roof, amps, notes = row["sqft"], r["amps"], []
    fit = {"amps": amps, "volts": r["volts"] if r["volts"] != service.VOLTS else None, "space": None, "main": None}
    whole, space, share_of = r["sqft"], r["space"], None
    if space and whole and whole > 3 * roof:
        whole = roof  # a park or a portfolio, named beside this building's own size
    size = whole or space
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
        if not amps and r.get("each"):  # "400 amps per suite", and this is one
            amps = fit["amps"] = r["each"]
            r = {**r, "own": True}
        fit["space"] = space
        part = round(amps * space / whole, -1) if amps else 0
        if amps and (alone or r["own"]):
            if part < 0.8 * amps:
                notes.append(
                    f"{amps:,.0f} amps was read as this space's own. If it is the whole building's, an even share is {part:,.0f}."
                )
        elif amps and (big or whole < WHOLE * roof):
            least = min(50, 50 * service.VOLTS / (r["volts"] or service.VOLTS))  # as much power at any voltage
            fit["amps"], share_of = float(max(least, part)), amps
        elif amps:
            fit.update(amps=None, main=amps)
    listed = whole if how != "town" and abs(whole - roof) > 0.03 * roof else None
    called = r.get("suite") or ""
    building = bool(ONE_OF_SEVERAL.match(called))
    suite = not building and bool(called or r["own"] or r.get("each"))
    its = whose(roof, size, fit["space"], suite, building) if how == "address" else "other"
    return {**fit, "share_of": share_of, "listed": listed, "whose": its}, notes


# What a client may read. Brokers write about an owner, or for themselves, right beside an address or a suite, and no list
# of words catches all of it. So a client reads what the map calls a building, and of a list only the parts of a building
# that can't be anything else, like "Suite 200" or "rear half"
KIND = r"(?:suites?|ste\.?s?|units?|bldgs?\.?|buildings?|spaces?|bays?|docks?|towers?|floors?|rooms?|no\.?)"
NO = rf"(?:(?:[A-Z]{{1,2}}-?)?\d{{1,4}}[A-Z]?|[A-Z])\b(?!,\d{{3}}|\s*k?\s*{listing.FEET})"
NOS = rf"{NO}(?:\s*(?:,|/|&|-|–|to\b|thru\b|through\b|and\b)\s*{NO}){{0,5}}"
FLOOR = r"(?:1st|2nd|3rd|[4-9]th|first|second|third|ground|top|upper|lower)\s+(?:floor|level)\b|mezzanine\b"
SIDE = (
    r"(?:(?:the|front|rear|back|north|south|east|west|upper|lower|middle|center|left|right)\s+)*"
    r"(?:front|rear|back|north|south|east|west|half|third|quarter|end|side|part|portion|section|wing)\b"
)
PART = rf"(?:(?:{KIND}\s*)?#?\s*{NOS}|{FLOOR}|{SIDE})"
ITS_PART = re.compile(
    rf"(?:{PART})(?:\s*[,/&-]?\s*(?:{KIND}\s*#?\s*{NOS}|{FLOOR}|{SIDE}))*"
    rf"(?=\s*(?:\Z|[,;:|()\t\n–—]|-\s|\.(?:\s|\Z)|\d[\d,.]*\s*k?\s*(?:{listing.FEET}|amps?\b)))",
    re.I,
)
A_PHONE = re.compile(r"\d+\s*[-–]\s*\d+\s*[-–]\s*\d+")


def for_client(typed: str, row: dict, how: str, its: str, known) -> str:
    """What to call a row's building in front of a client: what the map calls the one it was found to be, in the list's
    spelling when that is the same. One that isn't surely found keeps an address on a street that is `known` to exist, and
    goes by its town without that."""
    typed = re.split(r"\s*[,;:|(\t–—]|\s-\s", typed)[0].strip().rstrip(".")
    if how == "address":
        return typed if key(typed) == key(its) else its
    m = re.match(r"\d{1,6}[A-Z]?(?:-\d+)?\s+(.+)", typed, re.I)
    if m and known(m[1]):
        return typed
    if how != "town":
        return its
    return f"Building in {row['city']}, {row['state']}" if row["city"] else f"Building in {row['state']}"


def part_for_client(suite_of: str, cells: list[str] = (), street: str = "") -> str:
    """The same for the part of the building: "Rear half" of "Rear half, the owner will split". It has to stand on its own
    in the `cells` of the row, and a bare # right behind the `street`, since the next one is a phone or a lockbox."""
    bare = suite_of.removeprefix("Suite ")
    for cell in [*cells] or [suite_of]:
        cell = " ".join(cell.split())
        at = next((i for s in (suite_of, bare) if s and (i := cell.find(s)) >= 0), -1)
        m = ITS_PART.match(cell, at) if at >= 0 else None
        if not m or A_PHONE.match(cell, m.start()) or re.match(r"n/a\b", cell[m.start() :], re.I):
            continue
        part, before = re.sub(r"^the\s+", "", m[0].strip(" ,/&-"), flags=re.I), cell[: m.start()].rstrip(" ,.-")
        named = re.match(rf"{KIND}\s*#?\s*\w|{FLOOR}|{SIDE}", part, re.I)
        if before and not named and not (street and before.endswith(street.rstrip("."))):
            continue
        if any(len(a) != len(b) or int(a) >= int(b) for a, b in re.findall(r"(\d+)\s*[-–]\s*(\d+)", part)):
            continue
        if re.fullmatch(rf"(?:{NOS})", part, re.I):
            return f"{'Suite' if re.fullmatch(NO, part, re.I) else 'Suites'} {part}"
        return part[0].upper() + part[1:]
    return ""


def unplaced(r: dict, spot: dict | None) -> tuple[dict | None, str]:
    """A row that isn't on the map still gets an answer when it says how big it is and where."""
    said, amps = r["space"] or r["sqft"], r["amps"]
    if not spot:
        return None, "It isn't on the map, and the line doesn't name a town or a state in the lower 48."
    if not said:
        return None, "It isn't on the map, and the line doesn't say how big it is."
    if said < 5000 or (said < SMALL and not amps):
        return None, "Pop Rocks only knows buildings of 50,000 square feet or more. Add its amps to get an answer."
    named = re.split(r",|\s[-–|]\s", r["text"])[0][:60]
    blank = {"id": 0, "use": "", "name": "", "zip": "", "height": None, "street": ""}
    return {**blank, **spot, "sqft": max(said, r["sqft"] or 0), "address": r["street"] or named}, "town"


# ---------- spreadsheets ----------

SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
LOOK = 100  # rows that show whether a sheet has the list in it
LONGEST = 1_000_000  # characters in one list, a few seconds of reading
TOO_LONG = f"That list is too long for Pop Rocks. Copy the rows you want, up to {MOST} of them, and paste those."


class Unread(ValueError):
    """A file nobody could read, in words for the person who opened it."""


def from_sheet(file: bytes) -> dict:
    """The sheet of an Excel workbook that has a list of buildings in it, as text with a tab between cells: the first one
    in plain sight with a column of addresses, or else the first with anything in it. A workbook is a zip of XML."""
    try:
        with zipfile.ZipFile(io.BytesIO(file)) as z:
            if sum(i.file_size for i in z.infolist()) > 80_000_000:
                raise Unread(TOO_LONG)
            names, best = z.namelist(), None
            read_xml = lambda name: ElementTree.fromstring(z.read(name))
            words = lambda e: "".join(t.text or "" for t in e.iter(f"{SHEET}t"))
            shared = [words(e) for e in read_xml("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in names else []
            sheets, dates = _sheets(names, read_xml), _dates(names, read_xml)
            for title, name in sheets:
                with z.open(name) as sheet:
                    rows = _rows(sheet, shared, words, dates)
                listed = tables(_text(rows[:LOOK]))
                if rows and (listed or not best):
                    best = {"text": _text(rows), "sheet": title if len(sheets) > 1 else ""}
                if listed:
                    break
    except Unread:
        raise
    except Exception:  # there is no end to what can be wrong inside someone's file
        raise Unread("That file couldn't be opened as a spreadsheet. Copy the rows and paste them instead.")
    if not best:
        raise Unread("That workbook has no rows in it.")
    if len(best["text"]) > LONGEST:
        raise Unread(TOO_LONG)
    return best


def _text(rows: list[list[str]]) -> str:
    out = io.StringIO()
    csv.writer(out, delimiter="\t", lineterminator="\n").writerows(rows)
    return out.getvalue()


def _rows(sheet, shared: list[str], words, dates: set[int]) -> list[list[str]]:
    """The cells of a sheet, down to where it gets too long to use anyway. A run of empty rows counts as one. It is read
    a row at a time and each one is let go, since a small file can hold millions of empty cells."""
    rows, long = [], 0
    for _, r in ElementTree.iterparse(sheet):
        if r.tag != f"{SHEET}row":
            continue
        cells = _row(r, shared, words, dates)
        r.clear()
        if any(cells):
            rows.append(cells)
            long += len(cells) + sum(map(len, cells))
        elif rows and rows[-1]:
            rows.append([])
        if long > LONGEST:
            break
    return rows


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


DATES = {14, 15, 16, 17, 22, *range(27, 37), *range(50, 59)}  # the ones every workbook has, by number


def _dates(names: list[str], read_xml) -> set[int]:
    """The styles that show a number as a date. Excel keeps January 1, 2027 as 46388, which looks like a size."""
    if "xl/styles.xml" not in names:
        return set()
    styles = read_xml("xl/styles.xml")
    plain = lambda code: re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", code)
    own = {
        f.get("numFmtId")
        for f in styles.iter(f"{SHEET}numFmt")
        if re.search("[yd]", plain(f.get("formatCode", "")), re.I)
    }
    used = [x.get("numFmtId", "0") for part in styles.iter(f"{SHEET}cellXfs") for x in part]
    return {i for i, n in enumerate(used) if n in own or n in map(str, DATES)}


def _written(days: str) -> str:
    day = date(1899, 12, 30) + timedelta(days=int(float(days)))
    return f"{day.month}/{day.day}/{day.year}"


def _row(row, shared: list[str], words, dates: set[int]) -> list[str]:
    out = []
    for c in row.iter(f"{SHEET}c"):
        at = 0
        for letter in re.match(r"[A-Z]*", c.get("r") or "")[0]:
            at = at * 26 + ord(letter) - 64
        if max(at, len(out) + 1) > CELLS:
            break
        out += [""] * (max(at, 1) - 1 - len(out))
        v = c.find(f"{SHEET}v")
        if c.get("t") == "inlineStr":
            value = words(c)
        elif v is None or v.text is None:
            value = ""
        elif c.get("t") == "s":
            value = shared[int(v.text)]
        elif int(c.get("s") or 0) in dates and re.fullmatch(r"[1-9]\d{0,5}(?:\.\d+)?", v.text):
            value = _written(v.text)
        else:
            value = re.sub(r"\.0+$", "", v.text)
        out.append(" ".join(value.split()))
    return out
