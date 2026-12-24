"""Reads a pasted listing for the two things the answer turns on: which building it is, and what power it says it has.
Only plain rules. What the listing doesn't say stays empty, and the words the power came from are handed back."""

import re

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
    rf"(?<![\d.,]){SERVICES}(?<![\d.,]){N}(?:\s*(k)\s*(?=amp))?\s*\+?\s*-?\s*(?:amperes?|amps?|a)\b", re.I
)
# "Amps: 4,000" and "Power: 4,000", with no unit after it. "Power: 480" is volts
AMPS_FIRST = re.compile(
    r"(?<![\w/])(?:(?:amps?|amperes?|amperage)(?:\s*/\s*volts?)?"
    r"|(?:power|electric(?:al|ity)?(?:\s+service)?)"
    r"(?=\s*[:=]\s*[\d,]+\s*(?:[,;|\n]|[-–]\s|$))(?!\W*(?:208|240|277|480)\b))"
    rf"\s*[:=]\s*{SERVICES}(?<![\d.,]){N}(?:\s*(k)\b)?"
    r"(?![\d,.]*\d|[ \t]*\+?[ \t]*-?[ \t]*(?:k|a|amps?|amperes?|k?v|volts?|kva|mva|mw|kw|phase|ph)\b)",
    re.I,
)
KVA = re.compile(rf"(?<![\d.,]){SERVICES}(?<![\d.,]){N}\s*-?\s*(kva|mva)\b", re.I)
MW = re.compile(rf"(?<![\d.,]){N}\s*-?\s*(mw|mega\s?watts?|kw|kilo\s?watts?)\b(?!\s*-?h)", re.I)
VOLTS = re.compile(rf"(?<![\d.,]){N}(?:\s*v?(?:olts?)?\s*(?:/|&|and|y/?|-)\s*{N})?\s*-?\s*(kv|volts?|v)\b", re.I)
VOLTS_FIRST = re.compile(rf"\bvolt(?:s|age)\s*[:=]\s*{N}(?:\s*[/&-]\s*{N})?(?![\d,.]*\d|[ \t]*k)", re.I)
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "dual": 2, "twin": 2}
# Power that isn't there yet, or isn't the building's service
NOT_YET = re.compile(
    r"\b(can\W+(?:go|be)|could\W+(?:go|be)|expand\w*|upgrad\w*|increas\w*|up|potential|planned|future|proposed|additional)\W+(?:\w+\W+){0,4}$",
    re.I,
)
NOT_YET_EITHER = re.compile(r"^\W*(?:service\W+)?(?:proposed|planned|future|potential)\b", re.I)
TWICE = re.compile(r"\s*(?:x|×)\s*(\d)\b(?![\d,.]*\s*(?:amp|a\b|v|phase))", re.I)  # "2,000A x 2"
COULD_BE = re.compile(
    r"^(?:(?!with|and)[^.;]){0,30}?(?<!,)\s(?:upgrade|expansion)\s(?:potential|possible|available)", re.I
)
NOT_IT = re.compile(r"solar|batter|generator|(?<!\bled )(?<!\bt[58] )lighting|charg|surplus|spare", re.I)
# but not one the listing only names next: "2,000 amps with backup generator", "LED lighting | 2,000 amps"
NEXT = r"\s[|/•–]\s|\.\s|\s(?:with|w/|and|plus)\s|[&+]"
APART, ONLY_AFTER = re.compile(NEXT, re.I), re.compile(NEXT.replace("with|w/|", ""), re.I)
# A part of the building's gear, not its whole service
GEAR = re.compile(r"^(?:\s*units?\b|[^.;,\n]{0,25}?(?:panel|switch ?gear|breaker|buss?\b))", re.I)

JOINED = re.compile(r"[^.;,\n]{0,25}(?:\+|&|\bplus\b)\s*", re.I)

