"""Reads what a client wrote they are looking for: how big, how much power, by when, where, and what they would run.
"Need 150-200k SF near Phoenix, 4,000 amps at 480V, running by Q3 2027". Only plain rules, like for a listing. What the
message doesn't say stays empty, and it is a person who checks the rest, so nothing here has to guess."""

from __future__ import annotations

import re
from datetime import date

from poprocks import service
from poprocks.listing import FEET, STREET, WORDS, messages, number
from poprocks.plants import BUILDING_SHARE, SQFT_PER_ACRE
from poprocks.places import KNOWN_TOWN, REGIONS, Places, abroad, plain

N = r"\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?"
TO = r"\s*(?:-|–|—|to|and|or)\s*(?:up to\s*)?"

# ---------- whether it is one ----------

THEM = r"(?:clients?|tenants?|customers?|users?|occupiers?|compan(?:y|ies)|manufacturers?|distributors?|operators?|groups?|firms?|makers?|suppliers?|startups?|guys?)"
WHO = rf"(?:{THEM}|they|we|i|he|she)"
NEED = (
    r"(?:need(?:s|ed|ing)?|want(?:s|ed|ing)?|requir(?:es?|ing)|seek(?:s|ing)?|look(?:ing|in['’]?|ng) (?:for|to|4)|searching for"
    r"|would (?:like|need|want))(?!\s+to\s+(?:wait|upgrade|replace|know|see|check|talk|tell|call|confirm|hear|ask)\b)"
    r"(?!\s+(?:\d+|a few|some)\s+(?:days?|weeks?|months?|years?)\b)"
)
WANTED = re.compile(
    r"\brequirements?\b(?!\s+(?:for|of)\s+(?:the\s+)?(?:lease|tenants?))|\breqt?s?\b|\bin (?:search|need) of\b|\bin the market for\b"
    r"|\bon the hunt for\b|\b(?:space|site|property|building) (?:needs?|search|wanted|criteria)\b"
    r"|\b(?:size|space|square feet|power|area|location) (?:needed|required|wanted|desired)\b"
    r"|\b(?:is|are|we're|they're|am|i'm|be|still|actively|currently)\s+(?:\w+\s+){0,2}?(?:looking (?:for|to)|seeking|searching for|after)\b"
    rf"|\A\W*(?:\w+\W+){{0,3}}?(?:{NEED}|iso)\b|(?:[.!?:]\s+|\n\W*){NEED}\b|\b{WHO}\b[^.\n]{{0,90}}?\b{NEED}\b|\b(?:that|who|which)\s+{NEED}\b"
    rf"|\b{WHO}\b[^.\n]{{0,60}}?\b(?:relocating|consolidating\b[^.\n]{{0,90}}?\binto)\b|^\W*(?:client|prospect)\s*:"
    # "Acorn Foods wants 180,000 SF"
    r"|\b(?!(?:building|property|site|roof|it|space|warehouse|power|this)\b)\w+\s+(?:needs|wants|seeks|requires)\s+(?:\w+\s+){0,2}~?\d"
    rf"|\byou (?:have|know of) (?:any|some|an?)\b(?!\s+(?:[\w-]+\s+)?{THEM}\b)|\bany (?:ideas?|leads?|options?|thoughts) (?:on|for)\b"
    r"|\banything (?:in|near|around|that)\b|\bwhat do you have\b",
    re.I | re.M,
)
# An owner wants somebody for a building, and an ad talks to whoever needs one
TAKER = r"(?:(?:owner[- ]?)?(?:sub)?(?:tenants?|users?)|buyers?|occupiers?|investors?|purchasers?|takers?)"
SELLING = re.compile(
    rf"\b(?<!our )(?<!their )(?<!my )(?<!current )(?:owner(?!s?[- ](?:user|occup|operat)|s? of)s?|ownership|landlords?|sellers?|lessors?)\b[^.,;\n]{{0,30}}?\b{NEED}\b"
    rf"|\b{NEED}(?:\s+to)?\s+(?:sell|list|sublet|backfill|dispose|fill|rent out|lease (?:out|our|my|its|his|her|their))\b|\b{NEED} to sublease\b"
    rf"|\b(?:{NEED}|after|in search of|find\w*|attract\w*)\s+(?:(?:an?|new|another|one|more|first|our|the|right|qualified|good|credit|quality|single|long[- ]term|strong)\s+){{0,3}}{TAKER}\b"
    rf"|\b{TAKER}\s+(?:wanted|needed|sought)\b(?!\s+(?:\d|an?\b|the\b|to\b|about|around))"
    rf"|\b(?:tenants|users|occupiers|companies|anyone|anybody|someone)\s+(?:(?:who|that|which)\s+)?{NEED}\b"
    rf"|\bany(?:one|body|\s+(?:tenants?|clients?|users?|buyers?|companies|groups?))\b[^.?\n]{{0,60}}?\b(?:{NEED}|in the market)\b"
    rf"|\b{NEED}\s+(?:the\s+|a\s+|their\s+)?(?:landlord|owner|seller)\s+to\b|\b{NEED}\s+(?:an?\s+)?[\d.]+\s*(?:%|years?\b|yrs?\b)"
    rf"|\b{NEED}\b[^.?!\n]{{0,60}}\?\s*(?:we(?:['’]ve| have| got)|check|look no|this|here|\d+|our|call|then|consider)\b"
    rf"|\b(?:perfect|ideal|great|suited|suitable|designed|built|excellent|opportunity|good fit)\s+(?:\w+\s+){{0,3}}(?:for|to)\b(?! (?:what|them|him|her|us|me)\b)[^.\n]{{0,60}}?\b{NEED}\b",
    re.I,
)
# What only somebody who has a building would write
OFFERED = re.compile(
    r"\bfor (?:sub-?)?(?:lease|sale|rent)\b|\bavailable (?:now|immediately|for|space|sf)\b|\basking (?:rent|price)\b|\bnow leasing\b|\bpleased to (?:present|offer|announce)\b|\bjust (?:closed|leased|signed|sold)\b|\bnew availabilit(?:y|ies)\b|\binvestment sale\b"
    r"|\bproperty (?:highlights|features|overview|description)\b|\bbuilding (?:highlights|features|size)\b",
    re.I,
)
EITHER = re.compile(r"\bfor (?:sale|lease|rent)\s*(?:or|and|/|,)\s*(?:for )?(?:sale|lease|rent)\b", re.I)
ASKED = re.compile(
    r"\bhow (?:many amps|much power)\b|\bwhat(?:['’]s| is| are) the (?:power|service|amps|amperage)\b", re.I
)
HELLO = re.compile(
    r"^[ \t>]*(?:hi|hey|hello|dear|good (?:morning|afternoon|evening)|morning|afternoon)[ ,]+[A-Z][\w'’-]*(?:\s*(?:and|&|,)\s*[A-Z][\w'’-]*)?[ \t]*(?:[,:!–-]|$)",
    re.M | re.I,
)
SIGNED = re.compile(
    r"(?im)^[ \t>]*(?:thanks(?: (?:so much|again|in advance|for\b[^\n]*))?|thank you[^\n]{0,30}|many thanks|best(?: regards| wishes)?|(?:kind |warm )?regards|cheers"
    r"|sincerely|talk soon|sent from my \w+)[ \t]*(?:[,.!–-]*[ \t]*|[,!]?[ \t]+\w+[.!]?[ \t]*)$"
)
HEADER = re.compile(
    r"(?im)^[ \t>]*(?:from|sent|to|cc|bcc|reply-to)[ \t]*:[^\n]*$|^[ \t>]*on [^\n]{6,90}wrote:[ \t]*$"
    r"|^[ \t>]*date[ \t]*:[^\n]*(?:\d:\d\d|\b(?:mon|tue|wed|thu|fri|sat|sun))[^\n]*$"
)

