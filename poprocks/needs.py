"""Reads what a client wrote they are looking for: how big, how much power, by when, where, and what they would run.
"Need 150-200k SF near Phoenix, 4,000 amps at 480V, running by Q3 2027". Only plain rules, like for a listing. What the
message doesn't say stays empty, and it is a person who checks the rest, so nothing here has to guess."""

from __future__ import annotations

import re
from datetime import date

from poprocks import service
from poprocks.listing import FEET, STREET, WORDS, messages, number
from poprocks.places import KNOWN_TOWN, REGIONS, Places, abroad, plain

N = r"\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?"
TO = r"\s*(?:-|–|—|to|and|or)\s*(?:up to\s*)?"

# ---------- whether it is one ----------

WHO = r"(?:client|tenant|customer|user|occupier|company|manufacturer|operator|group|firm|they|we|i)"
WANTED = re.compile(
    rf"\b(?:requirements?\b(?!\s+(?:for|of)\s+(?:the\s+)?(?:lease|tenants?))|in (?:search|need) of|in the market for|on the hunt for|space (?:needs?|search|wanted)"
    rf"|(?:is|are|we're|they're|am|i'm|be|still|actively|currently)\s+(?:\w+\s+){{0,2}}?(?:looking (?:for|to)|seeking|searching for|after)"
    rf"|\A\W*(?:\w+\W+){{0,3}}?(?:looking (?:for|to)|seeking|searching for|needs?|needed|wanted|wants?|iso)\b"
    rf"|{WHO}\b[^.\n]{{0,60}}?\b(?:needs?|wants?|requires?|seeks?|looking (?:for|to)|seeking|would (?:like|need|want))"
    r"|(?:size|space|square feet|power|area|location) (?:needed|required|wanted|desired)"
    r"|do you (?:have|know of) (?:any|some)|anything (?:in|near|around|that)|what do you have)\b",
    re.I,
)
# "200k SF near Phoenix, 4,000 amps" and nothing more is a search too
SHORT = re.compile(
    rf"\s*(?:about |around |~|±)?(?:{N})\s*k?(?:{TO}(?:{N})\s*k?)?\s*\+?\s*{FEET}(?:(?!\bavailable\b|\blease\b|\bsale\b|\bvacant\b)[^\n]){{0,30}}\b(?:in|near|around)\b(?! an? )[^\n]{{0,80}}\s*",
    re.I,
)
# What only somebody who has a building would write
OFFERED = re.compile(
    r"\bfor (?:sub-?)?(?:lease|sale|rent)\b|\bavailable (?:now|immediately|for|space|sf)\b|\basking (?:rent|price)\b|\bnow leasing\b"
    r"|\bproperty (?:highlights|features|overview|description)\b|\bbuilding (?:highlights|features|size)\b",
    re.I,
)
SIGNED = re.compile(
    r"(?im)^[ \t>]*(?:thanks(?: (?:so much|again|in advance|for\b[^\n]*))?|thank you[^\n]{0,30}|many thanks|best(?: regards| wishes)?|(?:kind |warm )?regards|cheers"
    r"|sincerely|talk soon|sent from my \w+)[ \t]*[,.!–-]*[ \t]*$"
)
HEADER = re.compile(
    r"(?im)^[ \t>]*(?:from|sent|date|to|cc|bcc|reply-to)[ \t]*:[^\n]*$|^[ \t>]*on [^\n]{6,90}wrote:[ \t]*$"
)

# What they have today, or may want some day, isn't what they need
TODAY = re.compile(
    r"\b(?:current(?:ly)?|existing|today|now (?:in|at|occup\w+)|occup(?:y|ies|ying)|outgr[eo]w\w*|moving (?:out of|from)|coming from|leaving"
    r"|(?:expir|renew)\w+|expan(?:d|sion)\w*|grow(?:th)? (?:to|into)|option|phase (?:2|ii|two)|future|later|eventually|mezz\w*|offices?(?: of)?"
    r"|includ(?:es|ing)|yard|no more than|not? |up to an additional|another)\b[^.;\n]{0,28}\Z",
    re.I,
)
SIDE_ROOM = re.compile(
    r"\s*(?:of\s+)?(?:office|mezz\w*|yard|expansion|expandable|parking|outdoor|showroom|lab)\b", re.I
)


