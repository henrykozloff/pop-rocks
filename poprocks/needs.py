"""Reads what a client wrote they are looking for: how big, how much power, by when, where, and what they would run.
"Need 150-200k SF near Phoenix, 4,000 amps at 480V, running by Q3 2027". Only plain rules, like for a listing. What the
message doesn't say stays empty, and it is a person who checks the rest, so nothing here has to guess."""

from __future__ import annotations

import re
from collections import Counter
from datetime import date

from poprocks import spoken
from poprocks.listing import FEET, METERS, SQFT_IN_SQM, STREET, WORDS, messages, number
from poprocks.plants import BUILDING_SHARE, SQFT_PER_ACRE
from poprocks.places import KNOWN_TOWN, REGIONS, Places, abroad, closest, plain
from poprocks.service import VOLTS as USUAL
from poprocks.service import Asked

N = r"\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?"
TO = r"\s*(?:-|–|—|~|to|and|or)\s*(?:up to\s*)?"

# ---------- whether it is one ----------

THEM = r"(?:clients?|tenants?|customers?|users?|occupiers?|compan(?:y|ies)|manufacturers?|distributors?|operators?|groups?|firms?|makers?|suppliers?|startups?|guys?)"
WHO = rf"(?:{THEM}|they|we|i|he|she)"
NEED = (
    r"(?:need(?:s|ed|ing)?|want(?:s|ed|ing)?|req[uire]{2,5}(?:s|ng)?\b|se{1,3}k(?:s|ing)?|l[ok]{2,4}[in]{1,3}g?['’]? (?:for|to|4)|searching for"
    r"|would (?:like|need|want)|['’]d (?:now |also |really |ideally )?(?:like|need|want))(?!\s+to\s+(?:let|wait|upgrade|replace|know|see|check|talk|tell|call|confirm|hear|ask|be out|leave|vacate|move out|renew|get it|have it)\b)"
    r"(?!\s+(?:about |around )?\$)(?!\s+(?:the )?(?:landlord|owner|lender|city)['’]?s? (?:consent|approval|permission))"
    r"(?!\s+(?:\d+|a few|some)\s+(?:days?|weeks?|months?|years?)\b)"
)
WANTED = re.compile(
    r"\breq[uire]{1,5}ments?\b(?!\s+(?:for|of)\s+(?:the\s+)?(?:lease|tenants?))|\breq(?:m?ts?|s)?\b|\bfind options for\b|\btenant rep assignment\b|\b(?:we|client) search(?:es)?\b|\bin (?:search|need) of\b|\bin the market for\b"
    r"|\b(?:on|in) the hunt for\b|\b(?:space|site|property|building) (?:needs?|search|wanted|criteria)\b|\bwt[bdl]\b|\b(?:buyer|tenant)(?:['’]?s)? criteria\b"
    r"|\bmust haves?\b|\btrying to find\b|\bsend (?:me|us|over) (?:what|any)\w*\b|\b(?!tenants?\b)\w+ (?:is|are) (?:relocating|expanding) (?:to|into)\b|\btenant rep(?:['’]?ing|ping|resenting| here)\b|\b(?:run|do) a search\b"
    r"|\b(?:you|u|any(?:one|body)|someone)\s+(?:still\s+|guys\s+)?(?:have|got|know(?: of)?)(?:\s+got)?,?\s+(?:or know of,?\s+)?(?:any(?!one|body)\w*\b|some(?!one|body)\w*\b|(?=~?\d))(?! about)(?!\s+(?:[\w-]+\s+)?(?:questions?|clients?|tenants?|users?|buyers?|who)\b)"
    r"|\bany (?:space|buildings?|sites?|warehouses?|propert(?:y|ies)|plants?)\b[^.\n]{0,40}?\b(?:in|near|around)\b"
    r"|\b(?:size|space|square feet|power|area|location) (?:needed|required|wanted|desired)\b"
    rf"|\b(?:is|are|we're|they're|am|i'm|be|still|actively|currently)\s+(?:\w+\s+){{0,2}}?(?:(?=[ls]){NEED}|after(?=\s*:|\s+(?:an?\b|some|about|around|space|more|~?\d+(?:,\d{{3}}|\s*k\b|\s*-))))\b"
    rf"|\A\W*(?:\w+\W+){{0,3}}?(?:{NEED}|iso)\b|(?:[.!?:]\s+|\n\W*)(?:still |also |now |just |really )?{NEED}\b|\b{WHO}\b[^.\n]{{0,90}}?\b{NEED}\b|\b(?:that|who|which)\s+{NEED}\b"
    rf"|\b{WHO}\b[^.\n]{{0,60}}?\b(?:relocating|consolidating\b[^.\n]{{0,90}}?\binto)\b|^\W*(?:client|prospect)\s*:"
    # "Acorn Foods wants 180,000 SF"
    r"|\b(?!(?:building|property|site|roof|it|space|warehouse|power|this|landlord|owner|seller|plant|project|campus|facility|factory|city|county|state)\b)\w+\s+(?:needs|wants|seeks|requires)"
    r"\s+(?:\w+\s+){0,2}(?=~?\d+)(?!~?\d+\s+(?:days?|weeks?|months?|years?)\b)"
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
    r"|\bon average\b"
    rf"|\bany(?:one|body|\s+(?:tenants?|clients?|users?|buyers?|companies|groups?))\b[^.?\n]{{0,60}}?\b(?:{NEED}|in the market)\b"
    rf"|\b{NEED}\s+(?:the\s+|a\s+|their\s+)?(?:landlord|owner|seller)\s+to\b|\b{NEED}\s+(?:an?\s+)?[\d.]+\s*(?:%|years?\b|yrs?\b)"
    rf"|\b{NEED}\b[^.?!\n]{{0,60}}\?\s*(?:we(?:['’]ve| have| got)|check|look no|this|here|\d+|our|call|then|consider)\b"
    rf"|\b{NEED}\b[^.?!\n]{{0,60}}\?\s*(?!(?:they|he|she|the|a|our|my|yes|q|\w{{1,2}}[:.)])\b)[^.?!\n]{{0,50}}\b(?:has|offers|delivers|features)\b"
    rf"|\b(?:perfect|ideal|great|suited|suitable|designed|built|excellent|opportunity|good fit)\s+(?:\w+\s+){{0,3}}(?:for|to)\b(?! (?:what|them|him|her|us|me)\b)[^.\n]{{0,60}}?\b{NEED}\b",
    re.I,
)
# What only somebody who has a building would write
OFFERED = re.compile(
    r"\bfor (?:sub-?)?(?:lease|sale|rent)\b|\bavailable (?:now|immediately|for|space|sf)\b|\basking (?:rent|price)\b|\bnow leasing\b|\bpleased to (?:present|offer|announce)\b|\bjust (?:closed(?! an?\b| its\b| their\b)|leased|signed|sold)\b|\bnew availabilit(?:y|ies)\b|\binvestment sale\b"
    r"|\bproperty (?:highlights|features|overview|description)\b|\bbuilding (?:highlights|features|size)\b",
    re.I,
)
EITHER = re.compile(r"\bfor (?:sale|lease|rent)\s*(?:or|and|/|,)\s*(?:for )?(?:sale|lease|rent)\b", re.I)
ASKED = re.compile(
    r"\bhow (?:many amps|much power)\b|\bwhat(?:['’]s| is| are) the (?:power|service|amps|amperage)\b", re.I
)
# Somebody with a need asks for those too: "is anything available now", "please include asking rent"
ASKED_FOR = re.compile(
    rf"\b(?:any\w*|something|what\w*|include|send|tell|there)\b[^.\n]{{0,40}}?(?:{OFFERED.pattern})", re.I
)
ABOUT_ONE = re.compile(
    r"\b(?:the|this|that|your|its)\b[^.?!\n]*\b(?:building|warehouse|space|property|facility|site|plant)\b", re.I
)
HELLO = re.compile(
    r"^[ \t>]*(?:hi|hey|hello|dear|good (?:morning|afternoon|evening)|morning|afternoon)[ ,]+[A-Z][\w'’-]*(?:\s*(?:and|&|,)\s*[A-Z][\w'’-]*)?[ \t]*(?:[,:!–-]|$)",
    re.M | re.I,
)
SIGNED = re.compile(
    r"(?im)^[ \t>]*(?:thanks(?: (?:so much|again|in advance|for\b[^\n]*))?|thank you[^\n]{0,30}|many thanks|best(?: regards| wishes)?|(?:kind |warm )?regards|cheers"
    r"|sincerely|talk soon|sent from my \w+)[ \t]*(?:[,.!–-]*[ \t]*|[,!]?[ \t]+\w+[.!]?[ \t]*)$"
)
# A name with a company under it, when nobody said thanks
OFFICE = re.compile(
    r"\n[ \t]*\n[ \t]*[A-Z][\w.'’-]+(?: [A-Z][\w.'’-]*){1,2}[^\n:]{0,40}\n(?=[^\n]{0,60}\b(?:[Rr]ealty|[Rr]eal [Ee]state|[Pp]roperties|[Aa]dvis[oe]rs?|[Pp]artners|[Cc]ommercial|[Aa]ssociates?"
    r"|[Bb]rokerage|[Ll]icensed|[Pp]resident|[Dd]irector|[Pp]rincipal|I[Nn][Cc]|LLC)\b)"
)
HEADER = re.compile(
    r"(?im)^[ \t>]*(?:from|sent|to|cc|bcc|reply-to)[ \t]*:[^\n]*$|^[ \t>]*on [^\n]{6,90}wrote:[ \t]*$"
    r"|^[ \t>]*date[ \t]*:[^\n]*(?:\d:\d\d|\b(?:mon|tue|wed|thu|fri|sat|sun))[^\n]*$"
)

