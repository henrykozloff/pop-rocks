"""Reads a pasted listing for the two things the answer turns on: which building it is, and what power it says it has.
Only plain rules. What the listing doesn't say stays empty, and the words the power came from are handed back."""

import re

from poprocks import service

N = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
SERVICES = (
    r"(?:\(?(\d{1,2}|one|two|three|four|five|six|dual|twin)\)?\s*"
    r"(?:(?:services?|feeds?|mains?)\s*)?(?:(?:x|×|@|at|of)\s*)?(?:-\s*)?)?"
)
# "4k amps" counts. "65kA" is a fuse's rating, not a service
AMPS = re.compile(
    rf"(?<![\d.,]){SERVICES}(?<![\d.,]){N}(?:\s*(k)\s*(?=amp))?\s*\+?\s*-?\s*(?:amperes?|amps?|a)\b", re.I
)
KVA = re.compile(rf"(?<![\d.,]){SERVICES}(?<![\d.,]){N}\s*-?\s*(kva|mva)\b", re.I)
MW = re.compile(rf"(?<![\d.,]){N}\s*-?\s*(mw|mega\s?watts?|kw|kilo\s?watts?)\b(?!\s*-?h)", re.I)
VOLTS = re.compile(rf"(?<![\d.,]){N}(?:\s*v?(?:olts?)?\s*(?:/|&|and|y/?|-)\s*{N})?\s*-?\s*(kv|volts?|v)\b", re.I)
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "dual": 2, "twin": 2}
# Power that isn't there yet, or isn't the building's service
NOT_YET = re.compile(
    r"(can\W+(?:go|be)|could\W+(?:go|be)|expand\w*|upgrad\w*|increas\w*|up|potential|planned|future|proposed|additional)\W+(?:\w+\W+){0,4}$",
    re.I,
)
NOT_YET_EITHER = re.compile(r"^\W*(?:service\W+)?(?:proposed|planned|future|potential)\b", re.I)
TWICE = re.compile(r"\s*(?:x|×)\s*(\d)\b(?![\d,.]*\s*(?:amp|a\b|v|phase))", re.I)  # "2,000A x 2"
COULD_BE = re.compile(
    r"^(?:(?!with|and)[^.;]){0,30}?(?<!,)\s(?:upgrade|expansion)\s(?:potential|possible|available)", re.I
)
NOT_IT = re.compile(r"solar|batter|generator|lighting|charg|surplus|spare", re.I)
# A part of the building's gear, not its whole service
GEAR = re.compile(r"^(?:\s*units?\b|[^.;,\n]{0,25}?(?:panel|switch ?gear|breaker|buss?\b))", re.I)

JOINED = re.compile(r"[^.;,\n]{0,25}(?:\+|&|\bplus\b)\s*", re.I)

WAY = r"(?:street|st|avenue|ave|av|road|rd|drive|dr|boulevard|blvd|lane|ln|way|court|ct|circle|cir|parkway|pkwy|highway|hwy|place|pl|trail|trl|terrace|ter|pike|loop|expressway|expy|freeway|fwy|route|rte|run|row|crossing|xing|square|sq)"
SIDE = r"(?:north|south|east|west|[nsew])"
HOUSE = r"(?:(?:[NSEW]\d{1,3})?[NSEW])?\d{1,6}(?:-\d+)?"  # and Wisconsin's "N92W14612"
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
    # and a name can end in a way of its own: "16725 West Park Circle Drive"
    rf"|{HOUSE}\s+{NAME}{{0,5}}?{WAY}\b\.?(?:\s+(?!(?:ct|st)\b(?!\s*(?:[,;|\t\n–-]|\Z))){WAY}\b\.?){{0,2}}{TAIL})",
    re.I,
)
SQFT = re.compile(
    rf"(?<![\d.,]){N}\s*(k|m|million)?\s*\+?\s*(?:rentable\s+)?(?:\+/-\s*|±\s*)?"
    r"(?:sq\.?\s*ft|r?\.?s\.?\s?f|square\s+f(?:ee|oo)t)\b",
    re.I,
)


def number(s: str) -> float:
    return float(s.replace(",", ""))


def sizes(text: str) -> list[tuple[int, re.Match]]:
    """Every size in square feet, with where it stands: "200,000 SF", "200k s.f." and "1.2 million square feet"."""
    many = {"k": 1e3, "m": 1e6, "million": 1e6}
    return [(round(number(m[1]) * many.get((m[2] or "").lower(), 1)), m) for m in SQFT.finditer(text)]


def times(s: str | None) -> int:
    return 1 if not s else WORDS.get(s.lower()) or int(s)


def volts(text: str) -> list[float]:
    out = []
    for a, b, unit in VOLTS.findall(text):
        out += [number(v) * (1000 if unit.lower() == "kv" else 1) for v in (a, b) if v]
    return [v for v in out if 120 <= v <= 35_000]


def power(text: str) -> dict:
    """The service in amps and volts. Megawatts and transformer sizes are turned into the amps that carry them."""

    def real(m) -> bool:
        # Only the words in the same part of the sentence speak about it
        before = re.split(r"[;\n]", text[max(0, m.start() - 60) : m.start()])[-1]
        after = re.split(r"[;\n]", text[m.end() : m.end() + 60])[0]
        close = re.split(r",(?!\d)", before)[-1][-25:] + m[0] + re.split(r",(?!\d)", after)[0][:25]
        unbuilt = NOT_YET.search(before) or NOT_YET_EITHER.search(after) or COULD_BE.search(after)
        return not (unbuilt or NOT_IT.search(close))

    told = volts(text)
    low = [v for v in told if v <= 600]
    v = max(low) if low else service.VOLTS

    def amps(whole: bool) -> list:
        out = []
        for m in filter(real, AMPS.finditer(text)):
            after = text[m.end() :]
            word = (
                m[0][-2:] == " a" and not after.startswith("/") or "\n" in m[0]
            )  # "Suite 200 a great spot" is not a service
            part = GEAR.search(after) or text[: m.start()].endswith("each with ")
            each = number(m[2]) * (1000 if m[3] else 1)
            if each < 100 or word or (whole and part):  # the small ones are outlets and breakers
                continue
            many = int(x[1]) if (x := TWICE.match(after)) else times(m[1])
            out.append((many * each, v if low else max(told, default=service.VOLTS), m))
        return out

    def megawatts() -> list:
        mw = lambda m: number(m[1]) / (1 if m[2].lower().startswith("m") else 1000)
        return [(service.amps_for(mw(m), v), v, m) for m in filter(real, MW.finditer(text))]

    def transformers() -> list:
        mva = lambda m: times(m[1]) * number(m[2]) / (1 if m[3].lower() == "mva" else 1000)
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
    counted = [f[0] for f in found if f[2].re is not MW and f[2][1]]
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