# ---------- how big and how much power ----------

SIZE = re.compile(
    rf"(?<![\d.,$])(?P<low>{N})\s*(?P<lk>k|m|million)?\s*(?:{FEET}\.?)?(?:{TO}(?P<high>{N})\s*(?P<hk>k|m|million)?)?\s*(?:\+/-|±|\+)?\s*(?:-\s*)?(?:{FEET})\b",
    re.I,
)
# "175,000 feet", "Size: 150,000 to 200,000" and "150-200k", with no unit or a short one
SIZED = re.compile(
    rf"(?<![\d.,$])(?P<low4>[1-9]\d{{1,2}},?000|[1-9]\d{{1,2}}(?=\s*k))\s*(?P<lk4>k)?(?:{TO}(?P<high4>[1-9]\d{{1,2}},?000|[1-9]\d{{1,2}}(?=\s*k))\s*(?P<hk4>k)?)?\s*(?:feet|ft|foot|')"
    rf"|\b(?:size|square footage|sq(?:uare)? f(?:ee)?t|sf|space|building)\b[^\d\n]{{0,20}}?(?P<low>{N})\s*(?P<lk>k)?(?:{TO}(?P<high>{N})\s*(?P<hk>k)?)?(?![\d,.]*\d|\s*(?:amps?|a\b|mw|kva|v\b|volts?|ft|feet|['’%]|acres?|docks?|/))"
    rf"|(?<![\d.,$/-])(?P<low2>\d{{2,3}})\s*(?P<lk2>k)?{TO}(?P<high2>\d{{2,3}})\s*(?P<hk2>k)\b(?!\s*(?:amps?|a\b|k?w\b|k?va?\b))"
    rf"|(?<![\d.,$/-])(?P<low3>\d{{2,3}})(?P<lk3>k)\b(?!\s*(?:amps?|a\b|k?w\b|k?va?\b|lbs?|pallets?|units?|people|employees))",
    re.I,
)
COUNT = r"(?:\(?(?P<times>\d|one|two|three|four|dual|twin)\)?\s*(?:x|×|@|at|of|services? of)?\s*)?"
POWER = re.compile(
    rf"(?<![\w.,$/-]){COUNT}(?<![\d.,])(?P<low>{N})\s*(?P<lk>k)?(?:{TO}(?P<high>{N})\s*(?P<hk>k)?)?\s*(?:\+/-|±|\+)?\s*-?\s*"
    r"(?P<unit>amperes?|amps?|a|mw|mega\s?watts?|kw|kilo\s?watts?|kva|mva)\b(?!\s*-?h\b)",
    re.I,
)
VOLTS = re.compile(
    r"(?<![\d.,])(?:(?:120|277)\s*[/-]\s*)?(208|240|480|600|4[,.]?160|12[,.]?470|13[,.]?[28]00)(?:\s*y?\s*[/-]\s*(?:120|277))?\s*-?\s*v(?:olts?|ac)?\b",
    re.I,
)
KV = re.compile(r"(?<![\d.,])(4\.16|12(?:\.47|\.5)?|13(?:\.2|\.8)?)\s*-?\s*kv\b", re.I)
MANY = {"k": 1e3, "m": 1e6, "million": 1e6}


def size_in(text: str) -> tuple[int, int] | None:
    """The smallest and the biggest they would take, in square feet. The two are the same when they gave one number."""
    for pattern in (SIZE, SIZED):
        for m in pattern.finditer(text):
            if TODAY.search(text[max(0, m.start() - 60) : m.start()]) or SIDE_ROOM.match(text, m.end()):
                continue
            if found := _both(m, 5_000, 5_000_000):
                return round(found[0]), round(found[1])
    return None