# The lines at the top of a forwarded message. The day it was sent isn't the day they move
HEADERS = re.compile(
    r"(?im)(?:^[ \t>]*(?:from|sent|to|cc|bcc|reply-to|subject|date)[ \t]*:[^\n]*(?:\n|\Z)){2,}",
)

# What they have today, or may want some day, isn't what they need, unless they say so in between
MEANT = r"(?:look|seek|search|need|want|requir|in the market|consider|prefer|target|find)"
HAVE = (
    rf"{WHO}(?:['’](?:ve|re|s|d))?\s+(?:(?!{MEANT}|must\b)\w+\s+)?(?:have|has|got|leases?|rents?|owns?|is in|are in|in)\b(?!\s+to\b|\s+(?:the market|search|need)\b)"
    rf"(?!\s+(?:an?|another|one|some|two)\s+(?:[\w-]+\s+){{0,3}}{THEM}\b)"
)
TODAY = re.compile(
    r"\b(?:current(?:ly)?|existing(?! (?:heavy )?power)|(?<!sf )(?<!amps )(?<!mw )(?<!feet )today|(?:had|has|have|got) only|only (?:had|has|have|got)|now (?:in|at|occup\w+)|occup(?:y|ies|ying)|outgr[eo]w\w*|moving (?:out of|from)|coming from|leaving|closing|bust\w* out of|subleas(?:e|es|ing)|draws?|drawing"
    r"|(?:expir|renew)\w+|expan(?:d|sion)\w*|grow(?:th)? (?:to|into)|option(?! to (?:buy|purchase|own))|phase (?:2|ii|two)|future|later|eventually"
    rf"|{HAVE})\b(?:(?!\b{MEANT}|, so\b)[^.;\n]){{0,40}}\Z|\blease (?:in|at) [^().\n]{{3,30}}\([^()\n]*\Z"
    r"|\bnot?(?! (?:less|smaller|lower|under|fewer))\b[^.,;\n]{0,25}\Z",
    re.I,
)
# "We use 1,200 amps now", "the 35,000 SF lease"
RIGHT_NOW = re.compile(r"[ \t]*(?:(?:right )?now|today|currently|at the moment|at present|lease)\b(?! or\b)", re.I)
# Square feet behind these are a part of the building, or on top of it
PART_OF_IT = re.compile(
    r"\b(?:mezz\w*|offices?(?!\s*[/&])(?: of)?|includ(?:es|ing)|yard|no more than|up to an additional|another)\b(?:(?!\b(?:look|seek|search|need|want|requir))[^.;\n]){0,40}\Z",
    re.I,
)
# "looking for an existing 100,000 SF" and "needs another 100,000 SF" are what they need all the same
STRAIGHT = re.compile(
    rf"\b(?:{NEED}|in the market for)\s*(?:(?:an?|another|existing|some|about|around|approximately|roughly|to|expand|grow|move|into|lease|rent|buy|find|get|take|at least|up to)\s+){{0,5}}(?:~?[\d,.]+\s*k?\s*(?:{FEET}|amps?|mw)?[\s,]*)?\Z",
    re.I,
)
NOT_ENOUGH = re.compile(
    r"\s*(?:service\s+)?(?:(?:(?:is|was|are|were|would|will)(?:n['’]t|\s+not)|won['’]t)\s+(?:be\s+)?(?:enough|sufficient)|(?:is|was|are|were) too (?:small|little|low|light))\b",
    re.I,
)
SIDE_ROOM = re.compile(
    r"[ \t]*(?:of\s+)?(?:office(?!\s*[/&])|mezz\w*|yard|expansion|expandable|parking|outdoor|showroom|lab|clean ?room)\b",
    re.I,
)


# ---------- how big and how much power ----------

