"""Reads a pasted listing for the two things the answer turns on: which building it is, and what power it says it has.
Only plain rules. What the listing doesn't say stays empty, and the words the power came from are handed back."""

import re
from datetime import date

from poprocks import service

N = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
SERVICES = (
    r"(?:(?<![A-Za-z])(?<![A-Za-z]-)\(?(\d{1,2}|one|two|three|four|five|six|dual|twin)\)?\s*"
    r"(?:(?:services?|feeds?|mains?)\s*)?(?:(?:x|×|@|at|of)\s*)?(?:[-–]\s*)?)?"
)
# "(2)" and "2 x" always count services. A bare 2 could be doors or a zone, so it has to come first or before "services"
MARKED = re.compile(r"(?<=\()\d{1,2}\)|\d{1,2}\s*(?:services?|feeds?|mains?|x|×|@|at|of)", re.I)
FIRST = re.compile(r"(?:(?:^|[\n,;|(])[^\w\n]*|\b(?:power|electric\w*|services?)\W*)$", re.I)
MANY = re.compile(r"[^.,;\n]{0,25}?\b(?:services|feeds|mains|panels|transformers)\b", re.I)
# "4k amps" counts. "65kA" is a fuse's rating, not a service
AMPS = re.compile(
    rf"(?<![\d.,]){SERVICES}(?<![\d.,]){N}(?:\s*(k)\s*(?=amp))?\s*(?:\+\s*)?(?:-\s*)?(?:amperes?|amps?|a)\b", re.I
)
# "Amps: 4,000" and "Power: 4,000", with no unit after it. "Power: 480" is volts
AMPS_FIRST = re.compile(
    r"(?<![\w/])(?:(?:amps?|amperes?|amperage)(?:\s*/\s*volts?)?"
    r"|(?:power|electric(?:al|ity)?(?:\s+service)?)"
    r"(?=\s*[:=]\s*[\d,]+\s*(?:[,;|\n]|[-–]\s|$))(?!\W*(?:208|240|277|480)\b))"
    rf"\s*[:=]\s*{SERVICES}(?<![\d.,]){N}(?:\s*(k)\b)?"
    r"(?![\d,.]*\d|[ \t]*(?:\+[ \t]*)?(?:-[ \t]*)?(?:k|a|amps?|amperes?|k?v|volts?|kva|mva|mw|kw|phase|ph)\b(?![ \t]*:))",
    re.I,
)
KVA = re.compile(rf"(?<![\d.,]){SERVICES}(?<![\d.,]){N}\s*(?:-\s*)?(kva|mva)\b", re.I)
MW = re.compile(rf"(?<![\d.,]){N}\s*(?:-\s*)?(mw|mega\s?watts?|kw|kilo\s?watts?)\b(?!\s*-?h)", re.I)
VOLTS = re.compile(
    rf"(?<![\d.,]){N}(?:\s*(?:v(?:olts?)?\s*)?(?:/|&|and|y/?|-)\s*{N})?\s*(?:-\s*)?(kv|volts?|v)\b"
    r"(?!\s+(?:120|208|240|277|347|480|600)\b(?!\s*-?a))",  # in "Amps 2,000 Volts 480" the word is about what follows it
    re.I,
)
VOLTS_FIRST = re.compile(rf"\bvolt(?:s|age)\s*[:=]\s*{N}(?:\s*[/&-]\s*{N})?(?![\d,.]*\d|[ \t]*k)", re.I)
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "dual": 2, "twin": 2}
# Power that isn't there yet, or isn't the building's service
NOT_YET = re.compile(
    r"\b(can\W+(?:go|be)|could\W+(?:go|be)|(?:to|will|being|is)\W+(?:be\W+)?upgraded|expand\w*|upgrad(?!ed)\w*|increas\w*"
    r"|(?<!-)up|back-?up(?![^:\d]*,\s)|potential|planned|future|proposed|additional"
    r"|(?:can|could|will|would|to|may|might|able\W+to)\W+(?:deliver|bring|provide|supply|add|install|get)"
    r"|(?:room|space|capacity)\W+for)\W+(?:\w+\W+){0,4}$",
    re.I,
)
NOT_YET_EITHER = re.compile(r"^\W*(?:service\W+)?(?:proposed|planned|future|potential)\b", re.I)
LATER = re.compile(
    r"[ \t]*(?:(?:electric\w*|service|power|upgrade|feed|of|more)[ \t]+){0,3}(?:(?:is|are|now)[ \t]+)?(?:possible\b|coming\b|pending\b"
    r"|on (?:the|its) way\b|underway\b|in progress\b|to come\b|under construction\b|being installed\b|available (?:from|through|via)\b"
    r"|(?:to|can|could|will|would)(?: be)? (?:deliver|bring|brought|provide|add|install|supplied)"
    r"|(?:[a-z]+[ \t]+){0,4}?(?:in|within)[ \t]+\d+(?:[ \t]*(?:-|–|to)[ \t]*\d+)?[ \t]+(?:month|year|week|day)s?\b)",
    re.I,
)
# "4,000 amps by 2028" and "4,000 amps in Q3 2027", when that year is still to come
BY_YEAR = re.compile(
    r"[ \t]*(?:(?!leas|avail)[a-z]+[ \t]+){0,5}?(?:by|in|for|from|starting|coming|est\w*)[ \t]+(?:(?!leas)[a-z]+\.?[ \t]+|q[1-4][ \t]+){0,2}(20\d\d)\b",
    re.I,
)
# "2,000 amps existing; 4,000 amps available": beside power that is there today, the other can still be ordered
TODAY = re.compile(
    r"[ \t]*(?:service[ \t]+)?(?:(?:is|are)[ \t]+)?(?:existing|in place|today|now|currently|at present)\b", re.I
)
TODAY_TOO = re.compile(r"\b(?:existing|current(?:ly)?|today)\W+(?:\w+\W+){0,2}$", re.I)
ON_OFFER = re.compile(r"[ \t]*(?:service[ \t]+)?(?:(?:is|are)[ \t]+)?available\b", re.I)
TWICE = re.compile(r"\s*(?:x|×)\s*(\d)\b(?![\d,.]*\s*(?:amp|a\b|v|phase))", re.I)  # "2,000A x 2"
COULD_BE = re.compile(
    r"^(?:(?!with|and|, \d[\d,]* ?a)[^.;]){0,30}?(?<!,)\s(?:upgrade|expansion)\s(?:potential|possible|available)", re.I
)
NOT_IT = re.compile(r"solar|batter|generator|(?<!\bled )(?<!\bt[58] )lighting|charg|surplus|spare", re.I)
# but not one the listing only names next: "2,000 amps with backup generator", "LED lighting | 2,000 amps"
NEXT = (
    r"\s[|/•–]\s|\.\s|\s(?:with|w/|and|plus)\s|[&+]"
    r"|(?:\(\s*|\s[-–]\s+)(?=back-?up\s+gen|generator\s+(?:on\b|back)|(?:with|w/|plus|and)\s)"
)
APART, ONLY_AFTER = re.compile(NEXT, re.I), re.compile(NEXT.replace("with|w/|", ""), re.I)
# A part of the building's gear, not its whole service
GEAR = re.compile(r"^(?:\s*units?\b|[^.;,\n]{0,25}?(?:panel|switch ?gear|breaker|buss?\b))", re.I)