def _both(m: re.Match, least: float, most: float) -> tuple[float, float] | None:
    """The two ends of "150-200k" in full, where the k is said once, or nothing when that isn't a size."""
    got = {k.rstrip("234"): v for k, v in m.groupdict().items() if v}
    low, high = number(got["low"]), number(got.get("high", got["low"]))
    after = MANY.get(got.get("hk", got.get("lk", "")).lower(), 1)
    first = MANY.get(got.get("lk", "").lower(), 0) or (after if low * after <= high * after and low < 1000 else 1)
    low, high = low * first, high * after
    if not least <= low <= most:
        return None
    return low, high if low <= high <= most else low


def amps_in(text: str) -> tuple[int, str] | None:
    """The amps at 480 volts of the service they ask for, and the words that said so. The smaller end of a range, since
    that is what they can't do without."""
    for m in POWER.finditer(text):
        if TODAY.search(text[max(0, m.start() - 60) : m.start()]):
            continue
        unit, n = m["unit"].lower().replace(" ", ""), number(m["low"]) * (1e3 if m["lk"] or m["hk"] else 1)
        if unit == "a" and n < 100:
            continue
        times = m["times"] and (int(m["times"]) if m["times"].isdigit() else WORDS[m["times"].lower()]) or 1
        if unit[0] == "a":
            amps = times * n * volts_near(text, m) / service.VOLTS
        elif unit in ("kva", "mva"):
            amps = service.amps_for(times * n / (1e3 if unit == "kva" else 1) * service.FACTOR)
        else:
            amps = service.amps_for(times * n / (1e3 if unit[0] == "k" else 1))
        if 100 <= amps <= 400_000:
            return round(amps), " ".join(m[0].split())
    return None


def volts_near(text: str, m: re.Match) -> float:
    """The volts told right behind the amps, or in front of them. A bare "4,000 amps" is at 480."""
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
MONTH = r"(?P<month>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
PARTS = {
    "early": 1,
    "beginning of": 1,
    "start of": 1,
    "spring": 3,
    "spring of": 3,
    "mid": 6,
    "middle of": 6,
    "summer": 6,
}
PARTS |= {"summer of": 6, "fall": 9, "fall of": 9, "late": 10, "end of": 12, "year end": 12, "yearend": 12, "eoy": 12}
YEAR = r"(?:20(?P<year>\d\d)|['’](?P<short>\d\d))\b"
DAY = re.compile(
    rf"\b(?:q(?P<q>[1-4])\s*(?:-\s*q?[1-4]\s*)?(?:of\s+)?,?\s*{YEAR}"
    rf"|(?P<q2>[1-4])q\s*'?(?:20)?(?P<year2>\d\d)\b"
    rf"|{MONTH}\s+(?:\d{{1,2}}(?:st|nd|rd|th)?,?\s+)?(?:of\s+)?{YEAR.replace('year', 'year3').replace('short', 'short3')}"
    rf"|(?P<m4>1[0-2]|0?[1-9])/(?:\d{{1,2}}/)?20(?P<year4>\d\d)\b"
    rf"|(?P<part>{'|'.join(sorted((p.replace(' ', '[ -]') for p in PARTS), key=len, reverse=True))})[\s-]*(?:of\s+)?{YEAR.replace('year', 'year5').replace('short', 'short5')}"
    rf"|(?:by|before|in|for|during)\s+20(?P<year6>\d\d)\b)",
    re.I,
)
LATER = re.compile(r"(?i)(?:amps?|\ba|mw|kva|mva|kw)\s+(?:by|in|before)\s+\S*\s*\S*\d\Z")
NEXT = re.compile(
    rf"\b(?:by|before|no later than|occupancy|start(?:ing)?)\s+(?:in\s+)?{MONTH}(?!\w)(?!\s+(?:be|need|want|not))", re.I
)
AWAY = re.compile(r"\b(?:in|within|next)\s+(?:the\s+next\s+)?(\d{1,2})(?:\s*(?:-|–|to)\s*\d{1,2})?\s+months?\b", re.I)
A_TIME = re.compile(
    r"\b(?:by|occup\w*|need\w*|tim(?:ing|eline|eframe)|dates?|start\w*|open\w*|mov(?:e|ing)|running|operat\w+|online|live|deliver\w*|commenc\w*|target\w*|energi\w+"
    r"|before|no later than|ready|power(?:ed)?|expir\w+|in place|production)\b[^.;\n]{0,45}\Z",
    re.I,
)