# What they have today, or may want some day, isn't what they need, unless they say so in between
MEANT = r"(?:look|seek|search|need|want|requir|in the market|consider|prefer|target|find)"
HAVE = (
    rf"{WHO}(?:['’](?:ve|re|s|d))?\s+(?:(?!{MEANT})\w+\s+)?(?:have|has|got|leases?|rents?|owns?|is in|are in|in)\b(?!\s+to\b|\s+(?:the market|search|need)\b)"
    rf"(?!\s+(?:an?|another|one|some|two)\s+(?:[\w-]+\s+){{0,3}}{THEM}\b)"
)
TODAY = re.compile(
    r"\b(?:current(?:ly)?|existing|today|now (?:in|at|occup\w+)|occup(?:y|ies|ying)|outgr[eo]w\w*|moving (?:out of|from)|coming from|leaving|closing"
    r"|(?:expir|renew)\w+|expan(?:d|sion)\w*|grow(?:th)? (?:to|into)|option|phase (?:2|ii|two)|future|later|eventually|mezz\w*|offices?(?!\s*[/&])(?: of)?"
    r"|includ(?:es|ing)|yard|no more than|up to an additional|another"
    rf"|{HAVE})\b(?:(?!\b{MEANT})[^.;\n]){{0,40}}\Z"
    r"|\bnot?(?! (?:less|smaller|lower|under|fewer))\b[^.,;\n]{0,25}\Z",
    re.I,
)
SIDE_ROOM = re.compile(
    r"\s*(?:of\s+)?(?:office(?!\s*[/&])|mezz\w*|yard|expansion|expandable|parking|outdoor|showroom|lab|clean ?room)\b",
    re.I,
)


# ---------- how big and how much power ----------