# A line out of a PDF that ends in "1,200", with "amps" on the next one
WRAPPED = re.compile(r"\d[ \t]*\n[ \t]*(?-i:amps?)$", re.I)
JOINED = re.compile(r"[^.;,\n]{0,25}(?:\+|&|\bplus\b)\s*", re.I)

WAY = r"(?:street|st|avenue|ave|av|road|rd|drive|dr|boulevard|blvd|lane|ln|way|court|ct|circle|cir|parkway|pkwy|highway|hwy|place|pl|trail|trl|terrace|ter|pike|loop|expressway|expy|freeway|fwy|route|rte|run|row|crossing|xing|square|sq)"
SIDE = r"(?:north|south|east|west|[nsew])"
HOUSE = (
    r"(?:(?:[NSEW]\d{1,3})?[NSEW])?\d{1,6}(?:-\d+)?(?:\s+[13]/[24]\b)?"  # Wisconsin's "N92W14612", Austin's "16300 1/2"
    # and not the end of "100,000 SF" or "9:00 AM", or the 3 of "Building 3" and "Option 3 - " with the real one after it
    r"(?!\s*(?:amps?|volts?|kva|[ap]\.?m|s\.?f|sq\.?\s*f(?:ee)?t|square\s+f(?:ee|oo)t)\b|[ \t]*\n\s*\d|\s+[-–—]\s+\d)"
)
# "4100-A Industrial Pkwy" is an address, and "2000A SERVICE ON MAIN ST" isn't
LETTERED = (
    rf"(?<![,.])[1-9]\d{{0,5}}-?[A-HR]\s+(?:{SIDE}\s+)?"
    r"(?:(?!(?:service|panel|power|phase|heavy|switch|electric|volt)|(?:on|at|near|with|and|is|from)\b)"
    rf"(?:(?-i:[A-Z])|\d+(?:st|nd|rd|th)\b)[\w.'’-]*\s+){{1,4}}?{WAY}\b\.?"
)
NAME = r"(?:[A-Za-z0-9.'’&-]+\s+)"
# "FM 2148", "CR 124A", "State Hwy 48", "US 31" and "County Road H"
ROUTE = (
    r"(?:old\s+)?(?:(?:(?:u\.?s\.?|state|county|co\.?|cty\.?|texas)\s+)?(?:hwy|highway|road|rd|route|rte)\.?"
    r"|fm|rm|cr|sh|sr|us|farm\s+to\s+market)\s+(?:(?:hwy|highway|road|rd)\s+)?\d{1,4}[A-Z]?\b"
    r"|(?:county|co\.?|cty\.?)\s+(?:road|rd|hwy|highway)\.?\s+[A-Z]{1,2}\b"
)
# What can follow it: "Highway 60", "Main St N", "Highway 79 Bypass South". A side in full letters has to end the address,
# since "100 Main Street North Las Vegas" is in North Las Vegas
TAIL = (
    r"(?:\s+(?:\d{1,4}[A-Z]?|[NSEW]{1,2})\b(?![.,]\d|\s*\+?-?\s*(?:sf|sq|amps?|k|x|volts?|acres?|kva|mw)\b)){0,2}"
    r"(?:\s+(?:extension|ext|bypass|business)\b)?"
    r"(?:\s+(?:(?:north|south)(?:east|west)?|east|west)\b(?=\s*(?:[,;|\t\n(–-]|\Z)))?"
)
STREET = re.compile(
    rf"(?<![\w-])(\d{{1,6}}\s+{SIDE}\s+\d{{2,5}}\s+{SIDE}\b"  # Utah's "8080 West 1400 N"
    rf"|{HOUSE}\s+(?:{SIDE}\s+)?(?:{ROUTE}|(?:avenue|ave|road|rd|highway|hwy)\s+[A-Z]\b(?![’']))(?:\s+(?:road|rd)\b)?{TAIL}"
    rf"|{HOUSE}\s+(?:{SIDE}\s+)?{WAY}\b\.?\s+(?:[A-Za-z.'’-]+\s+){{1,4}}?{WAY}\b\.?{TAIL}"  # Dr King, St Louis
    rf"|{HOUSE}\s+(?:avenue|ave)\s+(?:of\s+)?(?:the\s+)?[A-Za-z]{{3,}}"  # "Avenue of Industries"
    rf"|{LETTERED}"
    # and a name can end in a way of its own: "16725 West Park Circle Drive"
    rf"|{HOUSE}\s+{NAME}{{0,5}}?{WAY}\b\.?(?:\s+(?!(?:ct|st)\b(?!\s*(?:[,;|\t\n–-]|\Z))){WAY}\b\.?){{0,2}}{TAIL})",
    re.I,
)
LETTERED = re.compile(LETTERED, re.I)
FEET = r"(?:sq\.?\s*f(?:ee)?t|r?\.?s\.?\s?f|square\s+f(?:ee|oo)t(?:age)?|ft\s?[2²])"
METERS = r"(?:sq\.?\s*m(?:t?rs?|et(?:er|re)s?)?|s\.?m|m\s?[2²]|square\s+met(?:er|re)s?)"
IN_FEET, IN_METERS = (re.compile(rf"(?<![A-Za-z]){unit}\b", re.I) for unit in (FEET, METERS))
SQFT_IN_SQM = 10.7639
SIZE = re.compile(
    rf"(?<![\d.,])(?P<n>{N})\s*(?:(?P<k>k|m|million)\s*)?(?:\+(?!/)\s*)?(?:rentable\s+)?(?:\+/-\s*|±\s*)?"
    rf"(?:{FEET}|(?P<m>{METERS}))\b",
    re.I,
)
# "SF: 200,000" and "Size: 50,000 - 200,000", with no unit after it
SIZE_FIRST = re.compile(
    rf"\b(?:{FEET}|(?P<m>{METERS})|size|rba|gla)\b\.?\)?\s*[:=]\s*(?:\d{{1,3}},\d{{3}}\s*(?:[-–]|to\b)\s*(?=\d{{1,3}},\d))?"
    r"(?P<n>\d{1,3}(?:,\d{3})+|\d{4,7}|\d+(?:\.\d+)?(?=\s*k\b))"
    rf"(?:[ \t]*(?P<k>k\b))?(?![\d,.]*\d|[ \t]*(?:[-–]|to\b)[ \t]*\d{{1,3}},\d|[ \t]*(?:{FEET}|{METERS}|acres?|ac|k|m|million)\b)",
    re.I,
)
# ---------- which sizes are the building's ----------

