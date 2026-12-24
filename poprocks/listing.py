"""Reads a pasted listing for the two things the answer turns on: which building it is, and what power it says it has.
Only plain rules. What the listing doesn't say stays empty, and the words the power came from are handed back."""

import re

from poprocks import service

N = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
SERVICES = r"(?:\(?(\d{1,2}|one|two|three|four|five|six)\)?\s*(?:x\s*)?(?:-\s*)?)?"
AMPS = re.compile(rf"(?<![\d.,]){SERVICES}(?<![\d.,]){N}\s*-?\s*(?:amperes?|amps?|a)\b", re.I)
KVA = re.compile(rf"(?<![\d.,]){SERVICES}(?<![\d.,]){N}\s*-?\s*(kva|mva)\b", re.I)
MW = re.compile(rf"(?<![\d.,]){N}\s*-?\s*(mw|megawatts?|kw|kilowatts?)\b(?!\s*-?h)", re.I)
VOLTS = re.compile(rf"(?<![\d.,]){N}(?:\s*v?(?:olts?)?\s*(?:/|&|and|y/?)\s*{N})?\s*-?\s*(kv|volts?|v)\b", re.I)
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
# Power that isn't there yet, or isn't the building's service
NOT_YET = re.compile(
    r"(expand\w*|upgrad\w*|increas\w*|up|potential|planned|future|proposed|additional)\W+(?:\w+\W+){0,4}$", re.I
)
NOT_IT = re.compile(r"solar|batter|generator|panel|lighting|charg|surplus|spare", re.I)

WAY = r"(?:street|st|avenue|ave|av|road|rd|drive|dr|boulevard|blvd|lane|ln|way|court|ct|circle|cir|parkway|pkwy|highway|hwy|place|pl|trail|trl|terrace|ter|pike|loop|expressway|expy|freeway|fwy|route|rte|run|row|crossing|xing|square|sq)"
STREET = re.compile(
    rf"\b(\d{{1,6}}(?:-\d+)?\s+(?:[A-Za-z0-9.'’-]+\s+){{0,5}}?{WAY}\b\.?(?:\s+(?:\d{{1,4}}|[NSEW]{{1,2}})\b)?)", re.I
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
        return not NOT_YET.search(text[max(0, m.start() - 60) : m.start()]) and not NOT_IT.search(
            text[max(0, m.start() - 25) : m.end() + 25]
        )

    told = volts(text)
    low = [v for v in told if v <= 600]
    v = max(low) if low else service.VOLTS
    found = []
    for m in filter(real, MW.finditer(text)):
        mw = number(m[1]) / (1 if m[2].lower().startswith("m") else 1000)
        found.append((service.amps_for(mw, v), v, m))
    if not found:
        for m in filter(real, KVA.finditer(text)):
            mva = times(m[1]) * number(m[2]) / (1 if m[3].lower() == "mva" else 1000)
            found.append((service.amps_for(0.9 * mva, v), v, m))  # a transformer carries its rating all day
    if not found:
        at = v if low else max(told, default=service.VOLTS)
        for m in filter(real, AMPS.finditer(text)):
            amps = number(m[2])
            word = m[0][-2:] == " a"  # "Suite 200 a great spot" is not a service
            if amps >= 100 and not word:  # smaller ones are outlets and breakers
                found.append((times(m[1]) * amps, at, m))
    found = [f for f in found if 100 <= f[0] <= 100_000]
    if not found:
        return {"amps": None, "volts": None, "quote": ""}
    amps, at, m = max(found, key=lambda f: f[0])
    line = text[text.rfind("\n", 0, m.start()) + 1 :].split("\n")[0]
    start = text.find(" ", m.start() - 40, m.start()) + 1 if m.start() > 40 else 0
    return {
        "amps": float(round(amps, -1)),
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