SIZE = re.compile(
    rf"(?<![\d.,$])(?P<low>{N})\s*(?P<lk>k|m|million)?\s*(?:{FEET}\.?)?(?:{TO}(?P<high>{N})\s*(?P<hk>k|m|million)?)?\s*(?:\+/-|±|\+)?\s*(?:-\s*)?(?:{FEET})\b",
    re.I,
)
# "175,000 feet", "Size: 150,000 to 200,000" and "150-200k", with no unit or a short one
SIZED = re.compile(
    rf"(?<![\d.,$])(?P<low4>[1-9]\d{{1,2}},?000|[1-9]\d{{1,2}}(?=\s*k))\s*(?P<lk4>k)?(?:{TO}(?P<high4>[1-9]\d{{1,2}},?000|[1-9]\d{{1,2}}(?=\s*k))\s*(?P<hk4>k)?)?\s*(?:feet|ft|foot|')"
    rf"|\b(?:size|square footage|sq(?:uare)? f(?:ee)?t|sf|space|building)\b[^\d\n]{{0,20}}?(?P<low>{N})\s*(?P<lk>k)?(?:{TO}(?P<high>{N})\s*(?P<hk>k)?)?(?![\d,.]*\d|k|[ \t]*(?:amps?|a\b|mw|kva|v\b|volts?|ft|feet|['’%]|acres?|docks?|/))"
    rf"|(?<![\d.,$/-])(?P<low2>\d{{2,3}})\s*(?P<lk2>k)?{TO}(?P<high2>\d{{2,3}})\s*(?P<hk2>k)\b(?!\s*(?:amps?|a\b|k?w\b|k?va?\b))"
    rf"|(?<![\d.,$/-])(?P<low3>\d{{2,3}})(?P<lk3>k)\b(?!\s*(?:amps?|a\b|k?w\b|k?va?\b|lbs?|pallets?|units?|people|employees))",
    re.I,
)
COUNT = r"(?:\(?(?P<times>\d|one|two|three|four|dual|twin)\)?\s*(?:x|×|@|at|of|services? of)?\s*)?"
POWER = re.compile(
    rf"(?:(?<![\w.,$/-])|(?<=v/)|(?<=volts/)){COUNT}(?<![\d.,])(?P<low>{N})\s*(?P<lk>k)?(?:{TO}(?P<high>{N})\s*(?P<hk>k)?)?\s*(?:\+/-|±|\+)?\s*-?\s*"
    r"(?P<unit>amperes?|amps?|a|mw|mega\s?watts?|kw|kilo\s?watts?|kva|mva)\b(?!\s*-?h\b|\s*(?:needed|required|min\w*)?\s*[:=])"
    # "Amps: 3,000" in a form
    rf"|\bamp(?:s|eres?|erage)?\b[^\d\n:=]{{0,20}}[:=][ \t]*(?P<low2>{N})[ \t]*(?P<lk2>k)?(?:{TO}(?P<high2>{N})\s*(?P<hk2>k)?)?(?![\d,.]*\d|[ \t]*(?:v|volts?|sf|sq)\b)",
    re.I,
)
# A generator, the sun or one machine of many isn't the service
SIDE_LOAD = re.compile(
    r"\s*(?:of\s+)?(?:(?!for\b|to\b|at\b|and\b|with\b)\w+\s+)?(?:back-?up|generators?|gensets?|solar|rooftop|battery (?:storage|system|backup)|chargers?|charging|(?:each|apiece|per)\b)",
    re.I,
)
ONE_OF = re.compile(r"\b(?:each|per|every|generators?|solar|back-?up|rooftop)\b(?:(?!\band\b)[^.;\n]){0,30}\Z", re.I)
TOTAL = re.compile(r"\s*(?:in\s+)?(?:total|overall|altogether|all in)\b", re.I)
IN_ALL = re.compile(r"\btotal(?: of| size| power)?\s*:?\s*\Z", re.I)
GOING = re.compile(r"\b(?:going|goes|went|moving|growing|jumping|expanding)\s+from\s+(?:about |around )?\Z", re.I)
VOLTS = re.compile(
    r"(?<![\d.,])(?:(?:120|277)\s*[/-]\s*)?(208|240|480|600|4[,.]?160|12[,.]?470|13[,.]?[28]00)(?:\s*y?\s*[/-]\s*(?:120|277))?\s*-?\s*v(?:olts?|ac)?\b",
    re.I,
)
# Right beside the amps it needs no V: "2000A/208/3ph", "4,000 amps @ 120/208"
BARE = re.compile(
    r"\s*(?:,|at|@|/|-|\()?\s*(?:(?:120|277)\s*[/-]\s*)?(208|240|480|600)(?:\s*y?\s*[/-]\s*(?:120|277))?(?=\s*(?:v|y|[/;)]|,(?!\d)|\.(?!\d)|3|ph|and\b|\n|\Z))",
    re.I,
)
KV = re.compile(r"(?<![\d.,])(4\.16|12(?:\.47|\.5)?|13(?:\.2|\.8)?)\s*-?\s*kv\b", re.I)
MANY = {"k": 1e3, "m": 1e6, "million": 1e6}


def size_in(text: str) -> tuple[int, int] | None:
    """The smallest and the biggest they would take, in square feet. The two are the same when they gave one number."""
    for pattern in (SIZE, SIZED):
        found = []
        for m in pattern.finditer(text):
            before = text[max(0, m.start() - 70) : m.start()]
            if not (its := _both(m, 5_000, 5_000_000)):
                continue
            if GOING.search(before):  # "going from 60,000 to 100,000"
                its = its[1], its[1]
            elif TODAY.search(before) or SIDE_ROOM.match(text, m.end()) or re.search(r"\bper\s\Z", before):
                continue
            found.append((not (TOTAL.match(text, m.end()) or IN_ALL.search(before)), len(found), its))
        if found:
            low, high = min(found)[2]
            return round(low), round(high)
    return None


def _both(m: re.Match, least: float, most: float) -> tuple[float, float] | None:
    """The two ends of "150-200k" or "80-100,000" in full, or nothing when that isn't a size."""
    got = {k.rstrip("234"): v for k, v in m.groupdict().items() if v}
    low, high = number(got["low"]), number(got.get("high", got["low"]))
    after = MANY.get(got.get("hk", got.get("lk", "")).lower(), 1)
    first = MANY.get(got.get("lk", "").lower(), 0) or (after if low * after <= high * after and low < 1000 else 1)
    low, high = low * first, high * after
    if low < 1000 and least <= low * 1000 <= high:
        low *= 1000
    if not least <= low <= most:
        return None
    return low, high if low <= high <= most else low


def powers_in(text: str) -> list[tuple[bool, int, int]]:
    """Every service it asks for, in amps at 480 volts, with whether it isn't the total, and where it stands."""
    found = []
    for m in POWER.finditer(text):
        before, got = (
            text[max(0, m.start() - 70) : m.start()],
            {k.rstrip("2"): v for k, v in m.groupdict().items() if v},
        )
        if TODAY.search(before) or not got.get("times") and (SIDE_LOAD.match(text, m.end()) or ONE_OF.search(before)):
            continue
        unit = got.get("unit", "amps").lower().replace(" ", "")
        n = number(got["low"]) * (1e3 if "lk" in got or "hk" in got else 1)
        if unit == "a" and n < 100:
            continue
        times = got.get("times", "1").lower()
        n *= int(times) if times.isdigit() else WORDS[times]
        if unit[0] == "a":
            amps = n * volts_near(text, m) / service.VOLTS
        elif unit in ("kva", "mva"):
            amps = service.amps_for(n / (1e3 if unit == "kva" else 1) * service.FACTOR)
        else:
            amps = service.amps_for(n / (1e3 if unit[0] == "k" else 1))
        if 100 <= amps <= 400_000:
            found.append((not (TOTAL.match(text, m.end()) or IN_ALL.search(before)), m.start(), round(amps)))
    return found


def amps_in(text: str) -> int | None:
    """The amps at 480 volts of the service they ask for. The smaller end of a range, since that is what they can't do
    without."""
    found = powers_in(text)
    return min(found)[2] if found else None