LAND = r"(?:land|lots?|site|yard|parcel)\b"
LOTS = rf"{LAND}(?:[ \t]+(?:size|area))*"
# "Lot size: 543,000 SF", "543,000 SF of land" and "a 543,000 SF" with its "lot" on the next line
LAND_BEFORE = re.compile(
    rf"\b{LAND}(?:[ \t]+(?:size|area|of|is))*[^\w\n]{{0,3}}(?<!,)(?<!,\s)\Z|\b{LAND}\s+(?:(?:size|area)\s+)?of\s+\Z",
    re.I,
)
LAND_AFTER = re.compile(
    rf"(?:[ \t]*\(?|\s*of\s+)(?:(?:\w+ed|gravel|excess|truck|trailer)\s+){{0,2}}(?:{LAND}|parking\b)"
    rf"|[ \t]*\n[ \t]*(?-i:land|lots?|site|yard|parcel)\b(?![ \t]*(?:size|area)?[ \t]*[:=\d])",
    re.I,
)
# "4.36 acres (190,000 SF)" and "190,000 SF / 4.36 AC" say the land twice
ACRE = 43_560
ACRES = r"(\d+(?:\.\d+)?)[ \t]*(?:acres?|ac)\b\.?"
ACRES_BEFORE = re.compile(rf"{ACRES}[ \t]*[^\w\s]?[ \t]*(?:(?:or|approx\w*|about)\.?[ \t]+)?[±+/~-]*\Z", re.I)
ACRES_AFTER = re.compile(rf"[ \t]*[^\w\s]?[ \t]*(?:(?:or|approx\w*|about)\.?[ \t]+)?[±+/~-]*{ACRES}", re.I)
# In a flyer the words for a size are often on a line of their own, over it or under it: "Lot Size", then "543,000 SF"
JUST_BEFORE = re.compile(r"(?:^|\n)[^\w\n]*(?:(?:approx\w*|about|total)\W+)?\Z", re.I)
JUST_AFTER = re.compile(r"[^\w\n]*(?=\n|\Z)")
LABEL = (
    r"(?:[a-z./]+[ \t]+){0,3}?(?:size|area|building|warehouse|space|available|feet|footage|sq\.?[ \t]*ft|s\.?f|rba|gla)"
    rf"|(?:[a-z.]+[ \t]+){{0,2}}{LAND}"
)
LABEL_OVER = re.compile(rf"(?:^|\n)[^\w\n]*({LABEL})[^\w\n]*\n\W*(?:(?:approx\w*|about|total)\W+)?\Z", re.I)
LABEL_UNDER = re.compile(rf"[^\w\n]*\n\W*({LABEL})[^\w\n]*(?=\n|\Z)", re.I)
LAST_WORD = re.compile(rf"[ \t]*\n\W*{LAND}[^\w\n]*(?=\n|\Z)", re.I)
SIZED = re.compile(r"(?:size|area|building|warehouse|s\.?f|feet|footage)\Z", re.I)
# "Parking area: 210,000 SF" and "130,000 SF of paved outside storage"
OUTSIDE = r"(?:(?:paved|fenced|secured?|gravel|concrete|lit)[ \t]+){0,2}(?:outdoor|outside|exterior)[ \t]+(?:storage|space|area|yard)"
OUTSIDE_BEFORE = re.compile(rf"\b(?:parking[ \t]+(?:area|lot|field)|{OUTSIDE})[ \t]*[:=–-][ \t]*\Z", re.I)
OUTSIDE_AFTER = re.compile(rf"[ \t]*(?:of[ \t]+)?{OUTSIDE}\b", re.I)
# "Proposed building: 150,000 SF" beside one that stands
PLANNED = re.compile(
    r"\b(?:(?:proposed|planned|future)[ \t]+(?:building|warehouse|addition|expansion|phase|size)|expansion[ \t]+area)"
    r"(?:[ \t]+(?:of|size))?[ \t]*[:=–-]?[ \t]*(?:up[ \t]+to[ \t]+)?\Z",
    re.I,
)
A_LOT = re.compile(rf"(?:(?:total|approx\w*|gross|net|overall)\.?[ \t]+){{0,2}}{LOTS}", re.I)
# "Can expand to 400,000 SF" is a building that isn't there yet. "Expanded to 400,000 SF in 2019" is
NOT_BUILT = re.compile(
    r"\b(?:expandable|(?:can|could|may|will|to)[ \t]+(?:be[ \t]+)?expand(?:ed)?|for[ \t]+expansion"
    r"|expansion[ \t]+(?:potential|possible|option|up))[ \t]+(?:[a-z]+[ \t]+){0,2}?(?:to|by|of|additional|another)[ \t]+[±+/~-]*\Z",
    re.I,
)
# "Part of a three building, 1,200,000 SF park"
PART_OF = re.compile(r"\b(?:part[ \t]+of|(?:with)?in)[ \t]+(?:an?|the)[ \t]+(?:[\w-]+,?[ \t]+){0,3}[±+/~-]*\Z", re.I)
A_PARK = re.compile(r"\+?[ \t]*(?:[a-z-]+[ \t]+){0,2}(?:park|campus|portfolio|development)\b", re.I)
# "Office: 8,500 SF" and "5,000 SF of office" are a part of a warehouse. "200,000 SF office/warehouse" isn't
OFFICE, SMALL = r"(?:offices?|mezz(?:anine)?)\b", 20_000
OFFICE_BEFORE = re.compile(
    rf"(?:^|[\n,;|(.•–—-])[ \t]*{OFFICE}(?:[ \t]+(?:size|area|space))?[ \t]*[:=–-]?[ \t]*\Z", re.I
)
OFFICE_AFTER = re.compile(
    rf"[ \t]*(?:\(|of[ \t]+)?{OFFICE}(?:[ \t]+space)?[ \t]*(?=$|[\n,.;|)]|and[ \t]+(?:an?\b|\d)|[+&][ \t]*\d)", re.I
)
A_BUILDING = re.compile(r"[ \t]*(?:building|bldg|warehouse|facility)\b", re.I)


