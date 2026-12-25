"""Numbers in words, the way a voicemail is written out: "two hundred thousand square feet" is 200,000 square feet, "eighteen
hundred amps" is 1,800 amps and "twenty twenty eight" is 2028."""

from __future__ import annotations

import re

ONES = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen"
SMALL = {w: i for i, w in enumerate(ONES.split(), 1)} | {
    w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)
}
TENS = "|".join(w for w, n in SMALL.items() if n >= 20)
ONE = "|".join(w for w, n in SMALL.items() if n < 10)
FEW = rf"(?:(?:{TENS})(?:[ -](?:{ONE}))?|{'|'.join(ONES.split()[9:])}|{ONE})"
HUNDREDS = rf"(?:{FEW}|an?)[ -]hundred(?:[ ](?:and[ ])?{FEW})?"
# "two hundred thousand", "a million two hundred thousand" isn't said often enough to bother
MANY = rf"(?:(?:{HUNDREDS}|{FEW}|an?)[ -](?:thousand|million)(?:[ ](?:and[ ])?(?:{HUNDREDS}|{FEW})(?![ -](?:thousand|million)))?|{HUNDREDS})"
NUMBER = re.compile(rf"\b{MANY}\b", re.I)
PART = re.compile(
    rf"\b(?:(?P<n>{ONE}) and )?(?:a )?(?P<of>half|quarter)(?: of)?(?: an?)? (?P<many>million|thousand)\b", re.I
)
# "eighty to a hundred thousand" is 80 to 100 thousand
RANGE = re.compile(rf"\b(?P<low>{FEW}|{HUNDREDS})(?P<to>[ ](?:to|or|-)[ ])(?={MANY}\b)", re.I)
YEAR = re.compile(rf"\btwenty[ -]twenty[ -](?P<n>{ONE})\b", re.I)
MEGAWATTS = re.compile(rf"\b(?P<n>{FEW})(?=[ ](?:megawatts?|mw|kva|mva)\b)", re.I)
# The volts behind the amps: "two thousand amps, four eighty"
FOUR_EIGHTY = re.compile(r"(?i)(?<=\bamps)(?P<at>,? (?:at )?)four[ -]eighty(?: volts?)?\b")


def digits(text: str) -> str:
    """The same text with its big numbers in digits."""
    text = YEAR.sub(lambda m: f"202{SMALL[m['n'].lower()]}", text)
    text = PART.sub(lambda m: f"{_part(m):,}", text)
    text = RANGE.sub(_low, text)
    text = NUMBER.sub(lambda m: f"{_count(m[0]):,}", text)
    return FOUR_EIGHTY.sub(r"\g<at>480 volts", MEGAWATTS.sub(lambda m: str(_count(m["n"])), text))


def _low(m: re.Match) -> str:
    """The smaller end of a range, in thousands when the bigger one is."""
    said = NUMBER.match(m.string, m.end())[0].lower()
    low, high = _count(m["low"]), _count(said)
    times = 1000 if low < 1000 <= high else 1
    if low < 10 and said.endswith("hundred thousand"):  # "two to three hundred thousand"
        times = 100_000
    return f"{low * times:,}{m['to']}" if low * times < high else m[0]


def _part(m: re.Match) -> int:
    """ "Half a million", and "one and a half million"."""
    return _big(m["many"]) // (2 if m["of"].lower() == "half" else 4) + _count(m["n"] or "") * _big(m["many"])


def _big(word: str) -> int:
    return 1_000_000 if word.lower() == "million" else 1000


def _count(said: str) -> int:
    total = now = 0
    for word in re.split(r"[ -]+", said.lower()):
        if word == "hundred":
            now = max(now, 1) * 100
        elif word in ("thousand", "million"):
            total, now = total + max(now, 1) * _big(word), 0
        else:
            now += SMALL.get(word, 0)
    return total + now