def volts_near(text: str, m: re.Match) -> float:
    """The volts told right behind the amps, or in front of them. A bare "4,000 amps" is at 480."""
    if v := BARE.match(text, m.end()):
        return float(v[1])
    near = lambda pattern: (
        pattern.search(text, m.end(), m.end() + 40) or pattern.search(text, max(0, m.start() - 30), m.start())
    )
    if kv := near(KV):
        return float(kv[1]) * 1000
    if v := near(VOLTS):
        return float(re.sub(r"[,.]", "", v[1]))
    return service.VOLTS


# ---------- by when ----------

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
# The month each of these starts with, so "summer 2027" is June
PARTS = {
    "early": 1,
    "beginning": 1,
    "start": 1,
    "winter": 1,
    "spring": 3,
    "mid": 6,
    "middle": 6,
    "summer": 6,
    "fall": 9,
}
PARTS |= {"autumn": 9, "late": 10, "end": 12, "year end": 12, "yearend": 12, "eoy": 12}
PART = "|".join(sorted((p.replace(" ", "[ -]") for p in PARTS), key=len, reverse=True))
QUARTER = ["first", "second", "third", "fourth"]
YEAR = r"(?:20(?P<year{0}>\d\d)|['’](?P<short{0}>\d\d))\b"
SPAN = r"\s*(?:-|–|/|to|or|and|through)\s*"
DAY = re.compile(
    rf"\b(?:q(?P<q>[1-4])(?:{SPAN}q?[1-4])?\s*(?:of\s+)?,?\s*"
    rf"(?:{YEAR.format(1)}|(?P<year7>2[6-9]|3\d)\b(?![\d,.]*\d|\s*(?:sf|k|amps?|mw|docks?|doors?|acres?|feet|ft|%|['’])))"
    rf"|(?:(?P<h>[12])h|h(?P<h2>[12]))\s*(?:of\s+)?,?\s*{YEAR.format(9)}|(?P<q2>[1-4])q\s*'?(?:20)?(?P<year2>\d\d)\b"
    rf"|(?P<month>{MONTH})(?:\s+\d{{1,2}}(?:st|nd|rd|th)?)?(?:{SPAN}(?P<until>{MONTH}))?(?:\s+\d{{1,2}}(?:st|nd|rd|th)?)?,?\s+(?:of\s+)?{YEAR.format(3)}"
    rf"|(?P<q3>{'|'.join(QUARTER)}|[1-4](?:st|nd|rd|th))\s+quarter\s+(?:of\s+)?{YEAR.format(3).replace('3>', '10>')}"
    r"|(?P<m4>1[0-2]|0?[1-9])/(?:\d{1,2}/)?20(?P<year4>\d\d)\b|(?P<m8>1[0-2]|0?[1-9])/(?:3[01]|[12]\d|0?[1-9])/(?P<year8>2[6-9]|3\d)\b"
    rf"|(?P<part>{PART})[\s-]*(?:of\s+)?{YEAR.format(5)}"
    r"|(?:by|before|in|for|during)\s+20(?P<year6>\d\d)\b)",
    re.I,
)
LATER = re.compile(r"(?i)(?:amps?|\ba|mw|kva|mva|kw)\s+(?:by|in|before)\s+\S*\s*\S*\d\Z")
NEXT = re.compile(
    rf"\b(?:by|before|no later than|occupancy|start(?:ing)?)\s+(?:in\s+)?(?P<month>{MONTH})(?!\w)(?!\s+(?:be|need|want|not))",
    re.I,
)
AWAY = re.compile(
    r"\b(?:in|within|next|tim(?:ing|eline|eframe)[ \t]*:?)\s+(?:the\s+next\s+)?(\d{1,2})(?:\s*(?:-|–|to)\s*\d{1,2})?\s+months?\b",
    re.I,
)
# "by next summer", "early next year"
COMING = re.compile(
    r"\b(?:(?P<part>early|mid|late|end|middle|beginning|start)[\s-]+(?:of\s+)?)?next\s+(?P<of>year|spring|summer|fall|autumn|winter)\b",
    re.I,
)
# Which date it is, by the words in front of it. The day they move in counts most, then the end of their lease
MOVE_IN = r"\b(?:occup\w*|mov(?:e|es|ing)|running|operat\w+|open\w*|online|live|commenc\w*|energi\w+|in place|production|start\w*|possession)\b"
WISHED = r"\b(?:by|need\w*|tim(?:ing|eline|eframe)|dates?|deliver\w*|target\w*|before|no later than|ready|power(?:ed)?|want\w*)\b"
LEASE_END = r"\b(?:expir\w+|lease\b.*\b(?:ends?|up|through|until)|renew\w*)\b"
OTHER_DAY = (
    r"\b(?:lois?|proposals?|rfps?|decisions?|decid\w+|sign\w*|tours?|respon[sd]\w*|offers?|bids?|staff\w*|headcount|employees|hir(?:e|ing)|jobs"
    r"|founded|since|raised|funding|dated|sent|as of|doubl\w+)\b"
)
MOVE_IN, WISHED, LEASE_END, OTHER_DAY = (re.compile(p, re.I) for p in (MOVE_IN, WISHED, LEASE_END, OTHER_DAY))