def number(s: str) -> float:
    return min(float(s.replace(",", "")), 1e12)  # someone's row of nines is still a number


def labeled(text: str, m: re.Match, told: int, under: bool) -> tuple[str, int]:
    """The words for a size alone on its line, and where they end. "100,000 SF" can stand over "Building Size" or under
    it, and `under` is whether an earlier one stood over its words. `told` is how far the text was used up."""
    if not JUST_BEFORE.search(text[told : m.start()]) or not JUST_AFTER.match(text, m.end()):
        cut = LAST_WORD.match(text, m.end())  # "119,800 SF ON 359,400 SF" with its "LOT" on the next line
        return cut[0] if cut else "", m.end()
    over, below = LABEL_OVER.search(text[told : m.start()]), LABEL_UNDER.match(text, m.end())
    if over and not (below and re.fullmatch(LAND, over[1], re.I) and SIZED.search(below[1])):
        return over[1] if A_LOT.fullmatch(over[1]) else "", m.end()
    if below:
        # A lot is bigger than its building, so in "100,000 SF", "Lot Size", "217,800 SF" the words are about the last one
        more = SIZE.match(text, below.end() + len(re.match(r"\W*", text[below.end() :])[0]))
        next_one = more and JUST_AFTER.match(text, more.end()) and not LABEL_UNDER.match(text, more.end())
        if not next_one or number(more["n"]) < number(m["n"]):
            lot = A_LOT.fullmatch(below[1]) or under and re.search(rf"{LAND}\Z", below[1], re.I)
            named = lot or SIZED.search(below[1])
            return (below[1] if lot else ""), (below.end() if named else m.end())
    return "", m.end()