def month_in(text: str, today: date | None = None) -> str | None:
    """The month it has to be running by, as 2027-10. A quarter or a season counts from its first month, since it is safer
    to be early. Dates that are over are about something else, like the day of the email."""
    today, found = today or date.today(), []
    for m in DAY.finditer(text):
        got = {k: v for k, v in m.groupdict().items() if v}
        year = 2000 + int(next(v for k, v in got.items() if k.startswith(("year", "short"))))
        if q := got.get("q") or got.get("q2"):
            month = 3 * int(q) - 2
        elif "month" in got:
            month = MONTHS.index(got["month"][:3].lower()) + 1
        elif "part" in got:
            month = PARTS[re.sub(r"[ -]+", " ", got["part"].lower())]
        else:
            month = int(got.get("m4", 1))
        # In "15 MW, and 25 MW by 2030" the date is about the bigger number
        if len(LATER.findall(text[: m.end()])) and len(POWER.findall(text[: m.start()])) > 1:
            continue
        if (year, month) > (today.year, today.month) and year <= today.year + 10:
            told = bool(A_TIME.search(text[max(0, m.start() - 60) : m.start()]))
            found.append((not told, m.start(), f"{year}-{month:02d}"))
    if found:
        return min(found)[2]
    if m := NEXT.search(text):  # "by June" is the next one
        month = MONTHS.index(m["month"][:3].lower()) + 1
        return f"{today.year + (month <= today.month)}-{month:02d}"
    if (m := AWAY.search(text)) and 1 <= int(m[1]) <= 96:
        ahead = today.year * 12 + today.month - 1 + int(m[1])
        return f"{ahead // 12}-{ahead % 12 + 1:02d}"
    return None


# ---------- what they would run ----------