def month_in(text: str, today: date | None = None) -> str | None:
    """The month it has to be running by, as 2027-10. A quarter, a season or "April/May" counts from its first month, since
    it is safer to be early. Dates that are over are about something else, like the day of the email."""
    today, found, last = today or date.today(), [], 0
    for m in DAY.finditer(text):
        got = {k.rstrip("0123456789"): v for k, v in m.groupdict().items() if v}
        year, month = 2000 + int(got.get("year") or got["short"]), int(got.get("m", 1))
        if q := got.get("q"):
            month = 3 * (QUARTER.index(q.lower()) + 1 if q.isalpha() else int(q[0])) - 2
            until = re.match(rf"(?i)q\d{SPAN}q?(\d)", m[0])
            year -= bool(until and int(until[1]) < int(q[0]))  # "Q4/Q1 2028" starts in 2027
        elif "h" in got:  # the first or the second half
            month = 6 * int(got["h"]) - 5
        elif "month" in got:
            month = _month(got["month"])
            year -= "until" in got and _month(got["until"]) < month
        elif "part" in got:
            month = PARTS[re.sub(r"[ -]+", " ", got["part"].lower())]
        before, last = text[last : m.start()], m.end()
        # In "15 MW, and 25 MW by 2030" the date is about the bigger number
        if LATER.search(text[: m.end()]) and len(POWER.findall(text[: m.start()])) > 1:
            continue
        rank = _rank(before)
        if rank is not None and (year, month) > (today.year, today.month) and year <= today.year + 10:
            found.append((rank, m.start(), f"{year}-{month:02d}"))
    if found:
        return min(found)[2]
    if (m := NEXT.search(text)) and _rank(text[: m.start()]) is not None:  # "by June" is the next one
        month = _month(m["month"])
        return f"{today.year + (month <= today.month)}-{month:02d}"
    if (m := COMING.search(text)) and _rank(text[: m.start()]) in (0, 1):
        month = PARTS[(m["part"] or "start" if m["of"].lower() == "year" else m["of"]).lower()]
        return f"{today.year + (m['of'].lower() == 'year' or month - today.month < 4)}-{month:02d}"
    if (m := AWAY.search(text)) and 1 <= int(m[1]) <= 96:
        ahead = today.year * 12 + today.month - 1 + int(m[1])
        return f"{ahead // 12}-{ahead % 12 + 1:02d}"
    return None


def _month(name: str) -> int:
    return MONTHS.index(name[:3].lower()) + 1


def _rank(before: str) -> int | None:
    """How likely a date is the one they have to be running by, from the words since the last comma or the last date. A
    date for something else, like the day they pick, is no answer at all."""
    said = re.split(r"[.,;\n]\s|\n", before[-90:])[-1]
    if MOVE_IN.search(said):
        return 0
    if OTHER_DAY.search(said):
        return None
    return 3 if LEASE_END.search(said) else 1 if WISHED.search(said) else 2


# ---------- what they would run ----------

# What each is called in a client's own words. The first of these that fits a whole sentence wins over a plain warehouse
WORK = {
    "coldstore": r"(?<!evaporative )(?<!swamp )(?<!water )\bcoolers?\b|cold[ -]?(?:storage|chain|store)|freezers?|refrigerat\w+|temperature[ -]controlled|cooler space|frozen(?! dessert)",
    "cells": r"batter(?:y|ies)(?! (?:charg|room|powered|operated|back))|\bcells\b|\bcell (?:manufactur|produc|assembl|plant|factory|maker)\w*|gigafactory|cathodes?|anodes?|energy storage (?:systems? )?(?:manufactur|assembl|production)\w*",
    "chips": r"semi-?conductors?|(?<!potato )(?<!tortilla )(?<!corn )(?<!kettle )(?<!wood )(?:computer |micro)?chips?\b|wafers?|\bfab\b|chip packaging",
    "food": r"\bfoods?\b|beverages?|baker(?:y|ies)|bottl(?:ing|er)|snacks?|meat|dairy|brewery|commissary|co-?pack\w*|kitchens?|coffee|sausages?|cand(?:y|ies)\b|confection\w*|ice cream|frozen desserts?|(?:potato|tortilla|corn|kettle) chips?",
    "vehicles": r"automotive|vehicles?|\bevs?\b(?! batter)|trucks? (?:assembl|manufactur|upfit)\w*|auto parts|car parts|auto suppliers?|tier (?:1|2|one|two) supplier|trailers? manufactur\w*",
    "electronics": r"electronics?|circuit boards?|\bpcbs?\b|\bsmt\b|servers? (?:racks?|assembl\w+|integration|manufactur\w+|makers?|company)|contract manufactur\w+|sensors?",
    "robotics": r"(?:robot(?:s|ics?)?|humanoids?|drones?|machines?|machinery|equipment)[ -]+(?:\w+[ -]+)?(?:manufactur\w*|makers?|builders?|company|startup|firm|production|assembl\w*|plant|factory)"
    r"|(?:build|mak|manufactur|assembl|produc)\w*\s+(?:of\s+)?(?:\w+\s+)?(?:robots?|robotics|humanoids?|drones?|machines|machinery|equipment)\b|robotics",
    "metal": r"\bmetals?\b|machin(?:e shop|ing)|\bcnc\b|stamping|\bsteel\b|alumin(?:um|ium)|fabricat(?:ion|or|ors|ing)|weld\w+|foundry|extrusions?",
    "fulfillment": r"multi-?(?:level|stor(?:y|ey))|mezzanines?|\bas/?rs\b|autostore|several levels",
}
STORAGE = re.compile(
    r"warehous\w*|distribution|fulfil\w*|e-?comm?(?:erce)?\b|\b3pl\b|logistics|\bamrs?\b|robot(?:ic)?s? picking|parcel|sortation",
    re.I,
)
WORK = {kind: re.compile(words, re.I) for kind, words in WORK.items()}
NOT_WORK = re.compile(
    r"\b(?:(?:near|close to|previous\w*|former\w*|ex|charg\w*|swap\w*)\b[ -]+(?:\w+[ -]+)?|(?:no|not)\b[ -]+(?:\w+[ -]+){0,2})\Z",
    re.I,
)


def kind_in(text: str) -> str | None:
    """The automation closest to what they do. A robot in a warehouse moves goods, and only somebody who builds them is a
    robot plant."""
    stored, found = STORAGE.search(text), []
    for kind, words in WORK.items():
        its = [m for m in words.finditer(text) if not NOT_WORK.search(text[max(0, m.start() - 24) : m.start()])]
        if kind == "robotics" and stored:  # "a robotics fulfillment center"
            its = [m for m in its if m[0].lower() != "robotics" and not STORAGE.match(text, m.end() + 1)]
        if its:
            found.append((-len(its), its[0].start(), kind))
    if found:
        return min(found)[2]
    return "warehouse" if stored else None