def sizes(text: str) -> list[tuple[int, re.Match]]:
    """Every size in square feet, with where it stands: "200,000 SF", "200k s.f." and "Size: 200,000". Land isn't a
    building's size, a small office only is when no other size is told, and square meters count when no feet are given."""
    many = {"k": 1e3, "m": 1e6, "million": 1e6}
    feet, meters, offices, planned, told, under = [], [], [], [], 0, False
    found = sorted([*SIZE.finditer(text), *SIZE_FIRST.finditer(text)], key=re.Match.start)
    for m in found:
        start = max(0, m.start() - 30)
        land = LAND_BEFORE.search(text, max(told, start), m.start()) and not A_BUILDING.match(text, m.end())
        land = land or OUTSIDE_BEFORE.search(text, start, m.start())
        after = LAND_AFTER.match(text, m.end()) or OUTSIDE_AFTER.match(text, m.end())
        lot, end = labeled(text, m, told, under)
        under = under or end > m.end()
        told = after.end() if after else end  # "of land" is about one size, not the next one too
        n = number(m["n"]) * many.get((m["k"] or "").lower(), 1) * (SQFT_IN_SQM if m["m"] else 1)
        acres = ACRES_BEFORE.search(text, start, m.start()) or ACRES_AFTER.match(text, m.end())
        acres = acres and abs(float(acres[1]) * ACRE / n - 1) < 0.04
        park = PART_OF.search(text, max(0, m.start() - 60), m.start()) and A_PARK.match(text, m.end())
        if land or after or lot or acres or park or NOT_BUILT.search(text, max(0, m.start() - 60), m.start()):
            continue
        if PLANNED.search(text, max(0, m.start() - 50), m.start()):
            planned.append((round(n), m))
            continue
        # In "1200 Commerce Dr - Office - 18,000 SF" it is what kind of building this is
        kind = re.search(rf"\S +[–—-] +{OFFICE} +[–—-] +\Z", text[start : m.start()], re.I)
        if n < SMALL and not kind and OFFICE_BEFORE.search(text, start, m.start()):
            continue
        office = n < SMALL and OFFICE_AFTER.match(text, m.end())
        (offices if office else meters if m["m"] else feet).append((round(n), m))
    return feet or meters or planned or (offices if len(found) == 1 else [])