# What each is called in a client's own words. The first of these that fits a whole sentence wins over a plain warehouse
WORK = {
    "coldstore": r"cold[ -]?(?:storage|chain|store)|freezers?|refrigerat\w+|temperature[ -]controlled|cooler space|frozen",
    "cells": r"batter(?:y|ies)|\bcells?\b(?! phone)|gigafactory|cathodes?|anodes?|energy storage (?:systems? )?(?:manufactur|assembl|production)\w*",
    "chips": r"semi-?conductors?|(?:computer |micro)?chips?\b|wafers?|\bfab\b|chip packaging",
    "food": r"\bfoods?\b|beverages?|baker(?:y|ies)|bottl(?:ing|er)|snacks?|meat|dairy|brewery|commissary|co-?pack\w*|kitchens?",
    "vehicles": r"automotive|vehicles?|\bevs?\b(?! batter)|trucks? (?:assembl|manufactur|upfit)\w*|auto parts|car parts|tier (?:1|2|one|two) supplier|trailers? manufactur\w*",
    "electronics": r"electronics?|circuit boards?|\bpcbs?\b|\bsmt\b|server (?:racks?|assembl\w+|integration)|contract manufactur\w+|sensors?",
    "robotics": r"(?:robot(?:s|ics?)?|humanoids?|drones?|machines?|machinery|equipment)[ -]+(?:\w+[ -]+)?(?:manufactur\w*|makers?|builders?|company|startup|firm|production|assembl\w*|plant|factory)"
    r"|(?:build|mak|manufactur|assembl|produc)\w*\s+(?:of\s+)?(?:\w+\s+)?(?:robots?|robotics|humanoids?|drones?|machines|machinery|equipment)\b|robotics",
    "metal": r"\bmetals?\b|machin(?:e shop|ing)|\bcnc\b|stamping|\bsteel\b|alumin(?:um|ium)|fabricat(?:ion|or|ors|ing)|weld\w+|foundry|extrusions?",
    "fulfillment": r"multi-?(?:level|stor(?:y|ey))|mezzanines?|\bas/?rs\b|autostore|several levels",
}
STORAGE = re.compile(
    r"warehous\w*|distribution|fulfil\w*|e-?commerce|\b3pl\b|logistics|\bamrs?\b|robot(?:ic)?s? picking|parcel|sortation",
    re.I,
)
WORK = {kind: re.compile(words, re.I) for kind, words in WORK.items()}
NOT_WORK = re.compile(r"\b(?:no|not|near|close to|previous\w*|former\w*|ex)\b[ -]+(?:\w+[ -]+)?\Z", re.I)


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
    r"|\b(?:relocat|mov|expand)\w*\b[^.;\n]{0,40}\bto\b"
    r"|\b(?:greater|metro|downtown|north(?:ern)?|south(?:ern)?|east(?:ern)?|west(?:ern)?|central|suburban))"
    r"\s*(?:the\s+)?(?:(?:greater|metro|downtown|suburban|north(?:ern)?|south(?:ern)?|east(?:ern)?|west(?:ern)?|central|immediate)\s+)*\Z",
    re.I,
)
# Where they are from isn't where they are going
HOME = re.compile(
    r"\b(?:based|headquarter\w*|hq\w*|home|offices?|located|from|out of|founded|existing\W+\w+|current\w*(?:\W+\w+){0,3}|leaving|not|except|besides|ship\w* (?:to|from)|customers)"
    r"\s*(?:in|at|near|is|to)?\s*:?\s*(?:the\s+)?\Z",
    re.I,
)
# and neither is "Currently in 40,000 SF in San Jose" or "a California based company"
THERE_NOW = re.compile(
    r"\b(?:current(?:ly)?|existing|now|lease (?:expires|is up))\b"
    r"(?!\W+(?:\w+\W+)?(?:look|seek|search|in the market|need|requir|consider|want))[^.;\n]*\Z",
    re.I,
)
FROM_THERE = re.compile(r"[\s-]*(?:based|headquartered)\b", re.I)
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
}
BIG = 100_000  # people: a town this big is meant as a place wherever it stands
WORD = re.compile(r"[A-Za-z]+(?:[.'’][A-Za-z]+)*")


def places_in(text: str, places: Places) -> list[dict]:
    """The places they named, in the order they come. Several states in a row are one place to look, and so is a town with
    its state."""
    words, out, i, last = [*WORD.finditer(text)], [], 0, None
    lower = text == text.lower()
    states = {plain(s["name"]): s for s in places.states}
    codes = {s["id"]: s for s in places.states}
    while i < len(words):
        before = text[max(0, words[i].start() - 70) : words[i].start()]
        cue = bool(CUE.search(before)) or bool(last and BETWEEN.fullmatch(text[last : words[i].start()]))
        got = _place(text, words, i, cue, lower, places, states, codes)
        if not got:
            i += 1
            continue
        place, n = got
        end = words[i + n - 1].end()
        since = re.split(r"[.!?]\s|\n", text[: words[i].start()])[-1]
        home = HOME.search(before) or THERE_NOW.search(since) or FROM_THERE.match(text, end)
        if not home and place["label"] not in {p["label"] for p in out}:
            out.append({**place, "next": bool(last and BETWEEN.fullmatch(text[last : words[i].start()]))})
            last = end
        i += n
    return _together(out, places)