WAY = (
    r"(?:street|st|avenue|ave|av|road|rd|drive|dr|boulevard|blvd|lane|ln|way|court|ct|circle|cir|parkway|pkwy|highway|hwy|place|pl|trail|trl|terrace|ter|pike|loop|expressway|expy|freeway|fwy|route|rte|run|row|crossing|xing|square|sq"
    r"|turnpike|tpke|causeway|cswy|trafficway|plaza(?!\s+(?:real|de|del)\b)|plz|path|wy|bl|pw|pky)"
)
SIDE = r"(?:north|south|east|west|[nsew])"
HOUSE = (
    r"(?:(?:[NSEW]\d{1,3})?[NSEW])?\d{1,6}(?:-\d+)?(?:\s+[13]/[24]\b)?"  # Wisconsin's "N92W14612", Austin's "16300 1/2"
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
    rf"|{HOUSE}\s+{NAME}{{0,5}}?{WAY}\b\.?(?:\s+(?!(?:ct|st)\b(?!\s*(?:[,;|\t\n–-]|\Z))){WAY}\b\.?){{0,2}}{TAIL}"
    rf"|{HOUSE}\s+(?:{SIDE}\s+)?(?:broadway|(?:interstate|i\s?h|i)[\s-]?\d{{1,3}}(?:\s+{SIDE}bound)?)\b{TAIL}"
    # "5247 Camino Ruiz", as far as the name goes
    rf"|{HOUSE}\s+(?:{SIDE}\s+)?(?-i:Via|VIA|(?:EL )?CAMINO|(?:El )?Camino|Avenida|AVENIDA|Calle|CALLE|Paseo|PASEO)"
    r"(?:\s+[^\W\d]+){1,4}?(?=\s*(?:[,;|\t\n(–-]|\Z)))",
    re.I,
)
LETTERED = re.compile(LETTERED, re.I)
FEET = r"(?:sq\.?\s*f(?:ee)?t|r?\.?s\.?\s?f|square\s+f(?:ee|oo)t(?:age)?|ft\s?[2²])"
METERS = r"(?:sq\.?\s*m(?:t?rs?|et(?:er|re)s?)?|s\.?m|m\s?[2²]|square\s+met(?:er|re)s?)"
IN_FEET, IN_METERS = (re.compile(rf"(?<![A-Za-z]){unit}\b", re.I) for unit in (FEET, METERS))
SQFT_IN_SQM = 10.7639
SIZE = re.compile(
    rf"(?<![\d.,])(?P<n>{N})\s*(?P<k>k|m|million)?\s*\+?\s*(?:rentable\s+)?(?:\+/-\s*|±\s*)?"
    rf"(?:{FEET}|(?P<m>{METERS}))\b",
    re.I,
)
# "SF: 200,000" and "Size: 50,000 - 200,000", with no unit after it
SIZE_FIRST = re.compile(
    rf"\b(?:{FEET}|(?P<m>{METERS})|size|rba|gla)\b\.?\)?\s*[:=]\s*(?:\d{{1,3}},\d{{3}}\s*(?:[-–]|to\b)\s*(?=\d{{1,3}},\d))?"
    r"(?P<n>\d{1,3}(?:,\d{3})+|\d{4,7}|\d+(?:\.\d+)?(?=\s*k\b))"
    rf"\s*(?P<k>k\b)?(?![\d,.]*\d|[ \t]*(?:[-–]|to\b)[ \t]*\d{{1,3}},\d|[ \t]*(?:{FEET}|{METERS}|acres?|ac|k|m|million)\b)",
    re.I,
)
LAND = r"(?:land|lots?|site|yard|parcel)\b"
LAND_BEFORE = re.compile(rf"\b{LAND}(?:\s+(?:size|area|of))*\W{{0,3}}(?<!,)(?<!,\s)$", re.I)
LAND_AFTER = re.compile(rf"\s*(?:\(|of\s+)?(?:(?:\w+ed|gravel|excess|truck|trailer)\s+)?{LAND}", re.I)
# The office inside a warehouse, and not "200,000 SF office/warehouse"
OFFICE = r"(?:offices?|mezz(?:anine)?)\b"
OFFICE_BEFORE = re.compile(rf"(?<![/&+-])(?<!and )\b{OFFICE}(?:\s+(?:size|area|space))?\W{{0,3}}(?<!,)(?<!,\s)$", re.I)
OFFICE_AFTER = re.compile(
    rf"\s*(?:\(|of\s+)?{OFFICE}(?!\s*(?:[/&+-]|and\s+(?!an?\b|\d)|building|bldg|warehouse|industrial|park|flex))", re.I
)
A_BUILDING = re.compile(r"\s*(?:building|bldg|warehouse|facility)\b", re.I)


def number(s: str) -> float:
    return min(float(s.replace(",", "")), 1e12)  # someone's row of nines is still a number


def sizes(text: str) -> list[tuple[int, re.Match]]:
    """Every size in square feet, with where it stands: "200,000 SF", "200k s.f." and "Size: 200,000". Land isn't a
    building's size and neither is its office, and square meters count when no feet are given."""
    many = {"k": 1e3, "m": 1e6, "million": 1e6}
    feet, meters, told = [], [], 0
    for m in sorted([*SIZE.finditer(text), *SIZE_FIRST.finditer(text)], key=re.Match.start):
        before = LAND_BEFORE.search(text, max(told, m.start() - 30), m.start()) and not A_BUILDING.match(text, m.end())
        before = before or OFFICE_BEFORE.search(text, max(told, m.start() - 30), m.start())
        after = LAND_AFTER.match(text, m.end()) or OFFICE_AFTER.match(text, m.end())
        told = after.end() if after else m.end()  # "of land" is about one size, not the next one too
        if before or after:
            continue
        n = number(m["n"]) * many.get((m["k"] or "").lower(), 1)
        meters.append((round(n * SQFT_IN_SQM), m)) if m["m"] else feet.append((round(n), m))
    return feet or meters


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
        unbuilt = NOT_YET.search(before) or NOT_YET_EITHER.search(after) or COULD_BE.search(after)
        return not (unbuilt or NOT_IT.search(close))

    told = volts(text)
    low = [v for v in told if v <= 600]
    v = max(low) if low else service.VOLTS

    def amps(whole: bool) -> list:
        out = []
        for m in filter(real, amps_in(text)):
            after = text[m.end() :]
            # "Suite 200 a great spot" is not a service
            word = m.re is AMPS and (
                m[0][-2:] == " a" and not after.startswith("/") or "\n" in text[m.start(2) : m.end()]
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


def read(text: str) -> dict:
    """`streets` are the addresses in it, and `after` is what follows each one, where the town usually is."""
    streets = {}
    for m in STREET.finditer(text):
        streets.setdefault(" ".join(m[1].split()).rstrip("."), text[m.end() : m.end() + 70].split()[:7])
    return {
        **power(text),
        "sqft": max((s for s, _ in sizes(text)), default=None),
        "streets": list(streets)[:8],
        "after": list(streets.values())[:8],
    }