def times(m: re.Match) -> int:
    """How many services it counts: 2 for "(2) 2,000 amp" and "dual 2,000A", and 0 for "Doors: 24 - 400 amps"."""
    if not m[1] or not m[1].isdigit():
        return WORDS.get((m[1] or "").lower(), 0)
    text, start = m.string, m.start(1)
    own = FIRST.search(text, max(0, start - 30), start) or MANY.match(text, m.end())
    bare = len(m[1]) == 1 and own and not re.search(r"[\n)]", text[start : m.start(2)])
    return int(m[1]) if bare or MARKED.match(text, start) else 0


def amps_in(text: str) -> list[re.Match]:
    """Every number of amps, "400 amps" or "Amps: 400", in the order they come."""
    first = [*AMPS_FIRST.finditer(text)]
    named = {m.start() for m in first}  # the word in "248,738 - Amps: 400" is about what follows it
    last = [
        m for m in AMPS.finditer(text) if named.isdisjoint(range(*m.span())) and not LETTERED.match(text, m.start(2))
    ]
    return sorted(first + last, key=re.Match.start)


def volts(text: str) -> list[float]:
    out = [number(v) for pair in VOLTS_FIRST.findall(text) for v in pair if v]
    for a, b, unit in VOLTS.findall(text):
        out += [number(v) * (1000 if unit.lower() == "kv" else 1) for v in (a, b) if v]
    return [v for v in out if 120 <= v <= 35_000]