SIZE = re.compile(
    rf"(?<![\d.,$])(?P<low>{N})\s*(?P<lk>k|mm?|million|thousand)?\s*(?:{FEET}\.?)?(?:{TO}(?P<high>{N})\s*(?P<hk>k|mm?|million|thousand)?)?\s*(?:\+/-|±|\+)?\s*(?:-\s*)?"
    rf"(?:(?:rentable|usable|leasable|gross|total|net|contiguous|warehouse|industrial)\s+)?(?:{FEET})\b",
    re.I,
)
# "175,000 feet", "Size: 150,000 to 200,000" and "150-200k", with no unit or a short one
SIZED = re.compile(
    rf"(?<![\d.,$])(?P<low4>[1-9]\d{{1,2}},?000|[1-9]\d{{1,2}}(?=\s*k))\s*(?P<lk4>k)?(?:{TO}(?P<high4>[1-9]\d{{1,2}},?000|[1-9]\d{{1,2}}(?=\s*k))\s*(?P<hk4>k)?)?\s*(?:feet|ft|foot|')"
    rf"|\b(?:size|square footage|{FEET}|space|building)(?![A-Za-z])[^\d\n]{{0,20}}?(?P<low>{N})\s*(?P<lk>k)?(?:{TO}(?P<high>{N})\s*(?P<hk>k)?)?(?![\d,.]*\d|k|[ \t]*(?:amps?|a\b|mw|kva|v\b|volts?|ft|feet|['’%]|acres?|docks?|/))"
    rf"|(?<![\d.,$/-])(?P<low2>\d{{2,3}})\s*(?P<lk2>k)?{TO}(?P<high2>\d{{2,3}})\s*(?P<hk2>k)\b(?!\s*(?:amps?|a\b|k?w\b|k?va?\b))"
    rf"|(?<![\d.,$/-])(?P<low3>\d{{2,3}})(?P<lk3>k)\b(?!\s*(?:amps?|a\b|k?w\b|k?va?\b|lbs?|pallets?|units?|people|employees))",
    re.I,
)
COUNT = r"(?:\(?(?P<times>\d|one|two|three|four|dual|twin)\)?\s*(?:x|×|@|at|of|services?(?: of)?)?\s*)?"
POWER = re.compile(
    rf"(?:(?<![\w.$/-])(?<!\d,)|(?<=v/)|(?<=volts/)){COUNT}(?<![\d.])(?<!\d,)(?P<low>{N})\s*(?P<lk>k|thousand)?(?:{TO}(?P<high>{N})\s*(?P<hk>k|thousand)?)?\s*(?:\+/-|±|\+)?\s*-?\s*"
    r"(?P<unit>amperes?|amps?|amsp|ampss|a|mw|mega\s?watts?|kw|kilo\s?watts?|kva|mva)\b(?!\s*-?h\b|\s*(?:needed|required|min\w*)?\s*[:=])"
    # "Amps: 3,000" in a form
    rf"|\bamp(?:s|eres?|erage)?\b[^\d\n:=]{{0,20}}[:=][ \t]*(?P<low2>{N})[ \t]*(?P<lk2>k)?(?:{TO}(?P<high2>{N})\s*(?P<hk2>k)?)?(?![\d,.]*\d|[ \t]*(?:v|volts?|sf|sq)\b)"
    # "kVA: 3,000" and "Power (MW): 5"
    rf"|\b(?P<unit4>mw|kw|kva|mva)\b\)?(?:[ \t]+(?:needed|required))?[ \t]*[:=][ \t]*(?P<low4>{N})(?![\d,.]*\d)"
    r"|(?<!\d )(?<!\dk )\bamps?\s+(?P<low3>[1-9],\d00|[1-9]\d00)\b(?!,\d|\s*(?:v|volts?|sf|sq|ft|feet)\b)",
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
# Right beside the amps it needs no V: "2000A/208/3ph", "4,000 amps @ 120/208", "two 2000A services at 208 for a line"
BARE = re.compile(
    r"\s*(?:(?:services?|feeds?|panels?|each|total)\s*)?(?:,|at|on|of|@|/|-|\()?\s*(?:(?:120|277)\s*[/-]\s*)?(208|240|480|600|4,?160|12,?470|13,?[28]00)"
    r"(?:\s*y?\s*[/-]\s*(?:120|277))?"
    r"(?=\s*(?:v|y|[/;)]|,(?!\d)|\.(?!\d)|3|ph|(?:and|or|for|in|with|by|service)\b|\n|\Z))",
    re.I,
)
VOLTAGE = re.compile(
    r"(?im)^\W*volt(?:s|age)\s*:\s*(?:(?:120|277)\s*/\s*)?(208|240|480|600)\b"
)  # on its own line of a form
KV = re.compile(r"(?<![\d.,])(4\.16|12(?:\.47|\.5)?|13(?:\.2|\.8)?)\s*-?\s*kv\b", re.I)
MANY = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mm": 1e6, "million": 1e6}


def _of_today(before: str) -> bool:
    """Whether the number behind these words is what they have now, or may want some day."""
    m = TODAY.search(before)
    return bool(m) and not STRAIGHT.search(before) and not STRAIGHT.search(before[: m.start()])


def size_in(text: str) -> tuple[int, int] | None:
    """The smallest and the biggest they would take, in square feet. The two are the same when they gave one number."""
    for pattern in (SIZE, SIZED):
        found = []
        for m in pattern.finditer(text):
            before = text[max(0, m.start() - 70) : m.start()]
            if not (its := _both(m, 5_000, 5_000_000)):
                continue
            end = m.start() + len(m[0].rstrip())  # an "Office" on the next line of a form is another answer
            if GOING.search(before):  # "going from 60,000 to 100,000"
                its = its[1], its[1]
            elif (
                _of_today(before)
                or RIGHT_NOW.match(text, end)
                and not STRAIGHT.search(before)
                or PART_OF_IT.search(before)
                and not STRAIGHT.search(before)
                or SIDE_ROOM.match(text, end)
                or re.search(r"\bper\s\Z", before)
            ):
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


UNITS = {"m": "MW", "k": "kW", "kva": "kVA", "mva": "MVA"}


def powers_in(text: str) -> list[tuple[bool, int, Asked]]:
    """Every service it asks for, with whether it isn't the total, and where it stands."""
    found = []
    for m in POWER.finditer(text):
        before, got = (
            text[max(0, m.start() - 70) : m.start()],
            {k.rstrip("234"): v for k, v in m.groupdict().items() if v},
        )
        if (
            _of_today(before)
            or RIGHT_NOW.match(text, m.end())
            and not STRAIGHT.search(before)
            or NOT_ENOUGH.match(text, m.end())
            or not got.get("times")
            and (SIDE_LOAD.match(text, m.end()) or ONE_OF.search(before))
        ):
            continue
        unit = got.get("unit", "amps").lower().replace(" ", "")
        n = number(got["low"]) * (1e3 if "lk" in got or "hk" in got else 1)
        if unit == "a" and n < 100:
            continue
        times = got.get("times", "1").lower()
        n *= int(times) if times.isdigit() else WORDS[times]
        if unit[0] == "a":
            asked = Asked(n, volts=volts_near(text, m))
        else:
            asked = Asked(n, UNITS.get(unit, UNITS[unit[0]]))
        if 100 <= asked.amps <= 400_000:
            found.append((not (TOTAL.match(text, m.end()) or IN_ALL.search(before)), m.start(), asked))
    return found


def amps_in(text: str) -> int | None:
    """The amps at 480 volts of the service they ask for. The smaller end of a range, since that is what they can't do
    without."""
    found = powers_in(text)
    return min(found)[2] if found else None


def volts_near(text: str, m: re.Match) -> float:
    """The volts told right behind the amps, or in front of them. A bare "4,000 amps" is at 480."""
    if v := BARE.match(text, m.end()):
        return float(v[1].replace(",", ""))
    near = lambda pattern: (
        pattern.search(text, m.end(), m.end() + 40) or pattern.search(text, max(0, m.start() - 30), m.start())
    )
    if kv := near(KV):
        return float(kv[1]) * 1000
    if v := near(VOLTS):
        return float(re.sub(r"[,.]", "", v[1]))
    return float(v[1]) if (v := VOLTAGE.search(text)) else USUAL


# ---------- by when ----------

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
# Long names are often misspelled: "Febuary", "Janurary"
MONTH = r"(?:jan[uary]*|feb[ruary]*|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug[ust]*|sep[tember]*|oct[ober]*|nov[ember]*|dec[ember]*)\b\.?"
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
PARTS |= {
    "autumn": 9,
    "late": 10,
    "end": 12,
    "year end": 12,
    "ye": 12,
    "yearend": 12,
    "eoy": 12,
    "end of year": 12,
    "end of the year": 12,
}
PART = "|".join(sorted((p.replace(" ", "[ -]") for p in PARTS), key=len, reverse=True))
QUARTER = ["first", "second", "third", "fourth"]
# The month to be in by, for a day that has a name
HOLIDAYS = {
    "labor day": 9,
    "thanksgiving": 11,
    "black friday": 11,
    "holidays": 11,
    "holiday season": 11,
    "christmas": 12,
    "memorial day": 5,
}
HOLIDAYS |= {
    "4th of july": 7,
    "fourth of july": 7,
    "july 4th": 7,
    "independence day": 7,
    "new years": 1,
    "peak season": 10,
    "peak": 10,
}
HOLIDAY = "|".join(HOLIDAYS)
YEAR = r"(?:20(?P<year{0}>\d\d)|['’](?P<short{0}>\d\d))\b"
SPAN = r"\s*(?:-|–|/|to|or|and|through)\s*"
DAY = re.compile(
    rf"\b(?:q(?P<q>[1-4])(?:{SPAN}q?[1-4])?\s*(?:of\s+)?,?\s*"
    rf"(?:{YEAR.format(1)}|(?P<year7>2[6-9]|3\d)\b(?![\d,.]*\d|\s*(?:sf|k|amps?|mw|docks?|doors?|acres?|feet|ft|%|['’])))"
    rf"|(?:(?P<h>[12])h|h(?P<h2>[12]))\s*(?:of\s+)?,?\s*(?:{YEAR.format(9)}|(?P<year18>2[6-9]|3\d)\b)|(?P<h3>first|second|1st|2nd)\s+half\s+(?:of\s+)?{YEAR.format(17)}|(?P<q2>[1-4])q\s*'?(?:20)?(?P<year2>\d\d)\b"
    rf"|(?P<month>{MONTH})(?:\s+\d{{1,2}}(?:st|nd|rd|th)?)?(?:{SPAN}(?P<until>{MONTH}))?(?:\s+\d{{1,2}}(?:st|nd|rd|th)?)?,?\s+(?:of\s+)?{YEAR.format(3)}"
    rf"|(?P<q3>{'|'.join(QUARTER)}|[1-4](?:st|nd|rd|th))\s+(?:quarter|qtr\.?)\s+(?:of\s+)?{YEAR.format(3).replace('3>', '10>')}"
    r"|(?P<m4>1[0-2]|0?[1-9])/(?:\d{1,2}/)?20(?P<year4>\d\d)\b|(?P<m8>1[0-2]|0?[1-9])/(?:3[01]|[12]\d|0?[1-9])/(?P<year8>2[6-9]|3\d)\b"
    rf"|(?P<part>{PART})[\s-]*(?:of\s+)?(?:the\s+)?(?:year\s+)?(?:{YEAR.format(5)}|(?P<year11>2[6-9]|3\d)\b(?![\d,.]*\d|\s*(?:sf|k|amps?|mw|docks?|doors?|acres?|feet|ft|%|['’])))"
    rf"|(?P<holiday>{HOLIDAY})\s+(?:of\s+)?{YEAR.format(12)}|(?P<month5>{MONTH})\s?-\s?(?P<year13>2[6-9]|3\d)\b(?![\d,/-])"
    r"|(?<![\d/.-])(?P<m9>1[0-2]|0?[1-9])-(?:3[01]|[12]\d|0?[1-9])-(?:20)?(?P<year14>2[6-9]|3\d)\b(?!-)"
    r"|(?<![\d/.-])(?P<mm>1[0-2]|0?[1-9])/(?P<year15>2[6-9]|3\d)\b(?![\d/])"
    r"|\b20(?P<year19>\d\d)[ -]q(?P<q4>[1-4])\b|(?<![\d-])20(?P<year20>\d\d)-(?P<m10>0[1-9]|1[0-2])(?:-[0-3]\d)?\b(?!-)"
    r"|(?:by|before|in|for|during|opening|delivery|occupancy|operational|online|timing|when)\s*:?\s+20(?P<year6>\d\d)\b"
    r"|(?<!/)20(?P<year16>\d\d)\s+(?=delivery|occupancy|start|move|opening))",
    re.I,
)
LATER = re.compile(r"(?i)(?:amps?|\ba|mw|kva|mva|kw)\s+(?:by|in|before)\s+\S*\s*\S*\d\Z")
# A month, a quarter, a season or a holiday with no year is the next one: "in by Labor Day", "move in July 1", "4000A, Q4"
NAMED = (
    rf"(?:(?P<holiday>{HOLIDAY})(?!\w)|(?P<month>{MONTH})(?!\w)(?!\s+(?:be|need|want|not))|(?P<part>spring|summer|fall|autumn|winter|end of (?:the )?year|year[ -]?end|eoy)\b"
    r"|q(?P<q>[1-4])\b|(?P<day>1[0-2]|0?[1-9])/(?:3[01]|[12]\d|0?[1-9])(?![/\d]))"
)
NEXT = re.compile(
    r"(?:\b(?:in|by|before|no later than|occ(?:upancy)?|start(?:s|ing)?|mov(?:e|es|ing)(?:[- ]in)?|ready|open(?:s|ing)?|deliver\w*|live|commenc\w*|target\w*|timing|date|when)\b"
    r"[\s:]*(?:(?:in|on|by|for|the|first|1st|beginning|start|end|middle|early|mid|late|of|around|about)\s+)*|\b(?:next|this coming|realistically)\s+|[.,;]\s*(?=\w+\W*(?:\n|\Z)))"
    rf"{NAMED}",
    re.I,
)
BEHIND = re.compile(
    rf"\b{NAMED}(?:\s+\d{{1,2}}(?:st|nd|rd|th)?)?\s+(?:occup\w*|move[- ]?in|start|delivery|possession|opening)\b", re.I
)
COUNTED = r"(?P<n{0}>\d{{1,3}}|two|three|four|five|six|nine|twelve|eighteen)(?:\s*(?:-|–|to)\s*\w+)?\s+(?P<of{0}>days?|months?)\b"
AWAY = re.compile(
    rf"\b(?:in|within|next|tim(?:ing|eline|eframe)(?:\s+is)?[ \t]*:?|when:|occupancy:?)\s+(?:the\s+next\s+)?(?:about\s+)?{COUNTED.format(1)}(?! (?:after|of|lease|term))"
    rf"|\b{COUNTED.format(2)}\s+(?:from now|from today|out)\b",
    re.I,
)
AHEAD = WORDS | {"nine": 9, "twelve": 12, "eighteen": 18}
# "by next summer", "early next year"
COMING = re.compile(
    r"\b(?:(?P<part>early|mid|late|end|middle|beginning|start)[\s-]+(?:of\s+)?)?(?:the\s+)?next\s+(?P<of>year|spring|summer|fall|autumn|winter)\b",
    re.I,
)
OF_NEXT = re.compile(rf"\b(?P<month>{MONTH})\s+(?:of\s+)?(?:the\s+)?next year\b", re.I)
# Which date it is, by the words in front of it. The day they move in counts most, then the end of their lease
MOVE_IN = r"\b(?:occ(?:up\w*)?|mov(?:e|es|ing)|running|operat\w+|open\w*|online|live|commenc\w*|energi\w+|in place|production|start\w*|possession)\b"
WISHED = r"\b(?:by|need\w*|tim(?:ing|eline|eframe)|dates?|deliver\w*|target\w*|before|no later than|ready|power(?:ed)?|want\w*)\b"
LEASE_END = r"\b(?:expir\w+|lease\b.*\b(?:ends?|up|through|until)|renew\w*)\b"
OTHER_DAY = (
    r"\b(?:lois?|proposals?|rfps?|decisions?|decid\w+|sign\w*|tours?|respon[sd]\w*|offers?|bids?|staff\w*|headcount|employees|hir(?:e|ing)|jobs"
    r"|founded|since|raised|funding|dated|sent|as of|doubl\w+|clos(?:e|ing))\b"
)
MOVE_IN, WISHED, LEASE_END, OTHER_DAY = (re.compile(p, re.I) for p in (MOVE_IN, WISHED, LEASE_END, OTHER_DAY))


def month_in(text: str, today: date | None = None) -> str | None:
    """The month it has to be running by, as 2027-10. A quarter, a season or "April/May" counts from its first month, since
    it is safer to be early. Dates that are over are about something else, like the day of the email."""
    today, found, last = today or date.today(), [], 0
    for m in DAY.finditer(text):
        got = {k.rstrip("0123456789"): v for k, v in m.groupdict().items() if v}
        year, month = 2000 + int(got.get("year") or got["short"]), int(got.get("m") or got.get("mm") or 1)
        if q := got.get("q"):
            month = 3 * (QUARTER.index(q.lower()) + 1 if q.isalpha() else int(q[0])) - 2
            until = re.match(rf"(?i)q\d{SPAN}q?(\d)", m[0])
            year -= bool(until and int(until[1]) < int(q[0]))  # "Q4/Q1 2028" starts in 2027
        elif "h" in got:  # the first or the second half
            month = 1 if got["h"].lower() in ("1", "first", "1st") else 7
        elif "month" in got:
            month = _month(got["month"])
            year -= "until" in got and _month(got["until"]) < month
        elif "part" in got:
            month = PARTS[re.sub(r"[ -]+", " ", got["part"].lower())]
        elif "holiday" in got:
            month = HOLIDAYS[got["holiday"].lower()]
        before, last = text[last : m.start()], m.end()
        if re.search(r"\bfrom\s+\Z", before, re.I) and re.match(r"\s*to\b", text[last:]):  # it moved to the later one
            continue
        # In "15 MW, and 25 MW by 2030" the date is about the bigger number
        if LATER.search(text[: m.end()]) and len(POWER.findall(text[: m.start()])) > 1:
            continue
        rank = _rank(before)
        if "mm" in got and rank not in (0, 1):  # "9/27" alone could be anything
            continue
        if rank is not None and (year, month) > (today.year, today.month) and year <= today.year + 10:
            found.append((rank, m.start(), f"{year}-{month:02d}"))
    if found:
        return min(found)[2]
    for m in [*NEXT.finditer(text), *BEHIND.finditer(text)]:
        rank = _rank(text[: m.start()])
        if rank is None or re.match(r"(?i)in (?!by)", m[0]) and rank > 1:  # "we met in October"
            continue
        if m["holiday"]:
            month = HOLIDAYS[m["holiday"].lower()]
        elif m["month"]:
            month = _month(m["month"])
        else:
            month = (
                3 * int(m["q"]) - 2
                if m["q"]
                else int(m["day"])
                if m["day"]
                else PARTS[re.sub(r"[ -]+", " ", m["part"].lower())]
            )
        # Nobody can be in by the month after this one
        later = month <= today.month or bool(re.match(r"\s*(?:of\s+)?next year", text[m.end() :], re.I))
        found.append((_rank(m[0]) or 0, m.start(), f"{today.year + later}-{month:02d}"))
    if found:
        return min(found)[2]
    if (m := OF_NEXT.search(text)) and _rank(text[: m.start()]) is not None:
        return f"{today.year + 1}-{_month(m['month']):02d}"
    if (m := COMING.search(text)) and _rank(text[: m.start()]) in (0, 1):
        month = PARTS[(m["part"] or "start" if m["of"].lower() == "year" else m["of"]).lower()]
        return f"{today.year + (m['of'].lower() == 'year' or month - today.month < 4)}-{month:02d}"
    for m in AWAY.finditer(text):
        said, of = m["n1"] or m["n2"], (m["of1"] or m["of2"]).lower()
        count = int(said) if said.isdigit() else AHEAD[said.lower()]
        count = round(count / 30.4) if of[0] == "d" else count
        if 1 <= count <= 96 and _rank(text[: m.start()]) is not None:
            ahead = today.year * 12 + today.month - 1 + count
            return f"{ahead // 12}-{ahead % 12 + 1:02d}"
    return None


def _month(name: str) -> int:
    return MONTHS.index(name[:3].lower()) + 1


def _rank(before: str) -> int | None:
    """How likely a date is the one they have to be running by, from the words since the last comma or the last date. A
    date for something else, like the day they pick, is no answer at all."""
    said = re.split(r"(?<!\bocc)[.,;\n]\s|\n|\band\b", before[-90:], flags=re.I)[-1]
    if re.search(r"(?i)\b(?:construction|ground)", said):
        return None
    if MOVE_IN.search(said):
        return 0
    if OTHER_DAY.search(said):
        return None
    return 3 if LEASE_END.search(said) else 1 if WISHED.search(said) else 2


# ---------- what they would run ----------

# What each is called in a client's own words. The first of these that fits a whole sentence wins over a plain warehouse
WORK = {
    "coldstore": r"(?<!evaporative )(?<!swamp )(?<!water )\bcoolers?\b|cold[ -]?(?:storage|chain|store)|freezers?|refrigerat\w+|temperature[ -]controlled|cooler space|frozen(?! dessert)|(?<=, )cold(?=,)",
    "cells": r"batter(?:y|ies)(?! (?:charg|room|powered|operated|back))|\bcells\b|\bcell (?:manufactur|produc|assembl|plant|factory|maker)\w*|gigafactory|cathodes?|anodes?|energy storage (?:systems? )?(?:manufactur|assembl|production)\w*",
    "chips": r"semi-?conductors?|(?<!potato )(?<!tortilla )(?<!corn )(?<!kettle )(?<!wood )(?:computer |micro)?chips?\b|wafers?|(?<!metal )(?<!steel )\bfab\b(?! shop)|chip packaging",
    "food": r"\bfoods?\b|beverages?|baker(?:y|ies)|bottl(?:ing|er)|snacks?|meat|dairy|brewery|commissary|co-?pack\w*|kitchens?|coffee|sausages?|pizzas?|pasta|bread|cheese|poultry|seafood|\busda\b|cand(?:y|ies)\b|confection\w*|ice cream|frozen desserts?|(?:potato|tortilla|corn|kettle) chips?",
    "vehicles": r"automotive|(?<!guided )vehicles?|\bevs?\b(?! batter)|trucks? (?:assembl|manufactur|upfit|parts)\w*|parts for (?:trucks|cars|vans)|\bvans\b|automobiles?|\bfor cars\b|auto parts|car parts|auto suppliers?|tier (?:1|2|one|two) supplier|trailers? manufactur\w*",
    "electronics": r"electronics?|circuit boards?|surface[ -]mount|\bpcbs?\b|\bsmt\b|servers? (?:racks?|assembl\w+|integration|manufactur\w+|makers?|company)|contract manufactur\w+|sensors?|wire harness\w*|wiring harness\w*",
    "robotics": r"(?:robot(?:s|ics?)?|humanoids?|drones?|machines?|machinery|equipment)[ -]+(?:\w+[ -]+)?(?:manufactur\w*|makers?|builders?|company|co\b|startup|firm|production|assembl\w*|plant|factory)"
    r"|(?:build|mak|manufactur|assembl|produc)\w*\s+(?:of\s+)?(?:\w+\s+)?(?:robot(?:ic arm)?s?|robotics|humanoids?|drones?|machines|machinery|equipment)\b|(?-i:[A-Z]\w+ Robotics)\b|humanoid robots?",
    "metal": r"\bmetals?\b|machin(?:e shop|ing)|\bcnc\b|stamping|\bsteel\b|alumin(?:um|ium)|fabricat(?:ion|or|ors|ing)|weld\w+|foundry|extrusions?",
    "fulfillment": r"multi[- ]?(?:level|stor(?:y|ey))|mezzanines?|\bas/?rs\b|\ba[. ]s[. ]r[. ]s\b|storage (?:and|&) retrieval|autostore|several levels|amazon[ -]style",
}
STORAGE = re.compile(
    r"w(?:h)?are?hous\w*|distribution|fulfil\w*|e-?comm?(?:erce)?\b|\b3pl\b|logistics|\bamrs?\b|robot(?:ic)?s? pick\w*|parcel|sortation|goods[ -]to[ -]persons?"
    r"|\bpick(?:s|ing)?(?:,| and|/| &) ?pack|\b(?:pick|move|sort|carry|fetch)\w* (?:\w+ ){0,2}with (?:\w+ ){0,2}robots|(?:autonomous|mobile|picking|warehouse|storage) (?:mobile )?robots|locus|symbotic"
    r"|guided vehicles?|\bagvs?\b|robotics? (?:for|to) (?:\w+ )?(?:pick|mov|sort|stor|pack|fulfil)\w*|automate?d (?:storage|warehouse)|\bautomate?d dcs?\b|(?:autonomous|robot(?:ic)?) (?:forklifts?|storage)|\bsorters?\b|conveyors?|(?:cube|bin) storage|\bdcs?\b(?!\s*(?:power|volts?|fast|area|metro))",
    re.I,
)
WORK = {kind: re.compile(words, re.I) for kind, words in WORK.items()}
MAKES = re.compile(r"\b(?:mak(?:e|es|ing|er)|manufactur\w*|process\w*|produc\w*|plant|bak(?:e|es|ing))\b", re.I)
COLD_BUILDING = re.compile(
    r"\b(?:cold storage|freezer|refrigerated|frozen) (?:warehouse|building|facility|space|dc)\b", re.I
)
NOT_WORK = re.compile(
    r"\b(?:(?:near|close to|previous\w*|former\w*|ex|charg\w*|swap\w*)\b[ -]+(?:\w+[ -]+)?|(?:no|not)\b[ -]+(?:\w+[ -]+){0,2})\Z",
    re.I,
)


# "Birch Foods needs cold storage" is about cold storage
COMPANY = re.compile(
    r"(?m)(?:\b(?:[A-Z][\w&'’-]*,?[ \t]+){1,4}?(?:LLC|Inc|Co|Corp)?\.?[ \t]*(?=(?:needs|wants|seeks|requires|has|would|is|are)\b)"
    r"|^\W*(?:Client|Tenant|Company|User)[ \t]*:[ \t]*(?:[A-Z][\w&'’.-]*,?[ \t]*){1,5}$)"
)
ROLE = re.compile(
    r"\b(?:client|tenant|user|operator|manufacturer|maker|company|distributor|processor|producer|provider|3pl|plant)s?\W*\Z",
    re.I,
)
MADE_THERE = re.compile(r"\b(?:produc\w+|manufactur\w+|process\w+|assembl\w+|plant|factory)\b", re.I)


def kind_for(text: str) -> str | None:
    """The automation they ask for. What a company is called only counts when nothing else says it."""
    said = COMPANY.sub(lambda m: m[0] if ROLE.search(m[0]) else " ", text)
    kind = kind_in(said)
    if kind and (kind != "warehouse" or not MADE_THERE.search(said)):
        return kind
    return kind_in(text)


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
    kinds = {f[2] for f in found}
    if {"food", "coldstore"} <= kinds and COLD_BUILDING.search(text):
        return "coldstore"
    if {"food", "coldstore"} <= kinds and MAKES.search(text):  # a plant with a freezer in it
        return "food"
    if len(kinds) > 1:  # welding is how they make something, and what they make says more
        found = [f for f in found if f[2] != "metal"]
    if found:
        return min(found)[2]
    return "warehouse" if stored else None


# ---------- where ----------

CUE = re.compile(
    r"(?:\b(?:in|near|nr\.?|around|outside(?: of)?|close to|surrounding|minutes (?:of|from)|miles (?:of|from)|(?:north|south|east|west) of|serving|toward|across|throughout)"
    r"|\b(?:locations?|markets?|submarkets?|regions?|areas?|target|geograph\w+|city|cities|states?|where|preferred|ideally|looking at|consider\w*)\b\s*[:=–-]?"
    rf"|\d\s*k?\s*{FEET}"
    r"|\b(?:relocat|mov|expand)\w*\b[^.;\n]{0,40}\bto\b"
    r"|\b(?:greater|metro|downtown|north(?:ern)?|south(?:ern)?|east(?:ern)?|west(?:ern)?|central|suburban))"
    r"\s*(?:the\s+)?(?:(?:greater|metro|downtown|suburban|north(?:ern)?|south(?:ern)?|east(?:ern)?|west(?:ern)?|central|immediate)\s+)*\Z",
    re.I,
)
# Where they are from isn't where they are going, and neither is what they are closing or have ruled out
HOME = re.compile(
    r"\b(?:based|headquarter\w*|hq\w*|home|(?<!of )offices?|located|from|out of|founded|existing\W+\w+|current\w*(?:\W+\w+){0,3}|leaving"
    r"|ship\w* (?:to|from)|customers|(?:looked|been) at|toured|visited|conference|trade show)"
    r"(?:['’]?d)?\s*(?:in|at|near|is|to)?\s*:?\s*(?:the\s+)?\Z",
    re.I,
)
RULED_OUT = re.compile(
    r"\b(?:not|never|except|besides|rul(?:ed|es|ing) out|passed on|against|licensed|no interest|anywhere but|instead of)\s*(?:in|at|near|is|to)?\s*:?\s*(?:the\s+)?\Z",
    re.I,
)
# A town is part of a longer name with one of these behind it: "Hudson Valley", "Bedford Park"
LONGER = re.compile(
    r"\s+(?:Park|Township|Valley|Heights|Hills|Beach|Springs|Lakes?|Grove|Creek|Mills|Falls|City|County|Island|Point|Ridge|Junction|Harbor|Village|Station|[Ss]ubmarket)\b"
)
SIDES = re.compile(r"(?:upstate|central|(?:north|south)?(?:east|west)?(?:ern)?) (.+)")
# "Currently in 40,000 SF in San Jose", "closing its plant in Dallas", "our lease in Newark"
THERE_NOW = re.compile(
    r"\b(?:current(?:ly)?|existing|now (?:in|at|occup\w+)|lease (?:expires|is up)|outgr[eo]w\w*|bust\w* out of|subleas(?:e|es|ing)|clos(?:es?|ing)|shutting|leaving)\b"
    rf"(?:(?!\b(?:to|{MEANT}\w*)\b)[^.;\n])*\Z"
    r"|\bSF lease (?:in|at)\s+\Z|\b(?:our|their|its|his|her)\s+(?:[\w-]+\s+){0,3}?(?:lease|shop|plant|building|facility|warehouse|factory|headquarters|hq|site)\s+(?:is\s+)?(?:in|at|near)"
    r"\s+(?:the\s+)?\Z",
    re.I,
)
STAY = re.compile(
    r"\b(?:near ?by|stay\w*|same (?:area|market|town|city)|close by|more than \d+ (?:minutes|miles|min|mi) (?:from|of)|won['’]?t leave|(?:do not|don['’]?t) want to leave)\b",
    re.I,
)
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
# Words behind "in" that are close to the name of a big town
COMMON = {
    "center",
    "corner",
    "central",
    "county",
    "downtown",
    "excess",
    "general",
    "industrial",
    "manufacturing",
    "process",
    "production",
    "spring",
    "storage",
}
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
IN = re.compile(r"\b(?:(?:in|near|around)\s+|(?:where|locations?|markets?|areas?|cit(?:y|ies)|states?)\s*:\s*)\Z", re.I)
SAID_ALONE = re.compile(r"\s*(?:[.,;:?!)\n]|\Z|(?:with|for|by|at|and|or|w)\b)", re.I)
# "Chicago - I-55 corridor (Bolingbrook, Romeoville" and "Hialeah or Medley": a small town beside the last place
BESIDE = re.compile(
    r"(?:[\s,;/&():–—-]|\b(?:or|and|metro|area|county|market|region|corridor|submarkets?|prefer\w*|ideally|especially|specifically|like|such as|in|the|around"
    r"|near|maybe|either|side|I-?\d+)\b)*",
    re.I,
)
IN_BRACKETS = re.compile(r"\([^()\n]{0,60}\Z")
PICKED = re.compile(
    r"\b(?:specifically|especially|ideally|prefer\w*|particularly)\W+(?:in |near |around )?(?:the )?\Z", re.I
)
BIG = 100_000  # people: a town this big is meant as a place wherever it stands
NAME = r"[A-Z][a-z]+(?: [A-Z][a-z]+)?"
WORD = re.compile(r"[A-Za-z]+(?:[.'’][A-Za-z]+)*")
EXTRA = ("next", "stated", "early", "address", "picked")  # what is only known while reading
BY_SIDE = {plain(r): r for r in REGIONS}
LINE = re.compile(r"(?:\A|\n)[^\w\n]*\Z")


def places_in(text: str, places: Places, wanted: int = 0) -> list[dict]:
    """The places they named: first the ones behind the word that says they want something, which ends at `wanted`. Several
    states in a row are one place to look, and so is a town with its state."""
    words, out, there, now, i, last, maybe = [*WORD.finditer(text)], [], [], [], 0, None, None
    gone, gone_for_good = None, False  # where the last place ended that isn't one they want
    lower = text == text.lower()
    states = {plain(s["name"]): s for s in places.states}
    codes = {s["id"]: s for s in places.states}
    while i < len(words):
        start = words[i].start()
        before = text[max(0, start - 70) : start]
        joined = bool(last and BETWEEN.fullmatch(text[last:start]))
        cue = joined or bool(CUE.search(before))
        got = _place(text, words, i, cue, lower, places, states, codes, joined or bool(IN.search(before)))
        if not lower and (out or there) and last and (BESIDE.fullmatch(text[last:start]) or IN_BRACKETS.search(before)):
            got = _beside(text, words, i, (out or there)[-1], got, places) or got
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
            if there_now and there_now.re is THERE_NOW and STRAIGHT.search(since[: there_now.start()]):
                there_now = None  # "need 100,000 SF now in Reno"
            # The "West Valley" in "Phoenix (West Valley)" is a part of Phoenix
            inside = last and re.fullmatch(r"\s*\(?\s*(?:the\s+)?", text[last:start])
            if inside and places.market(text[start:end]):
                continue
            ruled = RULED_OUT.search(text[max(0, start - 70) : start])
            with_it = gone and not joined and BETWEEN.fullmatch(text[gone:start])  # "licensed in Florida and Georgia"
            if ruled or with_it and gone_for_good:  # not there at all
                gone, gone_for_good = end, True
                continue
            address = bool(_streets(since))
            if there_now or with_it or FROM_THERE.match(text, end) or address:
                its, gone, gone_for_good = now, end, False
            stated = "," in text[start:end] or n > 1 and place["label"][-2:] in text[start:end]
            last = end if its is not now else last
            if stated and place["kind"] == "town" and its is out:  # "Cranbury, Monroe or South Brunswick, NJ"
                _same_state(text[:start], place["label"][-2:], out, places)
            if place["label"] not in {p["label"] for p in its}:
                its.append(
                    {
                        **place,
                        "next": joined,
                        "stated": stated,
                        "early": start < wanted,
                        "address": address,
                        "picked": bool(PICKED.search(before)),
                    }
                )
            elif start >= wanted:  # a subject line named it first
                next(p for p in its if p["label"] == place["label"])["early"] = False
        i, maybe = i + n, None
    found = out or there or (now if STAY.search(text) else [])
    if not found:  # all they said is where they are now
        return [{k: v for k, v in p.items() if k not in EXTRA} | {"now": True} for p in now if not p["address"]]
    found = sorted(_neighbors(found, places), key=lambda p: p["early"])
    # In "Texas, and specifically Fort Worth" the town says more than its state
    if found[0]["kind"] in ("state", "region") and any(
        p["picked"] and p["label"][-2:] in found[0]["states"] for p in found[1:]
    ):
        found.append(found.pop(0))
    return _together(found, places)


ROW = re.compile(r"((?:[A-Z][a-z]+(?: [A-Z][a-z]+)?, ){1,4}[A-Z][a-z]+(?: [A-Z][a-z]+)?),? (?:or|and|&) \Z")


def _same_state(before: str, state: str, out: list[dict], places: Places) -> None:
    """The towns in a row in front of the one that has the state are in that state too."""
    if not (row := ROW.search(before)):
        return
    names = [plain(name) for name in row[1].split(", ")]
    its = [next(iter(places.named(n, state) or places.named(f"{n} township", state)), None) for n in names]
    if all(its):
        same = lambda p: p["kind"] == "town" and plain(p["label"][:-4]).removesuffix(" township") in names
        out[:] = [p for p in out if not same(p)]
        flags = {"next": False, "stated": True, "early": False, "address": False, "picked": False}
        out += [places._town(t, t[6]) | flags for t in its]


def _beside(text, words, i, there: dict, got, places: Places) -> tuple[dict, int] | None:
    """The town next to the last place they named, when no other one is as likely: Concord, NC after "Charlotte metro,
    prefer", and Medley after "Hialeah or"."""
    for n in range(min(3, len(words) - i), 0, -1):
        run = words[i : i + n]
        said, end = text[run[0].start() : run[-1].end()], run[-1].end()
        name = plain(said)
        if got and n < got[1] or len(name) < 4 or name in WORDY | COMMON or re.search(r"[^\w\s.'’-]", said):
            continue
        if not all(w[0][0].isupper() for w in run) or re.match(r",? [A-Z]{2}\b", text[end:]) or LONGER.match(text, end):
            continue
        if not (town := places.beside(name, there)):
            continue
        if not got or got[0]["kind"] == "town" and _likelier(town, got[0], places):
            return places._town(town, town[6]), n
    return None


def _likelier(town: tuple, other: dict, places: Places) -> bool:
    """Whether the town close by is meant and not the bigger one of that name far away. Nobody means Cleveland, TX by
    "Houston or Cleveland"."""
    its = places.named(plain(other["label"][:-4]), other["label"][-2:])
    return town[2] != other["label"][-2:] and (town[5] >= BIG or bool(its) and its[0][5] < 1.5 * BIG)


def _place(text, words, i, cue, lower, places, states, codes, sure=False) -> tuple[dict, int] | None:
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
        if name in states and capital and _row_of_states(text[end:], states):
            return places._area("state", states[name]["name"], "State", [states[name]]), n
        behind = re.match(r",?\s+([A-Z]{2})\b", text[end:])  # West Valley, UT isn't the one of Phoenix
        if (market := places.market(name)) and not (
            behind and behind[1] in codes and behind[1] != market["label"][-2:]
        ):
            return market, n
        if n > 1 and name not in states and (side := SIDES.fullmatch(name)) and side[1] in states and (capital or cue):
            return places._area("state", states[side[1]]["name"], "State", [states[side[1]]]), n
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
                if state and cue and name not in states and said not in codes and all(w[0][0].isupper() for w in run):
                    if any(places.named(plain(text[w.start() : end]), state) for w in run[1:]):
                        return None  # "Downtown Reno, NV": the town starts at a later word
                    # A town the map doesn't have, and not one of that name somewhere else
                    wrong = n == 1 and _misspelled(text, words, i, places, states, codes)
                    return wrong or (places._area("state", codes[state]["name"], "State", [codes[state]]), n + more)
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
        if name.endswith(" county") and (cue or capital and said[-6] == "C"):
            if c := _county(places, name):
                return c, n
        if name in WORDY and not (sure and capital and SAID_ALONE.match(text, end)):
            continue
        if len(name) < 4 or not (capital or cue and lower) or LONGER.match(text, end):
            continue
        found = places.named(name, whole=n == 1 or " " in name)
        if not found and cue and capital and (busy := places.full_of_docks(name)):
            return places._town(busy[0], busy[0][6]), n
        if (
            found
            and (found[0][5] >= BIG or cue and found[0][5] >= KNOWN_TOWN)
            and plain(found[0][1]).startswith(name[:4])
        ):
            return places._town(found[0], f"{found[0][5]:,} people"), n
    return _misspelled(text, words, i, places, states, codes) if cue and len(first[0]) > 5 else None


def _row_of_states(behind: str, states: dict) -> bool:
    """Whether two more states follow: "Michigan, Indiana or Ohio". Michigan City is in Indiana, and Delaware in Ohio."""
    m = re.match(rf"\s*,\s*({NAME})\s*(?:,\s*(?:or|and)?|/|\bor\b|\band\b)\s*({NAME})", behind)
    return bool(m) and all(plain(m[k]) in states or plain(m[k].split()[0]) in states for k in (1, 2))


def _misspelled(text, words, i, places, states, codes) -> tuple[dict, int] | None:
    """ "Pheonix" or "Hunstville AL": a big town, or any town with its state, when no town is called what they typed."""
    first, state, n = words[i], "", 1
    if first[0].lower() in COMMON or places.named(plain(first[0]), whole=False) or plain(first[0]) in states:
        return None
    if i + 1 < len(words) and re.fullmatch(r",?\s+", text[first.end() : words[i + 1].start()]):
        then = words[i + 1][0]
        state = then if then in codes else states.get(plain(then), {}).get("id", "")
        n += bool(state)
    known = {t[0] for t in places.towns if (t[2] == state if state else t[5] >= BIG)}
    if near := closest(plain(first[0]), known):
        town = places.named(near[0], state)[0]
        return places._town(town, f"{town[5]:,} people"), n
    return None


def _los_angeles(text, words, i, cue, lower, places) -> tuple[dict, int] | None:
    """LA is the city, unless it stands behind a town: "Baton Rouge, LA" never gets here."""
    then = words[i + 1][0].lower() if i + 1 < len(words) else ""
    if then == "county" and (c := _county(places, "los angeles county", "CA")):
        return c, 2
    alone = not then or then in ("area", "or", "and", "with", "metro", "basin") or text[words[i].end()] in ",.;/\n"
    town = re.search(r"([A-Za-z.]+(?: [A-Za-z.]+)?),\s*\Z", text[: words[i].start()])
    of_louisiana = town and any(places.named(plain(t), "LA") for t in (town[1], town[1].split()[-1]))
    if lower and not (cue and alone) or of_louisiana and not cue:
        return None
    town = places.named("los angeles", "CA")[0]
    return places._town(town, f"{town[5]:,} people"), 1


def _neighbors(found: list[dict], places: Places) -> list[dict]:
    """In "Columbia or Charleston, SC" both are in South Carolina: a town without its state shares the one of the town
    it's joined to, when there is one of that name."""
    towns = [p for p in found if p["kind"] == "town"]
    most, times = Counter(p["label"][-2:] for p in towns).most_common(1)[0] if towns else ("", 0)
    for p in towns if times > 1 else []:  # "Fremont, Newark or Hayward"
        if not p["stated"] and p["label"][-2:] != most and (its := places.named(plain(p["label"][:-4]), most)):
            p |= places._town(its[0], f"{its[0][5]:,} people")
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
    return [{k: v for k, v in p.items() if k not in EXTRA} for p in found]


# ---------- the whole message ----------


def read(text: str, places: Places, today: date | None = None) -> dict | None:
    """What a client needs, or nothing when the text isn't about that: a listing, or a building with its address."""
    parts = [_plainer(HELLO.sub(" ", HEADER.sub("", _sent(p)))) for p in messages(_tight(text))]
    for signed in (SIGNED, OFFICE):
        parts = [p[: s.start()] if (s := signed.search(p)) and s.start() > 40 else p for p in parts]
    if any(_a_building(said, WANTED.search(said)) for said in parts):
        return None
    newer = {}  # what a reply on top sets right: "make it 2,000 amps, not 1,600"
    for said in _whole(list(map(_unasked, parts))):
        wanted, note = WANTED.search(said), None
        if not wanted and not _a_form(said) and not _short(said, places):
            note = _a_note(said, places)
            if note is None:
                newer = _corrected(said) | newer
                continue
        if SELLING.search(said) or _about_one(said):
            continue
        end = wanted.end() if wanted else note or 0
        offered = lambda s: OFFERED.findall(ASKED_FOR.sub(" ", EITHER.sub(" ", s)))
        if wanted and offered(said[: wanted.start()]) or len(offered(said)) > 1:
            continue
        # What stands behind "need" counts before what stands in front of it, which is often what they have today
        size, powers, where = size_in(said[end:]), powers_in(said), places_in(said, places, end)
        # Where they are today is no answer to where they want to be, but it may be a hint
        near = [p for p in where if p.pop("now", False)]
        where = [] if near else where
        if _another(powers, end, bool(size), where):
            continue
        size = size or size_in(said)
        power = min([p for p in powers if p[1] >= end] or powers, default=(0, 0, None))[2]
        land = None if size else ACRES.search(said)
        if land:  # the plant that fits on that much of it
            acres = number(land["n"])
            size = (int(round(acres * SQFT_PER_ACRE * BUILDING_SHARE, -4)),) * 2
        kind = kind_for(said)
        if (
            (size or power or land)
            and (where or near or size and power)
            or (power or where and kind)
            and SPACE.search(said)
        ):
            size, power = newer.get("size", size), newer.get("power", power)
            return {
                "kind": kind,
                "sqft": size and size[0],
                "most": size[1] if size and size[1] > size[0] else None,
                "wants": power,
                "by": month_in(said, today),
                "where": where[0] if where else None,
                "also": near[:3] or where[1:4],
                "land": bool(land),
                "abroad": not where and any(abroad(m[1]) for m in ELSEWHERE.finditer(said)),
            }
        newer = _corrected(said) | newer
    return None


SET_RIGHT = re.compile(
    r"\b(?:make (?:it|that)|not \d|instead|chang\w+|correct(?:ion|ed)?|(?:now|actually) (?:they |we |he |she )?(?:want|need|say)s?|now (?:it['’]s|at))\b",
    re.I,
)


def _corrected(said: str) -> dict:
    """The size and the power in a short reply that sets the older message below it right."""
    if not SET_RIGHT.search(said):
        return {}
    size, powers = size_in(said), powers_in(said)
    return ({"size": size} if size else {}) | ({"power": min(powers)[2]} if powers else {})


def _whole(parts: list[str]):
    """The messages of a chain, the newest first, and then a short one as a whole: "85k. Little Rock" can stand over the
    question it answers, and the rest under it."""
    yield from parts
    if len(parts) > 1 and sum(map(len, parts)) < 600:
        yield "\n".join(parts)


# "Looking for a cold storage building in Allentown" needs no number to be one
SPACE = re.compile(
    rf"\b{WHO}\b[^.\n]{{0,60}}?\b{NEED}\s+(?:an?|some|more|new)\s+(?:[\w-]+\s+){{0,4}}(?:building|space|site|warehouse|facility|plant)\b",
    re.I,
)
NEED_SIZE = re.compile(rf"\b{NEED}\b[^.?!\n]{{0,40}}{SIZE.pattern}", re.I)
# A form has a line for where and one for when
ASKS = re.compile(
    r"(?im)^\W*(where|when|(?:[\w.]+ ){1,2}(?:required|needed)|(?:required|needed|wanted) by|start of production|start date|move[ -]?in(?: date)?"
    r"|timing|time(?:line|frame)|target \w+|state\(?s\)?|cit(?:y|ies)/states?)\b[)\s]*:"
)
FOR_WHOM = re.compile(r"(?im)^\W*(?:who|tenant|client|company|product|user|use|industry)\s*:")
MIN_MAX = re.compile(
    rf"(?i)\bmin\w*\.? ({FEET}|size)\s*:\s*({N}\s*k?)\s*\n\W*max\w*\.? (?:{FEET}|size)\s*:\s*({N}\s*k?)"
)


def _unasked(said: str) -> str:
    """Without "let me know how much power each building has", which is what they'd like to know and not what they need.
    A question about one building stays, since then all of it is about that one."""
    for m in reversed([*ASKED.finditer(said)]):
        start = max([s.end() for s in re.finditer(r"[.?!]\s|\n", said[: m.start()])], default=0)
        stop = re.search(r"[.?!](?=\s|\Z)|\n|\Z", said[m.end() :])
        its = said[start : m.end() + stop.end()]
        if (
            ABOUT_ONE.search(its)
            or STREET.search(its)
            or WANTED.search(its)
            and (SIZE.search(its) or POWER.search(its))
        ):
            continue
        said = said[:start] + said[m.end() + stop.end() :]
    return said


def _tight(text: str) -> str:
    """One blank where there are many, and one empty line. A sheet ends in hundreds of empty rows, and patterns that
    allow for blanks take very long on those. The same goes for a row of dots."""
    text = re.sub(r"([^\w\s])\1{3,}", r"\1\1\1", text)  # "Size ........ 40,000"
    text = re.sub(r"[^\S\n]+", lambda m: "\t" if "\t" in m[0] else " ", text)
    return re.sub(r"(?:[^\S\n]?\n){3,}", "\n\n", text)


def _sent(said: str) -> str:
    """Without the date in the lines about who sent it to whom."""
    of_mail = lambda m: re.search(r"(?im)^[ \t>]*(?:from|sent|to)[ \t]*:", m[0])
    return HEADERS.sub(lambda m: re.sub(r"(?im)^[ \t>]*date[ \t]*:[^\n]*", "", m[0]) if of_mail(m) else m[0], said)


METRIC = re.compile(
    rf"(?<![\d.,])(?<!\d )(?P<low>\d{{1,3}}(?:[., ]\d{{3}}){{1,2}}|\d{{3,6}})(?:{TO}(?P<high>\d{{1,3}}(?:[., ]\d{{3}}){{1,2}}|\d{{3,6}}))?\s*(?:{METERS}|qm\b)(?!\w)"
    rf"(?!\s*[(/=,]?\s*(?:approx\w*\.?|about|or|~)?\s*[\d,]{{5,}}\s*{FEET})",  # unless they say it in feet too
    re.I,
)


SIDE_OF = {"N": "Northern ", "S": "Southern ", "C": "Central "}


def _in_feet(m: re.Match) -> str:
    """ "8.000 m2", with a dot for the thousands as in Europe, is 86,111 SF."""
    ends = [round(int(re.sub(r"\D", "", n)) * SQFT_IN_SQM) for n in (m["low"], m["high"]) if n]
    return " to ".join(f"{n:,}" for n in ends) + " SF"


def _plainer(said: str) -> str:
    """Numbers in digits and square feet, the numbers and dashes of a list off its lines, and questions with their answers
    on the next line, or the least and the most on two lines, as one line each."""
    said = METRIC.sub(_in_feet, spoken.digits(said))
    said = re.sub(r"(?m)(^|[\t|;])( ?\d{2,3},\d{3})(?= ?(?:[\t|;]|$))", r"\1\2 SF", said)  # a size alone in its cell
    said = re.sub(r"(?i)\b(\d)\.(\d{3})(?=\s*(?:kva|kw|a|amps?)\b)", r"\1,\2", said)
    said = re.sub(r"\b([NSC])\.? ?(?=(?:NJ|PA|FL|TX|CA|IN|OH|VA|IL)\b)", lambda m: SIDE_OF[m[1]], said)
    said = re.sub(r"(?m)^([ \t>]*)\(?\d{1,2}[).][ \t]+(?=\S)", r"\1", said)  # "5) 4,000 amps"
    said = re.sub(r"(?m)^([ \t>]*)[-–—*•]+[ \t]*(?=\d)", r"\1", said)  # "-1,600A"
    if re.search(r"(?im)^\W*q(?:uestion)?\s*\d*\s*[:.)]", said):
        said = re.sub(r"\?[ \t]*\n+[ \t]*(?:a(?:nswer)?\s*\d*\s*[:.)])?[ \t]*", ": ", said, flags=re.I)
    said = re.sub(r"(?m)^[ \t]*>[^\n]*\?[ \t]*$", "", said)  # the question somebody answers
    said = re.sub(
        rf"(?i)\bmin\w*\.?(?: of)? ({N}\s*k?) ?(?:{FEET})?,? (?:and |to )?(?:a )?max\w*\.?(?: of)? (?=\d)",
        r"\1 to ",
        said,
    )
    return MIN_MAX.sub(r"\1: \2 to \3", said)


def _about_one(said: str) -> bool:
    """Whether it asks for the power of some building, and doesn't say what size they need in the same breath."""
    m = ASKED.search(said)
    return bool(m) and not (NEED_SIZE.search(said[: m.start()][-160:]))


def _a_form(said: str) -> bool:
    asks = {m[1].lower() for m in ASKS.finditer(said)}
    return (
        len(asks) > 1
        or bool(asks and FOR_WHOM.search(said))
        or len(re.findall(r"(?i)\bdo you need\b[^\n]{0,20}:", said)) > 1
    )


ACRES = re.compile(rf"(?<![\d.,])(?P<n>{N})\s*(?:\+/?-?|-)?\s*acres?\b", re.I)
ELSEWHERE = re.compile(
    r"\b(?:in|near|around|outside|area:|location:)\s+([A-Z][A-Za-z.]*(?: [A-Z][a-z]+)*(?:, ?[A-Z][A-Za-z]+)?)"
)
# "1 drive-in", "a 185 foot truck court" and "2 miles of the highway" only look like an address
NO_STREET = re.compile(
    r"\b(?:truck court|\d+\s+drive[ -]?ins?|drive-ins?|drive ins|drive in (?:door|dock|bay)s?|miles?|minutes?|docks?|feet|foot|ft)\b",
    re.I,
)


def _streets(said: str) -> list[re.Match]:
    return [m for m in STREET.finditer(said) if not NO_STREET.search(said[m.start() : m.end() + 9])]


def _a_building(said: str, wanted: re.Match | None) -> bool:
    """Whether it gives an address and then says something about it. The one under a name at the end is an office, and the
    one they toured before they went on looking is not what they need."""
    if not (streets := _streets(said)):
        return False
    start, end = streets[0].end(), len(said)
    if (
        wanted and wanted.start() > start and "?" in said[start : wanted.start()]
    ):  # "Does it have enough? They need ..."
        return True
    if wanted and wanted.start() > start and SIZE.search(said, wanted.end()):
        end = wanted.start()
    return bool(SIZE.search(said, start, end) or POWER.search(said, start, end))


# The small words of a line like "Phoenix, 200k SF with 4,000 amps"
SMALL = re.compile(
    r"\b(?:in|near|around|outside|of|by|with|w|and|at|about|up to|min(?:imum)?|the|area|metro|market|industrial|space|building|manufacturing|phase|ph|power|service|north|south|east|west|side|valley|submarket|robots?|robotics|automation|automated|for|an?|clients?|tenant|user|shop|lease|to lease|anywhere|plant|facility|site|start|use|\d)\b",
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
    rest = re.sub(r"(?i),\s*q[1-4]\W*\Z", " ", rest)
    for known in (DAY, VOLTS, ACRES, SIZE, SIZED, POWER, STORAGE, *WORK.values()):
        rest = known.sub(" ", rest)
    town = re.sub(r"[^A-Za-z.'’ -]+", " ", SMALL.sub(" ", rest)).strip(" .-")
    town = re.sub(r"\s+", " ", town)
    if not town:
        return False
    name, state = places.split_state(f" {plain(town)}")
    return bool(state and not name or places.market(town) or places.named(name.strip(), state or ""))


# What nobody writes in a note on a client: it's about a building, a deal that is done, or the news
NO_NOTE = re.compile(
    r"\b(?:availab\w+|vacan\w+|sub-?leas\w+|list(?:ed|ings?)|leas(?:ed|ing)|signed|sold|closed|built|deliver(?:ed|s)?|renew\w*|divisible|asking|landlords?|sellers?|premises|suite|unit|vacate|flyer"
    r"|brochure|property|portfolio|zoned|developers?|absorption|average|comps|market report|billion|announced?|utility|roof|panels?|loi|invoice|attached|permits?|tours?|tenants|users|rent)\b"
    r"|\bfor (?:sub-?)?(?:lease|sale)\b|\bnow (?:pre-?)?leasing\b|\bowners?\b(?!\s*:|[- /](?:user|occup))|\A\W*owner\b|\b(?:the|this|that|your|our|my|its) (?:[\w,]+ ){0,3}(?:building|space|site|warehouse|facility|plant)\b|\bwe (?:have|own)\b[^.\n]{0,30}\b(?:building|space|warehouse)s?\b"
    r"|\b(?:building|space|site|warehouse|facility|it) (?:has|had|is|was)\b|\b(?:ideal|perfect|great|suitable) for\b|\b(?:who|what|how|why|where|can|does|did|is|are|do)\b[^.\n]*\?"
    r"|(?m:^\d{1,6} [A-Z][a-z]+)|(?-i:\b(?:Cent(?:er|re)|Park|Plaza|Campus|Building [A-Z\d]+|Phase [A-Z\d]+)\b)",
    re.I,
)
# What a building has no use for: who it's about, and what they would put in
ABOUT_WHOM = re.compile(
    r"\b(?:clients?|tenant|prospect|lead|buyer|user|rep|co\.?|company|3pl|robot\w*|humanoids?|amrs?|agvs?|a\W?s\W?r\W?s|automat\w+|goods[ -]to[ -]person|they(?! will)|want|move|start|sop)\b",
    re.I,
)


OR = re.compile(r"\b(?:or|and)\b|[/&(|]", re.I)


def _a_note(said: str, places: Places) -> int | None:
    """Where a note on a client starts, when it never says that they need it: "Tenant rep: 120k SF Tampa, 2,000 amps, Q1
    2028", or a row of a table. A size, amps and a town alone could be those of a building, so it takes one more thing."""
    starts = [0, *(m.end() for m in re.finditer(r"\n\s*\n", said))] if len(said) > 600 else [0]
    for start, stop in zip(starts, [*starts[1:], len(said)]):
        note = said[start:stop].strip()
        if len(note) > 600 or NO_NOTE.search(note) or OFFERED.search(note) or _streets(note):
            continue
        size, power = size_in(note), powers_in(note)
        if not (size or power) or len({p[2].full for p in power}) > 2 or len(SIZE.findall(note)) > 2:
            continue
        month, where = month_in(note), places_in(note, places)
        more = (month, ABOUT_WHOM.search(note), size and size[0] < size[1], len(where) > 1 and OR.search(note))
        if where and any(more) and sum(map(bool, (size, power, month, kind_for(note)))) > 1:
            return start
    return None


def _another(powers: list, end: int, size: bool, where: list) -> bool:
    """Whether the amps of a building are in it too: "It has 1,200 amps. My client needs 3,000 amps". A message that names
    no place either and has two numbers of amps is most likely about a building someone knows."""
    before, after = ({round(p[2].amps) for p in powers if (p[1] < end) == b} for b in (True, False))
    if not where:
        return len(before | after) > 1
    return bool(before and after and before != after) and not (size and after)