def _place(text, words, i, cue, lower, places, states, codes) -> tuple[dict, int] | None:
    """The place that starts at this word, and how many words it takes."""
    for n in range(min(4, len(words) - i), 0, -1):
        run = words[i : i + n]
        said = text[run[0].start() : run[-1].end()]
        if (
            re.search(r"[^\w\s.'’/-]|\n|(?<!\b[SFMsfm]t)\.\s", said)
            or n > 1
            and "/" in said
            and not said.lower().startswith("dallas")
        ):
            continue
        name = plain(re.sub(r"[/-]", " ", said))
        capital = said[0].isupper()
        if market := places.market(name):
            return market, n
        if i + n < len(words) and re.fullmatch(r",?\s+|\s*,\s*", text[run[-1].end() : words[i + n].start()]):
            for more in (2, 1):  # the state behind it
                tail = words[i + n : i + n + more]
                then = text[tail[0].start() : tail[-1].end()]
                state = states.get(plain(then), {}).get("id") or (then if len(then) == 2 and then in codes else None)
                if not state and lower and len(then) == 2 and cue and text[run[-1].end()] == ",":
                    state = then.upper() if then.upper() in codes else None
                if state and (capital or lower) and (found := places.named(name, state)):
                    return places._town(found[0], f"{found[0][5]:,} people"), n + more
                if state and name.endswith(" county") and (c := _county(places, name, state)):
                    return c, n + more
        if (
            name in states
            and (capital or cue)
            and not (name == "washington" and re.match(r",? ?d\.?c", text[run[-1].end() :], re.I))
        ):
            return places._area("state", states[name]["name"], "State", [states[name]]), n
        if n == 1 and said in codes and cue and said not in ("IN", "OR", "OK", "ME", "HI"):
            return places._area("state", codes[said]["name"], "State", [codes[said]]), n
        if region := next((r for r in REGIONS if plain(r) == name.removesuffix("ern")), None):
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
    return [{k: v for k, v in p.items() if k != "next"} for p in found]


# ---------- the whole message ----------


def read(text: str, places: Places, today: date | None = None) -> dict | None:
    """What a client needs, or nothing when the text isn't about that: a listing, or a building with its address."""
    parts = [HEADER.sub("", p) for p in messages(text)]
    parts = [p[: s.start()] if (s := SIGNED.search(p)) and s.start() > 40 else p for p in parts]
    if any(_a_building(said) for said in parts):
        return None
    for said in parts:
        wanted = WANTED.search(said) or SHORT.fullmatch(said)
        if not wanted or OFFERED.search(said[: wanted.start()]) or len(OFFERED.findall(said)) > 1:
            continue
        size, power, where = size_in(said), amps_in(said), places_in(said, places)
        if _another(said, wanted, where):
            continue
        land = not size and bool(ACRES.search(said))
        if (size or power or land) and (where or size and power):
            return {
                "kind": kind_in(said),
                "sqft": size and size[0],
                "most": size[1] if size and size[1] > size[0] else None,
                "wants": power and power[0],
                "by": month_in(said, today),
                "where": where[0] if where else None,
                "also": where[1:4],
                "land": land,
                "abroad": not where and any(abroad(m[1]) for m in ELSEWHERE.finditer(said)),
            }
    return None


ACRES = re.compile(r"\d\s*\+?-?\s*acres?\b", re.I)
ELSEWHERE = re.compile(
    r"\b(?:in|near|around|outside|area:|location:)\s+([A-Z][A-Za-z.]*(?: [A-Z][a-z]+)*(?:, ?[A-Z][A-Za-z]+)?)"
)


def _a_building(said: str) -> bool:
    """Whether it gives an address and then says something about it. The one under a name at the end is an office."""
    street = STREET.search(said)
    return bool(street and (SIZE.search(said, street.end()) or POWER.search(said, street.end())))


def _another(said: str, wanted: re.Match, where: list) -> bool:
    """Whether the amps of a building are in it too: "1,200 amps. My client needs 3,000 amps". A message that names no
    place either and has two numbers of amps is most likely about a building someone knows."""
    amps = lambda *part: {m["low"] for m in POWER.finditer(said, *part)}
    before, after = amps(0, wanted.start()), amps(wanted.start())
    return bool(before and after and before != after) or not where and len(before | after) > 1
