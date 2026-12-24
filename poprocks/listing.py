"""Reads a pasted listing for the two things the answer turns on: which building it is, and what power it says it has.
Only plain rules. What the listing doesn't say stays empty, and the words the power came from are handed back."""

import re

from poprocks import service

N = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
SERVICES = r"(?:\(?(\d{1,2}|one|two|three|four|five|six|dual|twin)\)?\s*(?:x\s*)?(?:-\s*)?)?"
AMPS = re.compile(rf"(?<![\d.,]){SERVICES}(?<![\d.,]){N}\s*\+?\s*-?\s*(?:amperes?|amps?|a)\b", re.I)
KVA = re.compile(rf"(?<![\d.,]){SERVICES}(?<![\d.,]){N}\s*-?\s*(kva|mva)\b", re.I)
MW = re.compile(rf"(?<![\d.,]){N}\s*-?\s*(mw|mega\s?watts?|kw|kilo\s?watts?)\b(?!\s*-?h)", re.I)
VOLTS = re.compile(rf"(?<![\d.,]){N}(?:\s*v?(?:olts?)?\s*(?:/|&|and|y/?)\s*{N})?\s*-?\s*(kv|volts?|v)\b", re.I)
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "dual": 2, "twin": 2}
# Power that isn't there yet, or isn't the building's service
NOT_YET = re.compile(
    r"(expand\w*|upgrad\w*|increas\w*|up|potential|planned|future|proposed|additional)\W+(?:\w+\W+){0,4}$", re.I
)
COULD_BE = re.compile(
    r"^(?:(?!with|and)[^.;]){0,30}?(?<!,)\s(?:upgrade|expansion)\s(?:potential|possible|available)", re.I
)
NOT_IT = re.compile(r"solar|batter|generator|lighting|charg|surplus|spare", re.I)
# A part of the building's gear, not its whole service
GEAR = re.compile(r"^(?:\s*units?\b|[^.;,\n]{0,25}?(?:panel|switch ?gear|breaker|buss?\b))", re.I)

JOINED = re.compile(r"[^.;,\n]{0,25}(?:\+|&|\bplus\b)\s*", re.I)

WAY = r"(?:street|st|avenue|ave|av|road|rd|drive|dr|boulevard|blvd|lane|ln|way|court|ct|circle|cir|parkway|pkwy|highway|hwy|place|pl|trail|trl|terrace|ter|pike|loop|expressway|expy|freeway|fwy|route|rte|run|row|crossing|xing|square|sq)"
SIDE = r"(?:north|south|east|west|[nsew])"
STREET = re.compile(
    rf"\b(\d{{1,6}}\s+{SIDE}\s+\d{{2,5}}\s+{SIDE}\b"  # Utah's "8080 West 1400 N"
    rf"|\d{{1,6}}(?:-\d+)?\s+(?:[A-Za-z0-9.'’-]+\s+){{0,5}}?{WAY}\b\.?"
    r"(?:\s+(?:\d{1,4}[NSEW]?|[NSEW]{1,2})\b(?![.,]\d|\s*\+?-?\s*(?:sf|sq|amps?|k|x|volts?|acres?|kva|mw)\b))?)",
    re.I,
)
SQFT = re.compile(
    rf"(?<![\d.,]){N}\s*(?:rentable\s+)?(?:\+/-\s*|±\s*)?(?:sq\.?\s*ft\.?|sf|rsf|square\s+f(?:ee|oo)t)\b", re.I
)


def number(s: str) -> float:
    return float(s.replace(",", ""))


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
        close = before[-25:] + m[0] + after[:25]
        return not (NOT_YET.search(before) or COULD_BE.search(after) or NOT_IT.search(close))

    told = volts(text)
    low = [v for v in told if v <= 600]
    v = max(low) if low else service.VOLTS

    def amps(whole: bool) -> list:
        out = []
        for m in filter(real, AMPS.finditer(text)):
            after = text[m.end() :]
            word = m[0][-2:] == " a" and not after.startswith("/")  # "Suite 200 a great spot" is not a service
            part = GEAR.search(after) or text[: m.start()].endswith("each with ")
            if number(m[2]) < 100 or word or (whole and part):  # the small ones are outlets and breakers
                continue
            out.append((times(m[1]) * number(m[2]), v if low else max(told, default=service.VOLTS), m))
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
    sizes = [number(s) for s in SQFT.findall(text)]
    streets = {}
    for m in STREET.finditer(text):
        streets.setdefault(" ".join(m[1].split()).rstrip("."), text[m.end() : m.end() + 70].split()[:7])
    return {
        **power(text),
        "sqft": max(sizes, default=None),
        "streets": list(streets)[:8],
        "after": list(streets.values())[:8],
    }