def power(text: str) -> dict:
    """The service in amps and volts. Megawatts and transformer sizes are turned into the amps that carry them."""

    def real(m) -> bool:
        # Only the words in the same part of the sentence speak about it
        before = re.split(r"[;\n]", text[max(0, m.start() - 60) : m.start()])[-1]
        after = re.split(r"[;\n]", text[m.end() : m.end() + 60])[0]
        said = ONLY_AFTER.split(re.split(r",(?!\d)", before)[-1])[-1], APART.split(re.split(r",(?!\d)", after)[0])[0]
        close = said[0][-25:] + m[0] + said[1][:25]
        unbuilt = NOT_YET.search(before) or NOT_YET_EITHER.search(after) or COULD_BE.search(after) or LATER.match(after)
        year = BY_YEAR.match(after)
        offered = now and ON_OFFER.match(after)
        return not (unbuilt or year and int(year[1]) > date.today().year or offered or NOT_IT.search(close))

    now = any(TODAY.match(text, m.end()) or TODAY_TOO.search(text, 0, m.start()) for m in amps_in(text))
    told = volts(text)
    low = [v for v in told if v <= 600]
    v = max(low) if low else service.VOLTS

    def amps(whole: bool) -> list:
        out = []
        for m in filter(real, amps_in(text)):
            after = text[m.end() :]
            # "Suite 200 a great spot" is not a service
            word = m.re is AMPS and (
                m[0][-2:] == " a"
                and not after.startswith("/")
                or "\n" in text[m.start(2) : m.end()]
                and not WRAPPED.search(m[0])
            )
            part = GEAR.search(after) or text[: m.start()].endswith("each with ")
            each = number(m[2]) * (1000 if m[3] else 1)
            if each < 100 or word or (whole and part):  # the small ones are outlets and breakers
                continue
            many = int(x[1]) if (x := TWICE.match(after)) else times(m) or 1
            out.append((many * each, v if low else max(told, default=service.VOLTS), m))
        return out

    def megawatts() -> list:
        mw = lambda m: number(m[1]) / (1 if m[2].lower().startswith("m") else 1000)
        return [(service.amps_for(mw(m), v), v, m) for m in filter(real, MW.finditer(text))]

    def transformers() -> list:
        mva = lambda m: (times(m) or 1) * number(m[2]) / (1 if m[3].lower() == "mva" else 1000)
        # A transformer carries its rating all day
        return [(service.amps_for(0.9 * mva(m), v), v, m) for m in filter(real, KVA.finditer(text))]

    # What the listing says of the service itself comes first, and a panel or switchgear only when it says nothing else
    for look in (lambda: amps(True), megawatts, transformers, lambda: amps(False)):
        found = [f for f in look() if 100 <= f[0] <= 400_000]
        if found:
            break
    if not found:
        return {"amps": None, "volts": None, "quote": ""}
    # "1x 1,800 amp ... 1x 4,000 amp" are two services that add up
    counted = [f[0] for f in found if f[2].re is not MW and times(f[2])]
    # and so are "2,000A + 2,600A"
    runs = [[found[0]]]
    for a, b in zip(found, found[1:]):
        joined = JOINED.fullmatch(text[a[2].end() : b[2].start()]) if a[2].end() <= b[2].start() else None
        runs[-1].append(b) if joined else runs.append([b])
    together = max(sum(f[0] for f in run) for run in runs)
    most, at, m = max(found, key=lambda f: f[0])
    line = text[text.rfind("\n", 0, m.start()) + 1 :].split("\n")[0]
    start = text.find(" ", m.start() - 40, m.start()) + 1 if m.start() > 40 else 0
    return {
        "amps": float(round(max(most, sum(counted), together), -1)),
        "volts": at,
        "quote": " ".join((line if len(line) <= 90 else text[start : m.end() + 40]).split()),
    }