# ---------- where ----------

CUE = re.compile(
    r"(?:\b(?:in|near|around|outside(?: of)?|close to|surrounding|minutes (?:of|from)|miles (?:of|from)|(?:north|south|east|west) of|serving|toward|across|throughout)"
    r"|\b(?:locations?|markets?|submarkets?|regions?|areas?|target|geograph\w+|city|cities|states?|where|preferred|ideally|looking at|consider\w*)\b\s*[:=–-]?"
    rf"|\d\s*k?\s*{FEET}"
    r"|\b(?:relocat|mov|expand)\w*\b[^.;\n]{0,40}\bto\b"
    r"|\b(?:greater|metro|downtown|north(?:ern)?|south(?:ern)?|east(?:ern)?|west(?:ern)?|central|suburban))"
    r"\s*(?:the\s+)?(?:(?:greater|metro|downtown|suburban|north(?:ern)?|south(?:ern)?|east(?:ern)?|west(?:ern)?|central|immediate)\s+)*\Z",
    re.I,
)
# Where they are from isn't where they are going, and neither is what they are closing or have ruled out
HOME = re.compile(
    r"\b(?:based|headquarter\w*|hq\w*|home|offices?|located|from|out of|founded|existing\W+\w+|current\w*(?:\W+\w+){0,3}|leaving|not|never|except|besides"
    r"|rul(?:ed|es|ing) out|passed on|anywhere but|instead of|ship\w* (?:to|from)|customers)"
    r"(?:['’]?d)?\s*(?:in|at|near|is|to)?\s*:?\s*(?:the\s+)?\Z",
    re.I,
)
# "Currently in 40,000 SF in San Jose", "closing its plant in Dallas", "our lease in Newark"
THERE_NOW = re.compile(
    r"\b(?:current(?:ly)?|existing|now (?:in|at|occup\w+)|lease (?:expires|is up)|outgr[eo]w\w*|clos(?:es?|ing)|shutting|leaving)\b"
    rf"(?:(?!\b(?:to|{MEANT}\w*)\b)[^.;\n])*\Z"
    r"|\b(?:our|their|its|his|her)\s+(?:[\w-]+\s+){0,3}?(?:lease|shop|plant|building|facility|warehouse|factory|headquarters|hq|site)\s+(?:is\s+)?(?:in|at|near)"
    r"\s+(?:the\s+)?\Z",
    re.I,
)
STAY = re.compile(r"\b(?:near ?by|stay\w*|same (?:area|market|town|city)|close by)\b", re.I)
FROM_THERE = re.compile(r"[\s-]*(?:based|headquartered)\b", re.I)
# "A tenant in Fontana", "they have 50,000 SF in Ontario" and "a Houston company" only say where to look when nothing else does
THERE = re.compile(
    rf"\b{HAVE}\b(?:(?!\b{MEANT})[^.;\n]){{0,60}}\Z|\b{THEM}\s+(?:in|from|out of)\s+(?:the\s+)?\Z"
    rf"|\b(?:we|they|who|that)\s+(?:build|make|manufacture|produce|operate|run)\b(?:(?!\b{MEANT})[^.;\n]){{0,60}}\Z",
    re.I,
)
OF_THERE = re.compile(
    rf"\s+(?:(?!(?:for|and|or|with|to|where|the|a|an|is|area|market)\b)[\w-]+\s+){{0,2}}{THEM}\b", re.I
)
BETWEEN = re.compile(
    r"\s*(?:,|/|&|;|\bor\b|\band\b|,\s*(?:or|and)\b)\s*(?:(?:maybe|possibly|even|the|greater|metro|in|near)\s+)*\Z",
    re.I,
)
# Big towns whose name is also a word brokers use, so those need their state
WORDY = {
    "mobile",
    "enterprise",
    "surprise",
    "paradise",
    "independence",
    "orange",
    "reading",
    "commerce",
    "industry",
    "normal",
    "union",
}
WORDY |= {
    "victoria",
    "jackson",
    "madison",
    "tyler",
    "warren",
    "henry",
    "midland",
    "garland",
    "carson",
    "irving",
    "allen",
    "grand",
    "center",
    "valley",
}
BIG = 100_000  # people: a town this big is meant as a place wherever it stands
WORD = re.compile(r"[A-Za-z]+(?:[.'’][A-Za-z]+)*")
BY_SIDE = {plain(r): r for r in REGIONS}


def places_in(text: str, places: Places, wanted: int = 0) -> list[dict]:
    """The places they named: first the ones behind the word that says they want something, which ends at `wanted`. Several
    states in a row are one place to look, and so is a town with its state."""
    words, out, there, now, i, last, maybe = [*WORD.finditer(text)], [], [], [], 0, None, None
    lower = text == text.lower()
    states = {plain(s["name"]): s for s in places.states}
    codes = {s["id"]: s for s in places.states}
    while i < len(words):
        start = words[i].start()
        before = text[max(0, start - 70) : start]
        joined = bool(last and BETWEEN.fullmatch(text[last:start]))
        cue = joined or bool(CUE.search(before))
        got = _place(text, words, i, cue, lower, places, states, codes)
        if not got:
            # "Shakopee or Rogers, MN": the first of the two is known by the second
            if not cue and not lower and (got := _place(text, words, i, True, lower, places, states, codes)):
                maybe = got[0], start, words[i + got[1] - 1].end()
            i += 1
            continue
        place, n = got
        end = words[i + n - 1].end()
        both = [(place, start, end, joined)]
        if maybe and BETWEEN.fullmatch(text[maybe[2] : start]):
            both = [(*maybe, False), (place, start, end, True)]
        for place, start, end, joined in both:
            since = re.split(r"[.!?]\s|\n", text[:start])[-1]
            its = there if THERE.search(since) or OF_THERE.match(text, end) else out
            there_now = HOME.search(text[max(0, start - 70) : start]) or THERE_NOW.search(since)
            if there_now or FROM_THERE.match(text, end) or _streets(since):  # or it's the end of an address
                its = now
            stated = "," in text[start:end] or n > 1 and place["label"][-2:] in text[start:end]
            if place["label"] not in {p["label"] for p in its}:
                its.append({**place, "next": joined, "stated": stated, "early": start < wanted})
                last = end if its is not now else last
        i, maybe = i + n, None
    found = out or there or (now if STAY.search(text) else [])
    return _together(sorted(_neighbors(found, places), key=lambda p: p["early"]), places)