OPEN = re.compile(r"(?:avail\w*|vacan\w*|suite|unit)\W+(?:\w+\W+){0,2}$", re.I)
OPEN_AFTER = re.compile(r"\W*(?:is |are )?(?:avail|vacan|suite|unit|for lease|space)", re.I)
# "100,000 SF of 581,500 SF", "150,000 / 632,234 SF" and "150,000 SF sublease in 632,234 SF warehouse"
OUT_OF = re.compile(
    rf"(?<![\d.,])(\d{{1,3}},\d{{3}}(?:,\d{{3}})*)[ \t]*(?:{FEET}[ \t]*)?(?:/|(?:out[ \t]+)?of\b|(?:for[ \t]+)?(?:sub)?lease[ \t]+(?:with)?in\b)"
    rf"[ \t]*(?:(?:an?|the)[ \t]+)?(\d{{1,3}},\d{{3}}(?:,\d{{3}})*)[ \t]*{FEET}\b",
    re.I,
)


def space(text: str, found: list[tuple[int, re.Match]]) -> int | None:
    """The part of a building that is for lease, when a text says how big both are."""
    most = max((s for s, _ in found), default=0)
    part = [s for s, m in found if s < most and (OPEN.search(text[: m.start()]) or OPEN_AFTER.match(text, m.end()))]
    part += [round(number(m[1])) for m in OUT_OF.finditer(text) if 5000 <= number(m[1]) < number(m[2]) == most]
    return max(part, default=None)


# "Address: 1441 Wolf Creek Pass", for a street no rule knows
ADDRESS = re.compile(
    r"(?:^|\n)\W*(?:(?:property|street|site|building)\s+)?address\s*[:=]\s*(\d{1,6}\s+[A-Za-z][^,\n]{2,45})", re.I
)
FIELD = re.compile(r"\b(?:city|town|state|zip(?: ?code)?)\s*[:=]\s*", re.I)


def read(text: str) -> dict:
    """`streets` are the addresses in it, and `after` is what follows each one, where the town usually is."""
    text, streets = re.sub(r"[^\S\n]{9,}", " " * 8, text), {}
    found = sizes(text)
    for m in [*STREET.finditer(text)] or ADDRESS.finditer(text):
        after = FIELD.sub("", text[m.end() : m.end() + 100])[:70]
        streets.setdefault(" ".join(m[1].split()).rstrip("."), after.split()[:7])
    return {
        **power(text),
        "sqft": max((s for s, _ in found), default=None),
        "space": space(text, found),
        "streets": list(streets)[:8],
        "after": list(streets.values())[:8],
    }