def _place(text, words, i, cue, lower, places, states, codes) -> tuple[dict, int] | None:
    """The place that starts at this word, and how many words it takes."""
    first = words[i]
    if (first[0] == "LA" or lower and first[0] == "la") and (got := _los_angeles(text, words, i, cue, lower, places)):
        return got
    for n in range(min(4, len(words) - i), 0, -1):
        run = words[i : i + n]
        said, end = text[first.start() : run[-1].end()], run[-1].end()
        if (
            re.search(r"[^\w\s.'’/-]|\n|(?<!\b[SFMsfm]t)\.\s", said)
            or n > 1
            and "/" in said
            and not places.market(said)
        ):
            continue
        name = plain(re.sub(r"[/-]", " ", said))
        capital = said[0].isupper()
        if market := places.market(name):
            return market, n
        if i + n < len(words) and re.fullmatch(r",?\s+|\s*,\s*", text[end : words[i + n].start()]):
            for more in (2, 1):  # the state behind it
                tail = words[i + n : i + n + more]
                if len(tail) < more:
                    continue
                then = text[tail[0].start() : tail[-1].end()]
                state = states.get(plain(then), {}).get("id") or (then if len(then) == 2 and then in codes else None)
                if not state and lower and len(then) == 2 and cue and text[end] == ",":
                    state = then.upper() if then.upper() in codes else None
                if (
                    not state
                    and lower
                    and then in ("az", "ca", "fl", "ga", "nc", "nj", "nv", "ny", "oh", "tn", "tx", "va")
                ):
                    state = then.upper()
                if state and (capital or lower) and (found := places.named(name, state)):
                    return places._town(found[0], f"{found[0][5]:,} people"), n + more
                if state and name.endswith(" county") and (c := _county(places, name, state)):
                    return c, n + more
        if (
            name in states
            and (capital or cue)
            and not (name == "washington" and re.match(r",? ?d\.?c", text[end:], re.I))
        ):
            return places._area("state", states[name]["name"], "State", [states[name]]), n
        if n == 1 and said in codes and cue and said not in ("IN", "OR", "OK", "ME", "HI"):
            return places._area("state", codes[said]["name"], "State", [codes[said]]), n
        if region := BY_SIDE.get(name.removesuffix("ern")):
            # "Northeast Ohio" is a part of Ohio
            side = i + n < len(words) and re.fullmatch(r"\s+", text[end : words[i + n].start()])
            if side and _place(text, words, i + n, True, lower, places, states, codes):
                return None
            if cue or capital and region != "Southwest":
                ids = REGIONS[region]
                return places._area(
                    "region", region, f"{len(ids)} states", [s for s in places.states if s["id"] in ids]
                ), n
        if name.endswith(" county") and cue and (c := _county(places, name)):
            return c, n
        if name in WORDY or len(name) < 4 or not (capital or cue and lower):
            continue
        found = places.named(name, whole=n == 1 or " " in name)
        if (
            found
            and (found[0][5] >= BIG or cue and found[0][5] >= KNOWN_TOWN)
            and plain(found[0][1]).startswith(name[:4])
        ):
            return places._town(found[0], f"{found[0][5]:,} people"), n
    return None


def _los_angeles(text, words, i, cue, lower, places) -> tuple[dict, int] | None:
    """LA is the city, unless it stands behind a town: "Baton Rouge, LA" never gets here."""
    then = words[i + 1][0].lower() if i + 1 < len(words) else ""
    if then == "county" and (c := _county(places, "los angeles county", "CA")):
        return c, 2
    alone = not then or then in ("area", "or", "and", "with", "metro", "basin") or text[words[i].end()] in ",.;/\n"
    if lower and not (cue and alone) or re.search(r"[A-Za-z],\s*\Z", text[: words[i].start()]) and not cue:
        return None
    town = places.named("los angeles", "CA")[0]
    return places._town(town, f"{town[5]:,} people"), 1


def _neighbors(found: list[dict], places: Places) -> list[dict]:
    """In "Columbia or Charleston, SC" both are in South Carolina: a town without its state shares the one of the town
    it's joined to, when there is one of that name."""
    for a, b in zip(found, found[1:]):
        if not b["next"] or a["kind"] != "town" or b["kind"] != "town" or a["label"][-2:] == b["label"][-2:]:
            continue
        for one, other in ((a, b), (b, a)):
            name, state = one["label"][:-4], other["label"][-2:]
            if one["stated"] or not (its := places.named(plain(name), state)) or its[0][5] < KNOWN_TOWN:
                continue
            if other["stated"] or not places.named(plain(other["label"][:-4]), one["label"][-2:]):
                one |= places._town(its[0], f"{its[0][5]:,} people")
                break
    return found


def _county(places: Places, name: str, state: str = "") -> dict | None:
    county = name.removesuffix(" county")
    return next((places._county(c) for c in places.counties if c[0] == county and (not state or c[2] == state)), None)


def _together(found: list[dict], places: Places) -> list[dict]:
    """ "Texas, Oklahoma or Arkansas" is one search. So is every state in a row at the start."""
    row = []
    for p in found:
        if p["kind"] != "state" or row and not p["next"]:
            break
        row.append(p)
    if len(row) > 1:
        its = [next(s for s in places.states if s["id"] == p["states"][0]) for p in row]
        label = " and ".join(", ".join(s["name"] for s in its).rsplit(", ", 1))
        found = [places._area("states", label, "States", its), *found[len(row) :]]
    return [{k: v for k, v in p.items() if k not in ("next", "stated", "early")} for p in found]


# ---------- the whole message ----------


def read(text: str, places: Places, today: date | None = None) -> dict | None:
    """What a client needs, or nothing when the text isn't about that: a listing, or a building with its address."""
    parts = [HELLO.sub(" ", HEADER.sub("", p)) for p in messages(text)]
    parts = [p[: s.start()] if (s := SIGNED.search(p)) and s.start() > 40 else p for p in parts]
    if any(_a_building(said, WANTED.search(said)) for said in parts):
        return None
    for said in parts:
        wanted = WANTED.search(said)
        if not wanted and not _short(said, places) or SELLING.search(said) or ASKED.search(said):
            continue
        end = wanted.end() if wanted else 0
        offered = OFFERED.findall(EITHER.sub(" ", said))
        if wanted and OFFERED.search(said[: wanted.start()]) or len(offered) > 1:
            continue
        # What stands behind "need" counts before what stands in front of it, which is often what they have today
        size, powers, where = size_in(said[end:]), powers_in(said), places_in(said, places, end)
        if _another(powers, end, bool(size), where):
            continue
        size = size or size_in(said)
        power = min([p for p in powers if p[1] >= end] or powers, default=(0, 0, None))[2]
        land = None if size else ACRES.search(said)
        if land:  # the plant that fits on that much of it
            acres = number(land["n"])
            size = (int(round(acres * SQFT_PER_ACRE * BUILDING_SHARE, -4)),) * 2
        if (size or power or land) and (where or size and power):
            return {
                "kind": kind_in(said),
                "sqft": size and size[0],
                "most": size[1] if size and size[1] > size[0] else None,
                "wants": power,
                "by": month_in(said, today),
                "where": where[0] if where else None,
                "also": where[1:4],
                "land": bool(land),
                "abroad": not where and any(abroad(m[1]) for m in ELSEWHERE.finditer(said)),
            }
    return None


ACRES = re.compile(rf"(?<![\d.,])(?P<n>{N})\s*(?:\+/?-?|-)?\s*acres?\b", re.I)
ELSEWHERE = re.compile(
    r"\b(?:in|near|around|outside|area:|location:)\s+([A-Z][A-Za-z.]*(?: [A-Z][a-z]+)*(?:, ?[A-Z][A-Za-z]+)?)"
)
# "1 drive-in", "a 185 foot truck court" and "2 miles of the highway" only look like an address
NO_STREET = re.compile(r"\b(?:truck court|drive[ -]?ins?|miles?|minutes?|docks?|feet|foot|ft)\b", re.I)


def _streets(said: str) -> list[re.Match]:
    return [m for m in STREET.finditer(said) if not NO_STREET.search(said[m.start() : m.end() + 5])]


def _a_building(said: str, wanted: re.Match | None) -> bool:
    """Whether it gives an address and then says something about it. The one under a name at the end is an office, and the
    one they toured before they went on looking is not what they need."""
    if not (streets := _streets(said)):
        return False
    start, end = streets[0].end(), len(said)
    if wanted and wanted.start() > start and SIZE.search(said, wanted.end()):
        end = wanted.start()
    return bool(SIZE.search(said, start, end) or POWER.search(said, start, end))


# The small words of a line like "Phoenix, 200k SF with 4,000 amps"
SMALL = re.compile(
    r"\b(?:in|near|around|outside|of|by|with|w|and|at|about|up to|min(?:imum)?|the|area|metro|market|industrial|space|building|manufacturing|phase|ph|power|service|anywhere|plant|facility|site|start|use|\d)\b",
    re.I,
)
BY_ITSELF = re.compile(
    rf"\s*(?:about |around |~|±)?(?:{N})\s*k?(?:{TO}(?:{N})\s*k?)?\s*\+?\s*{FEET}(?:(?!\bavailable\b|\blease\b|\bsale\b|\bvacant\b)[^\n]){{0,30}}\b(?:in|near|around)\b(?! an? )[^\n]{{0,80}}\s*",
    re.I,
)


def _short(said: str, places: Places) -> bool:
    """Whether it is one line with a size or amps and a town and nothing else, as somebody types it to search: "200k SF
    near Phoenix". An odd size like 187,250 is the one of a building they know."""
    line = said.strip()
    if "\n" in line or len(line) > 120 or OFFERED.search(line):
        return False
    if BY_ITSELF.fullmatch(line):
        return bool(places_in(line, places))
    size = size_in(line)
    if size and size[0] % 5_000 or not (size or powers_in(line) or ACRES.search(line)):
        return False
    rest = line
    for known in (DAY, VOLTS, ACRES, SIZE, SIZED, POWER, STORAGE, *WORK.values()):
        rest = known.sub(" ", rest)
    town = re.sub(r"[^A-Za-z.'’ -]+", " ", SMALL.sub(" ", rest)).strip(" .-")
    town = re.sub(r"\s+", " ", town)
    if not town:
        return False
    name, state = places.split_state(f" {plain(town)}")
    return bool(state and not name or places.market(town) or places.named(name.strip(), state or ""))


def _another(powers: list, end: int, size: bool, where: list) -> bool:
    """Whether the amps of a building are in it too: "It has 1,200 amps. My client needs 3,000 amps". A message that names
    no place either and has two numbers of amps is most likely about a building someone knows."""
    before, after = {p[2] for p in powers if p[1] < end}, {p[2] for p in powers if p[1] >= end}
    if not where:
        return len(before | after) > 1
    return bool(before and after and before != after) and not (size and after)
