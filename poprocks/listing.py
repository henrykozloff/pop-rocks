"""Reads a pasted listing for the two things the answer turns on: which building it is, and what power it says it has.
Only plain rules. What the listing doesn't say stays empty, and the words the power came from are handed back."""

import re
from datetime import date

from poprocks import service

N = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
SERVICES = (
    r"(?:(?<![A-Za-z])(?<![A-Za-z]-)\(?(\d{1,2}|one|two|three|four|five|six|dual|twin)\)?\s*"
    r"(?:(?:separate|individual|independent|main|each)\s+)?(?:(?:services?|feeds?|mains?|meters?)\s*(?:,\s*|(?<=services):\s*(?=[\d,]+\s*amps?\s+each))?)?(?:(?:x|×|@|at|of)\s*)?(?:[-–]\s*)?"
    r"(?:(?:\d{3}\s*/\s*)?\d{3}\s*-?\s*v(?:olts?)?\b\s*,?\s*)?)?"  # "(2) 480V, 2,000 amp services"
)
# "(2)" and "2 x" always count services. A bare 2 could be doors or a zone, so it has to come first or before "services"
MARKED = re.compile(r"(?<=\()\d{1,2}\)|\d{1,2}\s*(?:services?|feeds?|mains?|meters?|x|×|@|at|of|each(?=\s*[-–]))", re.I)
FIRST = re.compile(r"(?:(?:^|[\n,;|(])[^\w\n]*|\b(?:power|electric\w*|services?)\W*)$", re.I)
MANY = re.compile(r"[^.,;\n]{0,25}?\b(?:services|feeds|mains|panels|transformers)\b", re.I)
# "4k amps" counts. "65kA" is a fuse's rating, not a service
AMPS = re.compile(
    rf"(?<![\d.,]){SERVICES}(?<![\d.,])(?!0\d){N}(?:\s*(k)\s*(?=amp))?\s*(?:\(?(?:\+/-|±)\)?\s*|\+\s*)?(?:-\s*|/(?=amp))?(?:amperes?|amps?|a)\b(?!\s?&\s?b\b)",  # "1690-A&B" is two suites
    re.I,
)
# "Amps: 4,000" and "Power: 4,000", with no unit after it. "Power: 480" is volts
AMPS_FIRST = re.compile(
    r"(?<![\w/])(?:(?:amps?|amperes?|amperage)(?:\s*/\s*volts?)?\)?"
    r"|(?:power|electric(?:al|ity)?(?:\s+service)?)"
    r"(?=\s*[:=]\s*[\d,]+\s*(?:[,;|\n]|[-–]\s|$))(?!\W*(?:208|240|277|480)\b))"
    rf"\s*[:=]\s*{SERVICES}(?<![\d.,]){N}(?:\s*(k)\b)?"
    r"(?![\d,.]*\d|[ \t]*(?:\+[ \t]*)?(?:-[ \t]*)?(?:k|a|amps?|amperes?|k?v|volts?|kva|mva|mw|kw|phase|ph|sf|sq|square)\b(?![ \t]*:))",
    re.I,
)
# and "Amps 2,000 Volts 480" without the colon, when the word has no number of its own before it: "2,000 +/- amps", "2,000-amp"
AMPS_LEAD = re.compile(
    rf"(?<![\w/])(?<!\d )(?<!\dk )(?<!\d[-–+±])(?<!\d[-–+±] )(?<!\dk[-–+±])(?<!/[-–])(?<!/[-–] )(?<! ± )(?<! \+ )(?:amps?|amperage)\)?[ \t]+(?:[-–][ \t]+)?{SERVICES}(?<![\d.,]){N}(?:\s*(k)\b)?"
    r"(?![\d,.]*\d|[ \t]*/|[ \t]*-?[ \t]*(?:a|amps?|k?v|volts?(?![ \t:]*(?:\d{3}|\d,\d))|kva|mva|mw|kw|phase|ph|wire|sf|sq|square)\b)",
    re.I,
)
KVA = re.compile(rf"(?<![\d.,]){SERVICES}(?<![\d.,]){N}\s*(?:-\s*)?(kva|mva)\b", re.I)
A_RANGE = re.compile(rf"(?<![\d.,]){N}\s*(?:[mk]w\s*)?(?:to|-|–)\s*\Z", re.I)
MW = re.compile(rf"(?<![\d.,]){N}\s*(?:-\s*)?(mw|mega\s?watts?|kw|kilo\s?watts?)\b(?!\s*-?h)", re.I)
VOLTS = re.compile(
    rf"(?<![\d.,]){N}(?:\s*(?:v(?:olts?)?\s*)?(?:/|&|and|y/?|-)\s*{N})?\s*(?:-\s*)?(kv|volts?|voltage(?!\s*[:=])|v)\b"
    r"(?!\s+(?:120|208|240|277|347|480|600)\b(?!\s*-?a))",  # in "Amps 2,000 Volts 480" the word is about what follows it
    re.I,
)
# "480/277/208/120V" and "480, 240 and 120 volt" name them all, and "120/208, 3 phase" leaves out the word
USUAL = r"(?:1[12][05]|208|2[234]0|277|347|4[468]0|575|600)"
AND_VOLTS = rf"(?:\s*v?\s*(?:/|,|&|and\b|-)\s*(?:and\s+)?{USUAL}){{2,4}}"
SEVERAL = re.compile(
    rf"(?:(?<![\d.,/])|(?<=, )){USUAL}{AND_VOLTS}\s*-?\s*v(?:olts?)?\b"
    rf"|(?:(?<=\bvolts)|(?<=\bvoltage))\s*[:=]\s*{USUAL}(?:\s*/\s*{USUAL}){{2,4}}\b"
    r"|(?<![\d,.\-/])(?:(?:120|208|240)\s*/\s*(?:120|208|240)|(?:277|480)\s*/\s*(?:277|480))"
    r"(?![\d/]|[,.]\d|\s*-?\s*(?:v\b|volts?|sf|sq|[a-z]+\s+(?:st|ave|rd|dr)\b))",
    re.I,
)
VOLTS_FIRST = re.compile(rf"\bvolt(?:s|age)\s*[:=]\s*{N}(?:\s*[/&-]\s*{N})?(?![\d,.]*\d|[ \t]*k)", re.I)
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "dual": 2, "twin": 2}
# Power that isn't there yet, or isn't the building's service
NOT_YET = re.compile(
    r"\b(can\W+(?:go|be)|could\W+(?:go|be)|(?:to|will|being|is)\W+(?:be\W+)?(?:upgraded|increased)|exp(?:and\w*|ansion\W+(?:up\W+)?to)?|upgrad(?!ed)\w*"
    r"|increas(?!ed)\w*|(?<!truck )scal(?:able|es?)|room\W+to\W+grow|ability|on\W+order|capable\W+of|appl(?:ied|ying|ication)\W+for"
    r"|will-serve(?:\W+letter)?"
    r"|(?<!-)up|back-?up(?![^:\d]*,\s)|potential|planned|future|proposed|additional"
    r"|(?:can|could|will|would|to|may|might|able\W+to)\W+(?:(?:we|you|they|(?:the\W+)?landlord)\W+)?"
    r"(?:deliver|bring|provide|supply|add|install|get)"
    r"|(?:room|space|capacity)\W+for(?!\W+(?:sub-?)?(?:lease|rent|sale)))\W+(?:\w+\W+){0,4}$",
    re.I,
)
# In "space for lease. 2,000 amps", "clear height up to 32' | 2,000 amps" and "additional parking, 2,000 amps" those words
# are about something else. They only reach past the comma when they speak of power or stand there alone
BREAK = re.compile(
    r",(?!\d)|(?:(?<=[A-Za-z]{4})(?<!approx)|(?<=[A-Z]{2})|(?<=20\d\d))\.\s|[!?)]\s|\s?[|•]\s?|\s[-–—/]\s"
)
OF_POWER = re.compile(
    r"\b(?:power|electric\w*|(?<!rail )services?|amps?|volts?|k?va|mva|[km]w|utility|transformers?|switch\W?gear|(?<!roof )upgrad\w*|feeds?|mains?|panels?)\b"
    r"|\d\s*(?:a|v|kv)\b|\A\W*[\w.-]+(?:\s+to)?\W*\Z",
    re.I,
)
# Between one of those words and the amps, "32' clear" or "20 docks" is what it was about
ELSE = re.compile(
    r"\d[\d,.]*\+?\s*(?:['’′\"”″]|-?\s*(?:ft|feet|foot|s\.?f|sq|square|acres?|ac|docks?|doors?|trailers?|cars?|stalls?|parking|tons?|inch(?:es)?)\b)",
    re.I,
)


# "Recent upgrades include 2,000 amps" and "power upgrade completed 2024" are done
DONE = re.compile(
    r"\b(?:recent(?:ly)?|new|capital|completed|major|extensive)\W+(?:\w+\W+){0,2}upgrades?\b|\$[\d.,]+\w*\s+in\s+upgrades?\b"
    r"|\bupgrades?\W+(?:(?:was|were)\W+)?(?:completed|done|finished|include[sd]?)\b",
    re.I,
)


def about_it(before: str) -> str:
    """The end of `before` that can still be about the amount after it."""
    before = re.split(r"\bamps?[ \t]*:\s", before, flags=re.I)[-1]  # "Up to 5,600 amps: two 2,000 amp panels"
    before = DONE.sub(lambda m: "x" * len(m[0]), before)
    cuts = [0, *(m.end() for m in BREAK.finditer(before))]
    for start, end in reversed([*zip(cuts, cuts[1:])]):
        if not OF_POWER.search(before[start:end]):
            return ELSE.split(before[end:])[-1]
    return ELSE.split(before)[-1]


# "Expandable by 8,000 amps for a total of 16,000 amps"
ONCE_GROWN = re.compile(
    r"\b(?:expan|upgrad|increas|add)\w*\W+(?:\w+\W+){0,3}?[\d,.]+\W?(?:amps?|a|kva)\W+(?:for|to)\W+(?:an?\W+)?(?:new\W+)?"
    r"(?:total|maximum|max)\W+(?:of\W+)?\Z",
    re.I,
)
NOT_YET_EITHER = re.compile(r"^\W*(?:service\W+)?(?:proposed|planned|future|potential)\b", re.I)
LATER = re.compile(
    r"[ \t]*(?:(?:electric\w*|service|power|upgrade|feed|of|more)[ \t]+){0,3}(?:(?:is|are|now)[ \t]+)?(?:possible\b|coming\b|pending\b"
    r"|on (?:the|its) way\b|underway\b|in progress\b|to come\b|under construction\b|being installed\b|available (?:from|through|via)\b"
    r"|(?:to|can|could|will|would)(?: be)? (?:deliver|bring|brought|provide|add|install|supplied|made available)"
    r"|(?:now )?on order\b|(?:available )?(?:up)?on request\b|(?:(?:is|has been) )?approved\b"
    r"|q[1-4][ \t]+(?:of[ \t]+)?20\d\d|(?:after|with|upon)[ \t]+(?!(?:[a-z]+[ \t]+)?(?:19|20)\d\d)(?:[a-z]+[ \t]+){0,3}?upgrades?\b"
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
# "1,200A, exp. to 4,000A" and "1,200 amps, room to go to 4,000": it has the first, whatever the words between them are.
# "Upgraded from 1,200 amps to 4,000" has the second
ON_THE_WAY_TO = re.compile(r"(?:\bto|->|→)\s*(?:(?:an?|about|approx\w*\.?|some|nearly|over)\s+)?[~±]?\s*$", re.I)
GREW = re.compile(r"\b(?:from|was|were|upgraded|increased|expanded|raised|grew|went)\b", re.I)
# "My client needs at least 3,000 amps" and "Requirement: 100,000 SF and 3,000 amps" are about the client. A building
# that is "ideal for users who need 3,000 amps" has them
FEW = r"(?:(?:at least|an?|min(?:imum)?(?: of)?|about|around|roughly|approx\w*|some|up to|for|of|is|are|to have|closer to)\.?\s+)"
A_SIZE = r"(?:(?:[\d,.]+\s*k?\s*(?:-|–|to)\s*)?[\d,.]+\s*k?\s*(?:sq\.?\s*f(?:ee)?t\.?|s\.?f\.?|square\s+feet)(?:\s+(?:of|building|warehouse|space))*\s*(?:and|with|w/|[,&+/|-])\s*)"
NEEDED = re.compile(
    r"\b(?:needs?|needing|needed|requires?|requiring|requirements?|wants?|wanting|must have|look(?:s|ing)? for|seeks?|seeking"
    rf"|searching for|in the market for|targets?|targeting)\b\s*(?:is|are|of)?\s*[:=–-]?\s*{FEW}{{0,3}}{A_SIZE}?{FEW}{{0,2}}[±~]?(?:[\d,.]+\s*k?\s*(?:-|–|to)\s*)?$",
    re.I,
)
NEEDED_AFTER = re.compile(
    r"\s*(?:(?:is|are|of power|of service|service|power)\s+)*(?:(?:needed|required)\b(?!\s+to\b)|min(?:imum)?\b\.?\s*$)",
    re.I,
)
SUITED = re.compile(r"\b(?:ideal|perfect|great|good|suit\w*|designed|built|excellent|well)\b[^.?!\n]*$", re.I)
# "1,200 amps with infrastructure for 4,000" and "2,000 amps feeding (4) 800 amp panels". Alone, "designed for 4,000 amps"
# is what there is
SOMEDAY = re.compile(
    r"\b(?:infrastructure|conduits?|pads?|provisions?|stubbed|sized|designed|engineered|option|permits?|room|space|capacity"
    r"|max(?:imum)?|plans?)\b(?:[ \t]+(?:is|are|in|on|hand|place|site|ready|of))*(?:[ \t]+(?:for|to|of))?[ \t]*:?[ \t]*(?:up to[ \t]+)?\Z",
    re.I,
)
# "1,600 amps, not 3,000 amps"
DENIED = re.compile(
    r"\b(?:not|never|no longer|instead of|rather than|isn'?t|wasn'?t)[ \t]+(?:the[ \t]+|an?[ \t]+|really[ \t]+)?\Z",
    re.I,
)
TWICE = re.compile(r"\s*(?:x|×)\s*(\d)\b(?![\d,.]*\s*(?:amp|a\b|v|phase))", re.I)  # "2,000A x 2"
COULD_BE = re.compile(
    r"^(?:(?!with|and|, \d[\d,]* ?a)[^.;]){0,30}?(?<!,)\s(?:upgrade|expansion)\s(?:potential|possible|available)", re.I
)
NOT_IT = re.compile(r"solar|batter|generator|(?<!\bled )(?<!\bt[58] )lighting|charg|surplus|spare", re.I)
# but not one the listing only names next: "2,000 amps with backup generator", "LED lighting | 2,000 amps"
NEXT = (
    r"\s[|/•–]\s|\.\s|\s(?:with|w/|and|plus)\s|[&+]"
    r"|(?:\(\s*|\s[-–]\s+)(?=back-?up\s+gen|generator\s+(?:on\b|back|includ|hook|avail|in\b)|(?:with|w/|plus|and)\s)"
)
APART, ONLY_AFTER = re.compile(NEXT, re.I), re.compile(NEXT.replace("with|w/|", ""), re.I)
# A part of the building's gear, not its whole service
GEAR = re.compile(
    r"^(?:\s*(?:units?|transformers?)\b|[^.;,(\n]{0,25}?(?:panel|switch ?gear|breaker|disconnect|buss?\b))", re.I
)
SUB_PANEL = re.compile(
    r"[^.;(\n]{0,40}?\bsub[ -]?panel", re.I
)  # "200 amps, 120/240 volt on sub-panel" is never all of it
# but the main one carries it all, and a panel after "1,600A main + " is fed by it
MAIN = re.compile(
    r"\s*main\b[^.;,(\n]{0,14}(?:[+&]|\b(?:plus|with|and)\b|w/)"
    r"|[^.;,(\n]{0,15}?\bmain\b[^.;,(\n]{0,15}?(?:panel|switch ?gear|breaker|disconnect)",
    re.I,
)
# What the wires in the ground could carry one day, in Southern California
PULL = re.compile(r"[^.;,(\n]{0,12}?\b(?:ugps|u\.g\.p\.s|(?:underground[ \t]+)?pull[ \t]+section)\b", re.I)
STEP_DOWN = re.compile(
    r"[^.;,\n]{0,15}?\b(?:step[ -]?down|dry[ -]?type|transformers?[ \t]+(?:to|for)[ \t]+(?:120|208|240))\b", re.I
)
GEAR_BEFORE = re.compile(
    r"\b(?:panels?|breakers?|disconnects?|each|every|per|(?:suites?|units?)(?:[ \t]+\w+)?)\W+(?:\w+\W+)?\Z", re.I
)

# "Each suite has 400 amps", "600 amps per suite" and "400 amps/unit" are one suite's. "4 units, 400 amps each" is 1,600
SUITES = r"(?:suites?|units?|bays?|spaces?|tenants?|condos?)"
EACH_BEFORE = re.compile(rf"\b(?:each|every|per)[ \t]+{SUITES}\b(?:(?!amp)[^.;\n\d]){{0,45}}\Z", re.I)
EACH_AFTER = re.compile(
    rf"(?:(?!amp|\da\b|\d a\b)[^.;|\n]){{0,30}}?(?:\bper[ \t]+|(?<![a-z]{{3}})/[ \t]?|\b(?:to|for|in|at)[ \t]+(?:each|every)[ \t]+){SUITES}\b"
    r"(?![ \t]+#?\d)",
    re.I,
)
SUITES_OF = re.compile(
    rf"(?:(?<![\w.,#/-])(\d{{1,2}}|{'|'.join(WORDS)})[ \t]+(?:[a-z]+[ \t]+)?|\b)(?:suites|units|bays|spaces|tenants|condos)\b(?:(?!amp)[^.;\n]){{0,30}}\Z",
    re.I,
)
EACH = re.compile(r"[^.,;|\n]{0,20}?\beach\b", re.I)
COUNTED_AND = re.compile(
    rf"\b(?:\d{{1,2}}|{'|'.join(WORDS)})\)?[ \t]+(?:services|feeds|mains|meters)\b[^.;\n]{{0,8}}\Z", re.I
)
# "4,000 amps total" is all of them, and in "2 services - 1,200A & 2,000A" the count is of the two that follow
IN_ALL = re.compile(r"[ \t]*(?:(?:of|service|power)[ \t]+){0,2}(?:in[ \t]+)?(?:total|combined|altogether)\b", re.I)
COUNT_ONLY = re.compile(r"(?:services?|feeds?|mains?|meters?)(?:\s+(?:of|at))?\W*\Z", re.I)
A_DUAL_FEED = re.compile(r"\(?(?:dual|twin|2|two)\)?[ -]feed\b", re.I)
BUS = re.compile(r"[^.;,(\n]{0,25}?\bbuss?(?:[ -]?(?:ducts?|ways?|bars?)|es)?\b", re.I)
# A question about the amps, and what a client has in the building they are in now
ASKED = re.compile(
    r"(?:\b(?:does|do|did)\b[^.?!\n]*\b(?:have|has|offer|carry|come with|include)|\b(?:is|are) there|\bany chance)\b[^.?!\n]*\Z",
    re.I,
)
USES = r"(?:us(?:es?|ing)|run(?:s|ning)?|draw(?:s|ing)?|pull(?:s|ing)?)"
THEIRS = re.compile(
    rf"\b(?:client|customer|user|tenant|they|he|she|we)\b[^.;\n\d]{{0,20}}\b{USES}\b[^.;\n\d]{{0,15}}\Z"
    r"|\b(?:(?:their|our|his|her)[ \t]+(?:current|existing|present|old|other)[ \t]+\w+|next[ \t]+door)\b[^.;\n\d]{0,25}\Z",
    re.I,
)
# "The flyer says 3,000 amps but it is actually 1,200"
IN_FACT = re.compile(r"\b(?:actual(?:ly)?|in fact|in reality)\b\W+(?:[a-z]+\W+){0,2}\Z", re.I)
ELSEWHERE = re.compile(
    r"[^.;\n]*\b(?:in|at|for)[ \t]+(?:their|our|his|her)[ \t]+(?:current|existing|present|old|other)\b", re.I
)
# "Peak demand 850 kW" and "average usage 400 kW" are what somebody used
USED = re.compile(r"\b(?:peak|demand|usage|average|avg|consum\w*|load study)\b[^.;\n]{0,25}\Z", re.I)
USED_AFTER = re.compile(r"[ \t]*(?:of[ \t]+)?(?:peak|demand|usage|average|avg)\b", re.I)
# A voltage somebody could still get: "480V possible", "no 480V", "step-up transformer to 480V"
NO_VOLTS = re.compile(
    r"(?:\bno|\b(?:can|could|will|to)[ \t]+(?:add|get|bring|be)|\bstep[ -]?up\b[^.;,\n]{0,20}\b(?:to|for))[ \t]+(?:277[ \t]*/[ \t]*)?\Z",
    re.I,
)
NO_VOLTS_AFTER = re.compile(
    r"[ \t]*(?:service[ \t]+)?(?:is[ \t]+)?(?:possible|potential|available|can be|could be|upgrade|on request|stepped)\b",
    re.I,
)

# A line out of a PDF that ends in "1,200", with "amps" on the next one
WRAPPED = re.compile(r"\d[ \t]*\n[ \t]*(?-i:amps?)$", re.I)
# "3,000" over "AMPS", the way a flyer sets its big numbers, and not "Total SF", "161,700", "Amps", "3,000"
CALLOUT = re.compile(
    r"\n[ \t]*amps?(?:[ \t]+(?:of[ \t]+)?(?:power|service))?[ \t]*(?=\n|\Z)"
    r"(?!\s*(?!(?:\d{3}\s*/\s*)?\d{3}\s*v(?:olts?)?\b)(?:\(\d\)[ \t]*)?\d[\d,]{2,}[ \t]*(?:a|amps?)?[ \t]*(?:\n|\Z|/|\())",
    re.I,
)
JOINED = re.compile(
    r"[^.;,\n]{0,25}(?:\+|&|\bplus\b)\s*"
    r"|\s*(?:services?|feeds?|mains?)\s+and\s+(?:an?\s+|another\s+)?(?:\d\s*-\s*)?"  # "2,000 amp service and 1,600 amp"
    r"|,?\s*(?:\d{3}y?/)?\d{3}y?\s*-?\s*v(?:olts?)?,?\s+and\s+(?:an?\s+)?",  # "4,000-amp, 480Y/277-volt and 600-amp"
    re.I,
)

WAY = r"(?:street|st|avenue|ave|av|road|rd|drive|dr|boulevard|blvd|lane|ln|way|court|ct|circle|cir|parkway|pkwy|highway|hwy|place|pl|trail|trl|terrace|ter|pike|loop|expressway|expy|freeway|fwy|route|rte|run|row|crossing|xing|square(?!\s+f(?:ee|oo)t)|sq)"
SIDE = r"(?:north|south|east|west|[nsew])"
HOUSE = (
    # "Building 243 B2 5307 Luce Ave" is number 5307
    r"(?!(?:(?<=\bbuilding )|(?<=\bbldg ))\d{1,3}(?:\s+(?:#\w+|[A-Z]\S{0,3}))?\s+\d{3,6}\s)"
    r"(?!\d{1,3}\s+\d{4,6}\s+(?!(?:north|south|east|west)\b)[a-z]{3})"  # "867 26635 Pioneer Ave" is number 26635
    r"(?!\d{1,2}[ \t]*\n)"  # the 15 of an interstate on a map, over the name of another road
    r"(?:(?:[NSEW]\d{1,3})?[NSEW])?\d{1,6}(?:-\d+)?(?:\s+[13]/[24]\b)?"  # Wisconsin's "N92W14612", Austin's "16300 1/2"
    # and not the end of "100,000 SF" or "9:00 AM", or the 3 of "Building 3" and "Option 3 - " with the real one after it
    # nor the road in "Interstate 55 and Cicero Avenue" and "Hwy 99 & 7th Standard Road"
    r"(?!\s*(?:amps?|volts?|kva|[ap]\.?m|s\.?f|sq\.?\s*f(?:ee)?t|square\s+f(?:ee|oo)t)\b|[ \t]*\n\s*\d|[ \t]*\n[ \t]*\n|\s+[-–—]\s+\d"
    r"|\s*&|\s+(?:and|at|off|near|(?-i:via))\b)"
)
# "4100-A Industrial Pkwy" is an address, and "2000A SERVICE ON MAIN ST" isn't
LETTERED = (
    rf"(?<![,.])[1-9]\d{{0,5}}-?[A-HR]\s+(?:{SIDE}\s+)?"
    r"(?:(?!(?:service|panel|power|phase|heavy|switch|electric|volt)|(?:on|at|near|with|and|is|from)\b)"
    rf"(?:(?-i:[A-Z])|\d+(?:st|nd|rd|th)\b)[\w.'’-]*\s+){{1,4}}?{WAY}\b\.?"
)
# "20 min Kendall Square", "3.5 miles", "30 mile drive" and "79 trailer positions" are no part of a street's name
NAME = r"(?:(?!(?:min(?:ute)?s?|mile\s+(?:drive|radius)|million|positions?|stalls)\b|\d+\.\d)[A-Za-z0-9.'’&-]+\s+)"
# "FM 2148", "CR 124A", "State Hwy 48", "US 31" and "County Road H"
ROUTE = (
    r"(?:old\s+)?(?:(?:(?:u\.?s\.?|state|st\.?|county|co\.?|cty\.?|texas)\s+)?(?:hwy|highway|road|rd|route|rte|rt)\.?"
    r"|fm|rm|cr|sh|sr|us|farm\s+to\s+market)\s+(?:(?:hwy|highway|road|rd)\s+)?(?:\d{1,4}|(?-i:[A-Z])\d{1,2})[A-Z]?\b(?!\s+(?:docks?|doors?|acres?)\b)"
    r"|(?:county|co\.?|cty\.?)\s+(?:road|rd|hwy|highway)\.?\s+[A-Z]{1,2}\b"
    # "1376 OH 598" and "N4365 Wisconsin 73", but not "400 OR 600"
    r"|(?<=\d\d\d )(?-i:OH|WI|MI|MN|IL|PA|NY|NJ|TX|FL|GA|NC|SC|TN|KY|MO|MS|VA|WV|Ohio|Wisconsin|Michigan|Minnesota|Illinois|Pennsylvania"
    r"|Texas|Florida|Georgia|Tennessee|Kentucky|Missouri|Mississippi|Virginia|Indiana|Iowa|Kansas)\s+\d{1,3}\b"
)
# What can follow it: "Highway 60", "Main St N", "Highway 79 Bypass South". A side in full letters has to end the address,
# since "100 Main Street North Las Vegas" is in North Las Vegas. In "12 Oak Ave. 6 docks" a new sentence starts
TAIL = (
    r"(?:\s+(?:(?<!\.\s)\d{1,4}[A-Z]?|[NSEW]{1,2})\b(?![.,]\d|\s*\+?-?\s*(?:sf|sq|amps?|k|x|volts?|acres?|kva|mw)\b"
    r"|\s*(?:['’′]|(?:docks?|doors?|days?|weeks?|months?|years?|clear|feet|ft|trailers?|stalls?|construction|built)\b))){0,2}"
    r"(?:\s+(?:extension|ext|bypass|business)\b)?"
    r"(?:\s+(?:(?:north|south)(?:east|west)?|east|west)\b(?=\s*(?:[,;|\t\n(–-]|\Z)))?"
)
STREET = re.compile(
    rf"(?<![\w$#-])(?<!\d\.)(?<!interstate )(?<!loop )(?!(?<=\d,)\d{{3}}\b)(\d{{1,6}}\s+{SIDE}\.?\s+\d{{2,5}}\s+{SIDE}\b"  # Utah's "8080 West 1400 N."
    rf"|{HOUSE}\s+(?:{SIDE}\s+)?(?:{ROUTE}|(?:avenue|ave|road|rd|highway|hwy)\s+[A-Z]\b(?![’']))(?:\s+(?:road|rd)\b)?{TAIL}"
    rf"|{HOUSE}\s+(?:(?:old|[ns][ew]|{SIDE})\.?\s+){{0,2}}(?:st|saint)\.?\s+[a-z'’-]{{3,}}\s+(?:{SIDE}\s+)?(?:{WAY}|wy)\b\.?{TAIL}"
    rf"|{HOUSE}\s+(?:{SIDE}\s+)?{WAY}\b\.?[ \t]+(?:[A-Za-z.'’-]+\s+){{1,4}}?{WAY}\b\.?{TAIL}"  # Dr King, St Louis
    rf"|{HOUSE}\s+(?:avenue|ave)\s+(?:of\s+)?(?:the\s+)?[A-Za-z]{{3,}}"  # "Avenue of Industries"
    rf"|{LETTERED}"
    # and a name can end in a way of its own: "16725 West Park Circle Drive"
    rf"|{HOUSE}\s+{NAME}{{0,5}}?{WAY}\b\.?(?:\s+(?!(?:ct|st)\b(?!\s*(?:[,;|\t\n–-]|\Z))){WAY}\b\.?){{0,2}}(?:\s+industrial\s+{WAY}\b\.?)?{TAIL})",
    re.I,
)
LETTERED = re.compile(LETTERED, re.I)
FEET = r"(?:sq\.?[\s/-]*f(?:ee|oo)?t(?:age)?|[rgu]?\.?s\.?[\s/]?f|sq[ua]{2}re[\s-]+(?:f(?:ee|oo)t(?:age)?|ft)|ft[ \t]?[2²])"
METERS = r"(?:sq\.?\s*m(?:t?rs?|et(?:er|re)s?)?|s\.?m|m\s?[2²]|square\s+met(?:er|re)s?)"
IN_FEET, IN_METERS = (re.compile(rf"(?<![A-Za-z]){unit}\b", re.I) for unit in (FEET, METERS))
SQFT_IN_SQM = 10.7639
# "10,500 ft, one drive-in" is a size too, when nothing else in the text is
PLAIN_FEET = re.compile(
    r"(?<![\d.,])(?P<n>\d{1,3},\d{3}|\d{2,3}(?=k))(?P<k>k)?[ \t]*(?:ft|feet)\b\.?"
    r"(?![ \t]*(?:from|to|off?|away|along|long|deep|wide|tall|high|above|elevation|runway|rail|x|×|\d))",
    re.I,
)
A_LENGTH = re.compile(
    r"\b(?:runways?|rail|frontage|elevation|altitude|trench|pipe\w*|cable|depth|width|length|within)\b", re.I
)
SIZE = re.compile(
    rf"(?<![\d.,])(?P<n>{N})(?:[-‑](?=[a-z])|\s*)(?:(?P<k>k|m|million)(?:[-‑]|\s*))?(?:\+(?!/)\s*)?(?:rentable\s+)?(?:\+/-\s*|±\s*)?"
    rf"(?:{FEET}|(?P<m>{METERS}))\b(?:\.(?=\s+(?:of|on)\b))?",
    re.I,
)
# "SF: 200,000" and "Size: 50,000 - 200,000", with no unit after it
SIZE_FIRST = re.compile(
    rf"\b(?:{FEET}|(?P<m>{METERS})|size|rba|gla)\b\.?\)?(?:[ \t]+(?:available|avail\.?|vacant|total|for[ \t]+(?:sub-?)?lease))?\s*[:=]\s*(?:[±+/~-]+\s*)?(?:\d{{1,3}},\d{{3}}\s*(?:[-–]|to\b)\s*(?=\d{{1,3}},\d))?"
    r"(?P<n>\d{1,3}(?:,\d{3})+|\d{4,7}|\d+(?:\.\d+)?(?=\s*k\b))"
    rf"(?:[ \t]*(?P<k>k\b))?(?![\d,.]*\d|[ \t]*(?:[-–]|to\b)[ \t]*\d{{1,3}},\d|[ \t]*(?:{FEET}|{METERS}|acres?|ac|k|m|million)\b)",
    re.I,
)
# ---------- which sizes are the building's ----------

LAND = r"(?:land|lots?|plot|site|yard|parcel)\b"
LOTS = rf"{LAND}(?:[ \t]+(?:size|area))*"
# "Lot size: 543,000 SF", "543,000 SF of land" and "a 543,000 SF" with its "lot" on the next line
LAND_BEFORE = re.compile(
    rf"\b{LAND}(?:[ \t]+(?:size|area|of|is))*(?:[ \t]*\(?{FEET}\b\.?)?[^\w\n]{{0,3}}(?<!,)(?<!,\s)\Z|\b{LAND}\s+(?:(?:size|area)\s+)?of\s+[±+/~-]*\Z",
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
# "11.87 ACRES (348,573 SF)" is the land, also when somebody got the sum wrong
IN_ACRES = re.compile(rf"{ACRES}[ \t]*\([±+/~-]*\Z", re.I)
ACRES_AFTER = re.compile(rf"[ \t]*[^\w\s]?[ \t]*(?:(?:or|approx\w*|about)\.?[ \t]+)?[±+/~-]*{ACRES}", re.I)
# In a flyer the words for a size are often on a line of their own, over it or under it: "Lot Size", then "543,000 SF"
JUST_BEFORE = re.compile(r"(?:^|\n)[^\w\n]*(?:(?:approx\w*|about|total)\W+)?\Z", re.I)
JUST_AFTER = re.compile(r"[^\w\n]*(?=\n|\Z)")
LABEL = (
    r"(?:[a-z./]+[ \t]+){0,3}?(?:size|area|building|warehouse|space|available|feet|footage|sq\.?[ \t]*ft|s\.?f|rba|gla)"
    rf"|(?:[a-z.]+[ \t]+){{0,2}}{LAND}"
)
LABEL_OVER = re.compile(
    rf"(?:^|\n)[^\w\n]*({LABEL})(?:[ \t]*\({FEET}\.?\))?[^\w\n]*\n\W*(?:(?:approx\w*|about|total)\W+)?\Z", re.I
)
LABEL_UNDER = re.compile(rf"[^\w\n]*\n\W*({LABEL})[^\w\n]*(?=\n|\Z)", re.I)
LAST_WORD = re.compile(rf"[ \t]*\n\W*{LAND}[^\w\n]*(?=\n|\Z)", re.I)
SIZED = re.compile(r"(?:size|area|building|warehouse|s\.?f|feet|footage)\Z", re.I)
# "Parking area: 210,000 SF" and "130,000 SF of paved outside storage"
OUTSIDE = r"(?:(?:paved|fenced|secured?|gravel|concrete|lit)[ \t]+){0,2}(?:outdoor|outside|exterior)[ \t]+(?:storage|space|area|yard|parking)"
OUTSIDE_BEFORE = re.compile(rf"\b(?:parking[ \t]+(?:area|lot|field)|{OUTSIDE})[ \t]*[:=–-][ \t]*\Z", re.I)
OUTSIDE_AFTER = re.compile(rf"[ \t]*(?:of[ \t]+)?{OUTSIDE}\b", re.I)
# "Proposed building: 150,000 SF" beside one that stands
PLANNED = re.compile(
    r"\b(?:(?:proposed|planned|future)[ \t]+(?:building|warehouse|addition|expansion|phase|size)|expansion[ \t]+area)"
    r"(?:[ \t]+(?:of|size))?[ \t]*[:=–-]?[ \t]*(?:up[ \t]+to[ \t]+)?\Z",
    re.I,
)
FIELD_NAME = re.compile(r"[ \t]*(?:available|avail|vacant|total|for[ \t]+(?:sub-?)?lease|[:=])", re.I)
# "Divisible to 40,000 SF" and "min. 40,000 SF" are the smallest piece somebody could take
DIVISIBLE = re.compile(
    r"\b(?:(?:sub)?divi[sd]\w*|demis\w*|min(?:imum)?(?:[ \t]+(?:divi[sd]\w*|size|sf|space|lease))?)\b\.?"
    r"(?:[ \t]+(?:down|in|into|to|from|by|as|low|small|units?|suites?|spaces?|of|size|sf))*[ \t]*[:=–-]?[ \t]*[±+/~-]*\Z",
    re.I,
)
A_LOT = re.compile(rf"(?:(?:total|approx\w*|gross|net|overall)\.?[ \t]+){{0,2}}{LOTS}", re.I)
# "Can expand to 400,000 SF" is a building that isn't there yet. "Expanded to 400,000 SF in 2019" is
NOT_BUILT = re.compile(
    r"\b(?:expandable|(?:can|could|may|will|to)[ \t]+(?:(?:be|easily)[ \t]+){0,2}expand(?:ed)?|for[ \t]+expansion"
    r"|expansion[ \t]+(?:potential|possible|option|up))[ \t]+(?:[a-z]+[ \t]+){0,2}?(?:to|by|of|additional|another)[ \t]+"
    r"(?:(?:over|about|nearly|approx\w*\.?|more[ \t]+than)[ \t]+)?[±+/~-]*\Z"
    r"|\bexpansion[ \t]+of[ \t]+up[ \t]+to[ \t]+[±+/~-]*\Z"
    r"|\bexpan(?:dable|sion)(?:[ \t]+(?:potential|possible|option|up|to))?[ \t]*:[^\n\d]{0,20}\Z"
    r"|\b(?:possible|potential|future)[ \t]+expansion[ \t]+(?:up[ \t]+)?to[ \t]+[±+/~-]*\Z"
    r"|\bexpansion\b(?:(?!\.\s)[^\n]){0,40}\bfor[ \t]+a[ \t]+total[ \t]+of[ \t]+[±+/~-]*\Z"
    r"|\bzoning[ \t]+allows?[ \t]+(?:for[ \t]+)?(?:up[ \t]+to[ \t]+)?[±+/~-]*\Z",
    re.I,
)
# "Part of a three building, 1,200,000 SF park"
PART_OF = re.compile(r"\b(?:part[ \t]+of|(?:with)?in)[ \t]+(?:an?|the)[ \t]+(?:[\w-]+,?[ \t]+){0,3}[±+/~-]*\Z", re.I)
# "One of three buildings totaling 610,000 SF" and "an industrial park planned for more than 14 MSF"
ALL_OF_IT = re.compile(
    r"\bpart[ \t]+of[ \t]+(?:an?|the)[ \t]+(?:[\w-]+,?[ \t]+){0,3}[±+/~-]*\Z|"
    r"(?:\bone[ \t]+of[ \t]+(?:[\w-]+[ \t]+){1,3}buildings\b|\b(?:two|three|four|five|six|\d{1,2})[ \t]+(?:[\w-]+[ \t]+){0,2}buildings\b|\b(?:park|project|development|portfolio)\b)"
    r"(?:(?!\d{3})[^.;\n]|\n(?!\n)){0,30}?\b(?:totall?ing|total[ \t]+of|planned[ \t]+for|spanning|comprising)\s+"
    r"(?:(?:more[ \t]+than|over|up[ \t]+to|approx\w*\.?|about|nearly)[ \t]+)?[±+/~-]*\Z",
    re.I,
)
A_PARK = re.compile(r"\+?[ \t]*(?:[a-z-]+[ \t]+){0,2}(?:park|campus|portfolio|development)\b", re.I)
# "a 1.2 million SF master planned campus" and "a park with over 3 million SF" are big enough to say so without "part of"
BIG_PARK = re.compile(
    r"\+?[ \t]*(?:(?!(?:in|at|on|near|within|inside|with|and|for|building|bldg|warehouse|facility)\b)[a-z-]+,?[ \t]+){0,4}?"
    r"(?:park|campus)\b",
    re.I,
)
BEHIND_PARK = re.compile(
    r"\b(?:park|campus)\b[^.\n\d]{0,25}\b(?:with|has|home[ \t]+to|of|totals?|totaling)[ \t]+(?:(?:over|more[ \t]+than|about|some)[ \t]+)?\Z",
    re.I,
)
# "Office: 8,500 SF" and "5,000 SF of office" are a part of a warehouse. "200,000 SF office/warehouse" isn't
OFFICE, SMALL = r"(?:offices?|mezz(?:anine)?)\b", 20_000
OFFICE_BEFORE = re.compile(
    rf"(?:^|[\n,;|(.•–—-])[ \t]*{OFFICE}(?:[ \t]+(?:size|area|space))?[ \t]*[:=–-]?[ \t]*\Z", re.I
)
OFFICE_AFTER = re.compile(
    rf"[ \t]*(?:\(|of[ \t]+)?{OFFICE}(?:[ \t]+space)?[ \t]*(?=$|[\n,.;|)]|and[ \t]+(?:an?\b|\d)|[+&][ \t]*\d)", re.I
)
A_BUILDING = re.compile(r"[ \t]*(?:building|bldg|warehouse|facility)\b", re.I)
# "8 million sq. ft." of a whole market. A building that big is "a 1.2M SF warehouse"
MILLIONS = re.compile(r"m|million", re.I)
OF_A_BUILDING = re.compile(
    r"[ \t]*(?:[a-z-]+,?[ \t]+){0,4}?(?:building|bldg|warehouse|facility|distribution|plant)\b", re.I
)


# "Next to a 500,000 SF Amazon" and "in a submarket with 62,000,000 SF" are about something else
NEIGHBOR = re.compile(
    r"\b(?:next(?:[ \t]+door)?[ \t]+to|adjacent[ \t]+to|near(?:by)?|across[ \t]+from|beside|(?:sub)?market[ \t]+(?:with|of|has))"
    r"[ \t]+(?:(?:an?|the|new|over|about)[ \t]+){0,2}[±+/~-]*\Z",
    re.I,
)
# and so is everything after "Neighbors include", up to the end of the sentence
NEIGHBORS = re.compile(
    r"\b(?:neighbou?rs|(?:nearby|area|surrounding|neighbou?ring|adjacent)[ \t]+(?:tenants|occupiers|users|companies|businesses))\b"
    r"[ \t]*(?::|(?:are|include|including|such[ \t]+as|like)\b)(?:(?!\.\s)[^\n])*\Z",
    re.I,
)
A_ZIP = re.compile(r"\b[A-Z]{2}[ \t]+\d{5}\Z")
BIGGEST = 10_000_000  # square feet. No building in the country is this big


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
    feet, meters, offices, planned, parks, lots, told, under = [], [], [], [], [], [], 0, False
    found = sorted([*SIZE.finditer(text), *SIZE_FIRST.finditer(text)], key=re.Match.start)
    for m in found:
        start = max(0, m.start() - 30)
        if m.re is SIZE and A_ZIP.search(text, start, m.end("n")) and re.match(r"[ \t]*:", text[m.end() :]):
            continue  # "Tazewell, TN 37879 Square Feet: 34,500"
        if "\n" in m[0] and m.re is SIZE and FIELD_NAME.match(text, m.end()):
            # "Indianapolis, IN 46268", with "SF Available: 60,000" on the next line, and not a size over its own words
            if re.fullmatch(r"\d{5}", m["n"]) or re.match(r"[^\n]*\d", text[m.end() :]):
                continue
        land = LAND_BEFORE.search(text, max(told, start), m.start()) and not A_BUILDING.match(text, m.end())
        land = land or OUTSIDE_BEFORE.search(text, start, m.start())
        after = LAND_AFTER.match(text, m.end()) or OUTSIDE_AFTER.match(text, m.end())
        lot, end = labeled(text, m, told, under)
        under = under or end > m.end()
        told = after.end() if after else end  # "of land" is about one size, not the next one too
        n = number(m["n"]) * many.get((m["k"] or "").lower(), 1) * (SQFT_IN_SQM if m["m"] else 1)
        acres = ACRES_BEFORE.search(text, start, m.start()) or ACRES_AFTER.match(text, m.end())
        acres = acres and abs(float(acres[1]) * ACRE / n - 1) < 0.04
        acres = acres or IN_ACRES.search(text, start, m.start()) and re.match(r"[ \t]*\)", text[m.end() :])
        park = PART_OF.search(text, max(0, m.start() - 60), m.start()) and A_PARK.match(text, m.end())
        if land or after or lot or acres or park or NOT_BUILT.search(text, max(0, m.start() - 60), m.start()):
            lots += [(round(n), m.start("n"))] if land or after or lot or acres else []
            continue
        if NEEDED.search(text[max(0, m.start() - 60) : m.start()]) and not SUITED.search(text[: m.start()][-120:]):
            continue
        near = text[max(0, m.start() - 50) : m.start()]
        if n >= BIGGEST or NEIGHBOR.search(near) or NEIGHBORS.search(text[max(0, m.start() - 200) : m.start()]):
            continue
        if (
            PLANNED.search(near)
            or DIVISIBLE.search(near)
            or ALL_OF_IT.search(text[max(0, m.start() - 110) : m.start()])
        ):
            planned.append((round(n), m))
            continue
        if n >= 500_000 and (
            BIG_PARK.match(text, m.end())
            or MILLIONS.fullmatch(m["k"] or "")
            and not OF_A_BUILDING.match(text, m.end())
            or BEHIND_PARK.search(text[max(0, m.start() - 60) : m.start()])
        ):
            parks.append((round(n), m))
            continue
        # In "1200 Commerce Dr - Office - 18,000 SF" it is what kind of building this is
        kind = re.search(rf"\S +[–—-] +{OFFICE} +[–—-] +\Z", text[start : m.start()], re.I)
        if n < SMALL and not kind and OFFICE_BEFORE.search(text, start, m.start()):
            continue
        office = n < SMALL and OFFICE_AFTER.match(text, m.end())
        (offices if office else meters if m["m"] else feet).append((round(n), m))
    # "On a plot of 128,000 SF", and then once more in a column that lost its words
    others = [(n, m) for n, m in feet if all(n != lot or m.start("n") == at for lot, at in lots)]
    feet = others if max((n for n, _ in others), default=0) > max(lots, default=(0, 0))[0] / 4 else feet
    plain = [
        (round(number(m["n"]) * (1000 if m["k"] else 1)), m)
        for m in PLAIN_FEET.finditer(text)
        if not A_LENGTH.search(text[max(0, m.start() - 30) : m.end() + 15])
    ]
    return feet or meters or planned or parks or (offices if len(found) == 1 else []) or ([] if found else plain[:1])


def times(m: re.Match) -> int:
    """How many services it counts: 2 for "(2) 2,000 amp" and "dual 2,000A", and 0 for "Doors: 24 - 400 amps"."""
    if not m[1] or not m[1].isdigit():
        return WORDS.get((m[1] or "").lower(), 0)
    text, start = m.string, m.start(1)
    own = FIRST.search(text, max(0, start - 30), start) or MANY.match(text, m.end())
    bare = len(m[1]) == 1 and own and not re.search(r"[\n)]", text[start : m.start(2)])
    return int(m[1]) if bare or MARKED.match(text, start) else 0


# "Suite 200A" and "Exit 175A", but not "each unit 200A"
A_DOOR = re.compile(
    r"(?<!each )(?<!every )(?<!per )\b(?:suite|ste|unit|building|bldg|exit|toll|lot)\.?[ \t]*#?[ \t]*\Z", re.I
)


# "Roof replaced 2014 A new membrane". No service is 2,014 amps, but plenty are 2,000
A_YEAR = re.compile(r"(?!2000)(?:19[5-9]|20[0-4])\d[ \t]+a[ \t]+[a-z]", re.I)


def amps_in(text: str) -> list[re.Match]:
    """Every number of amps, "400 amps" or "Amps: 400", in the order they come."""
    first = [*AMPS_FIRST.finditer(text), *AMPS_LEAD.finditer(text)]
    named = {m.start() for m in first}  # the word in "248,738 - Amps: 400" is about what follows it
    door = lambda m: m[0][-1] in "aA" and A_DOOR.search(text[max(0, m.start(2) - 16) : m.start(2)])
    last = [
        m
        for m in AMPS.finditer(text)
        if named.isdisjoint(range(*m.span()))
        and not LETTERED.match(text, m.start(2))
        and not A_YEAR.match(text, m.start(2))
        and not door(m)
    ]
    return sorted(first + last, key=re.Match.start)


# "A: 600 V: 277/480 O: 3 W: 4" and "2500/277-480/3/4" are amps, volts, phases and wires
TIGHT = re.compile(
    r"\ba(?:mps?)?\s*:\s*([\d,]+)\s*a?\s+v(?:olts?)?\s*:\s*(?:\d{3}\s*[/-]\s*)?(\d{3})\b"
    r"|(?<![\d/.,-])([1-9]\d{2,3}|\d{1,2},\d{3})\s*/\s*(?:(?:120|277)\s*[-/]\s*)?(208|240|480|600)\s*/\s*[13]\b(?:\s*/\s*[34]\b)?(?![/.\d])",
    re.I,
)


# "Expandable to" at the end of a line, with "4,000 AMPS" on the next one
GOES_ON = re.compile(
    r"\b(?:to|for|of)[ \t]*\n(?=[ \t]*[(~±+]?[ \t]*\d)|(?<=[a-z])[ \t]*\n(?=[ \t]*(?:up[ \t]+)?to[ \t]+[~±]?\d)", re.I
)
SOME_AMPS = r"(?:[1-9]\d?,\d{3}|[1-9]\d{2,3})"
BOTH = re.compile(rf"(?<![\d.,/-])({SOME_AMPS})(?=[ \t]*(?:&|\+|and)[ \t]*{SOME_AMPS}[ \t]*-?(?:amps?|a)\b)", re.I)


COUNT_COMMA = re.compile(
    r"\b(two|three|four|five|six),(?=[ \t]+[\d,.]+[ \t]*-?[ \t]*(?:kva|mva)\b)", re.I
)  # "two, 1,000 kVA"


def spelled(text: str) -> str:
    """The same text with "1600A/480V" and "2,000 & 1,600 amps" written out."""
    text = GOES_ON.sub(lambda m: m[0].replace("\n", " "), text)
    text = COUNT_COMMA.sub(r"\1", BOTH.sub(r"\1 amps", text))
    return TIGHT.sub(lambda m: f"{m[1] or m[3]} amps {m[2] or m[4]} volts", text)


def volts(text: str) -> list[float]:
    """Every voltage it names, without the ones somebody could still get when another is there."""
    out = [number(v) for pair in VOLTS_FIRST.findall(text) for v in pair if v]
    later = []
    for m in (*SEVERAL.finditer(text), *VOLTS.finditer(text)):
        still = NO_VOLTS.search(text[max(0, m.start() - 45) : m.start()]) or NO_VOLTS_AFTER.match(text, m.end())
        into = later if still else out
        if m.re is SEVERAL:
            into += map(float, re.findall(r"\d{3}", m[0]))
        else:
            into += [number(v) * (1000 if m[3].lower() == "kv" else 1) for v in m.group(1, 2) if v]
    real = lambda told: [v for v in told if 120 <= v <= 35_000]
    return real(out) or real(later)


# "Suite 200: 60,000 SF, 800 amps", "Power to suite: 800 amps", "Tenant power: 800 amps" and "dedicated 800 amps"
A_SUITE = r"(?:(?:available|vacant|leased)[ \t]+)?(?:suite|unit|space|premises)"
ELECTRIC = r"(?:power|service|electric\w*|amps|amperage)"
OWN_BEFORE = re.compile(
    rf"(?:(?<!each )(?<!every )(?<!per )(?:\b(?:suite|unit)[ \t]+#?(?:\d\w*|[a-z])\b[^.;\n]*|\b{A_SUITE}[ \t]+(?:(?:is|has|comes|its"
    rf"|own|separately|metered|served|with|by|includes|an?|the|dedicated|{ELECTRIC})\b[ \t]*)+)"
    rf"|\b{ELECTRIC}[ \t]+(?:to|for|in|at)[ \t]+(?:the[ \t]+|this[ \t]+)?{A_SUITE}|\btenant'?s?[ \t]+{ELECTRIC}|\bdedicated"
    r"|\bseparately[ \t]+metered[.,;]?)[ \t]*[:=–-]?[ \t]*\Z",
    re.I,
)
OWN_AFTER = re.compile(
    rf"\b(?:for|to|in|at|serving|serves)[ \t]+(?:the[ \t]+|this[ \t]+)?{A_SUITE}\b|\b(?:separately|sub-?)[ \t]?metered"
    r"|\A[^\w\n]*\((?:suite|unit|space)\)",
    re.I,
)
# "SUITE 100" or "Space Features" on a line of its own, over the lines about it
OWN_HEADING = re.compile(
    r"\W*(?:(?:suite|unit)[ \t]+#?[\w-]{1,6}|(?:suite|unit|space)[ \t]+(?:features|details|highlights|information|info|notes))\W*",
    re.I,
)
OF_ALL = re.compile(r"\b(?:building|bldg|property|total|facts|rba|site|park)\b", re.I)


def of_suite(text: str, m: re.Match, following: int) -> bool:
    """Whether an amount of power is said to be the suite's own, by the words before it, after it or over it."""
    if OWN_BEFORE.search(text[max(0, m.start() - 90) : m.start()]):
        return True
    if OWN_AFTER.search(re.split(r"[.;\n]", text[m.end() : min(following, m.end() + 60)])[0]):
        return True
    for line in reversed(text[: m.start()].split("\n")[-8:]):
        if OF_ALL.search(line) or (not line.strip() and text[: m.start()].split("\n")[-1] != line):
            return False
        if OWN_HEADING.fullmatch(line):
            return True
    return False


STOP = re.compile(r"\n|[.;](?=\s)|•")


def around(text: str, m) -> str:
    """The sentence an amount stands in, or the words nearest to it in a long one."""
    first = max((stop.end() for stop in STOP.finditer(text, 0, m.start())), default=0)
    last = next((stop.start() for stop in STOP.finditer(text, m.end())), len(text))
    if last - first > 110:
        first = max(first, text.find(" ", m.start() - 50)) if m.start() - first > 50 else first
        last = text.rfind(" ", m.end(), m.end() + 50) if last - m.end() > 50 else last
    return " ".join(text[first : max(last, m.end())].split()).strip(" -*,")


def also(text: str, taken: list[float]) -> list[int]:
    """The other amounts it names, for a reader who knows better: "3,000 amps after the upgrade", or the flyer's number."""
    told = [round(number(m[2]) * (1000 if m[3] else 1)) for m in amps_in(text) if not m[0].endswith(" a")]
    return [n for n in dict.fromkeys(told) if 200 <= n <= 20_000 and n not in taken][:4]


def power(text: str) -> dict:
    """The service in amps and volts. Megawatts and transformer sizes are turned into the amps that carry them."""

    def real(m) -> bool:
        # Only the words in the same part of the sentence speak about it
        before = re.split(r"[;\n]", text[max(0, m.start() - 60) : m.start()])[-1]
        after = re.split(r"[;\n]", text[m.end() : m.end() + 60])[0]
        said = ONLY_AFTER.split(re.split(r",(?!\d)", before)[-1])[-1], APART.split(re.split(r",(?!\d)", after)[0])[0]
        close = said[0][-25:] + m[0] + said[1][:25]
        unbuilt = (
            NOT_YET.search(about_it(before))
            or ONCE_GROWN.search(before)
            or NOT_YET_EITHER.search(after)
            or COULD_BE.search(after)
            or LATER.match(after)
        )
        year = BY_YEAR.match(after)
        offered = now and ON_OFFER.match(after)
        line = re.split(r"[.;\n](?!\d)", text[max(0, m.start() - 90) : m.start()])[-1]
        target = ON_THE_WAY_TO.search(before) and amps_in(line) and not GREW.search(line)
        # A panel or one suite with fewer amps doesn't make the building's own a plan
        whole = lambda o: not GEAR.match(text[o.end() :]) and not GEAR_BEFORE.search(text[: o.start()][-30:])
        others = [o for o in amps_in(text) if o.start() != m.start()] if SOMEDAY.search(before) else []
        rest = [number(o[2]) for o in others if whole(o)]
        target = target or DENIED.search(before) or any(100 <= n < number(m[2]) for n in rest)
        need = (NEEDED.search(before) or NEEDED_AFTER.match(after)) and not SUITED.search(line)
        need = (
            need
            or ELSEWHERE.match(after)
            or THEIRS.search(before)
            or ASKED.search(before)
            and re.match(r"[^.!\n]*\?", after)
        )
        need = need or m.re is MW and (USED.search(before) or USED_AFTER.match(after))
        future = unbuilt or year and int(year[1]) > date.today().year or offered or target
        return not (future or need or NOT_IT.search(close))

    text, each = spelled(text), []
    now = any(TODAY.match(text, m.end()) or TODAY_TOO.search(text, 0, m.start()) for m in amps_in(text))
    told = volts(text)
    low = [v for v in told if v <= 600]
    v = max(low) if low else service.VOLTS

    every = amps_in(text)
    every = [m for m in every if IN_FACT.search(text[max(0, m.start() - 40) : m.start()])] or every

    def at(m) -> float:
        """The voltage next to an amount, when a listing has more than one of each."""
        if len(set(low)) < 2 or len(every) < 2:
            return v if low else max(told, default=service.VOLTS)
        i = next(i for i, o in enumerate(every) if o.start() == m.start())
        ahead = re.split(r"[;\n]", text[m.end() : every[i + 1].start() if i + 1 < len(every) else m.end() + 40])[0]
        back = re.split(r"[;\n]", text[every[i - 1].end() if i else 0 : m.start()][-25:])[-1]
        first = re.split(r"[;\n]", text[: every[0].start()][-25:])[-1]
        near = (volts(back), volts(ahead)) if volts(first) else (volts(ahead), volts(back))
        return max([x for x in near[0] or near[1] if x <= 600], default=v)

    def over_its_word(m) -> bool:
        above, _, line = text[: m.start(2)].rpartition("\n")
        dated = re.search(r"\b(?:year|built|renovated|suite|unit)\b", above.rpartition("\n")[2], re.I)
        return not line.strip(" \t±~+") and not dated and bool(CALLOUT.match(text, m.end(2))) and number(m[2]) <= 10_000

    def amps(gear: bool, bus: bool = False) -> list:
        out = []
        for m in filter(real, every):
            before, after = text[max(0, m.start() - 60) : m.start()], text[m.end() :]
            # "Suite 200 a great spot" is not a service
            word = m.re is AMPS and (
                m[0][-2:] == " a"
                and not re.match(r"/|,\s*(?:\d{3}/)?\d{3}\s*v\b", after, re.I)
                or "\n" in text[m.start(2) : m.end()]
                and not WRAPPED.search(m[0])
                and not over_its_word(m)
            )
            part = GEAR.search(after) and not MAIN.match(after) or PULL.match(after) or before.endswith("each with ")
            one = number(m[2]) * (1000 if m[3] else 1)
            part = part and not gear or SUB_PANEL.match(after)
            if one < 100 or word or part or BUS.match(after) and not bus:  # the small ones are outlets
                continue
            many = int(x[1]) if (x := TWICE.match(after)) else times(m) or 1
            among = SUITES_OF.search(before)
            if EACH_BEFORE.search(before) or EACH_AFTER.match(after) or among and EACH.match(after):
                each.append(one)
                count = among and among[1]
                if not count and many < 2:
                    continue
                many = max(many, int(count) if (count or "").isdigit() else WORDS.get((count or "").lower(), 1))
            elif many > 1 and (IN_ALL.match(after) or A_DUAL_FEED.match(m[0]) and not EACH.match(after)):
                many = 1
            elif many > 1 and COUNT_ONLY.search(text[m.start(1) : m.start(2)]):
                more = next((o for o in every if o.start() >= m.end()), None)
                if (
                    more
                    and not times(more)
                    and (
                        JOINED.fullmatch(text[m.end() : more.start()])
                        or text[m.end() : more.start()].strip() in ("and", ",")
                    )
                ):
                    many = 1
            out.append((many * one, at(m), m))
        return out

    def megawatts() -> list:
        # The first number of "2 MW to 10 MW" and "2-10 MW" is all that is sure
        least = lambda m: r[1] if (r := A_RANGE.search(text[max(0, m.start() - 16) : m.start()])) else m[1]
        mw = lambda m: number(least(m)) / (1 if m[2].lower().startswith("m") else 1000)
        return [(service.amps_for(mw(m), v), v, m) for m in filter(real, MW.finditer(text))]

    def transformers() -> list:
        mva = lambda m: (times(m) or 1) * number(m[2]) / (1 if m[3].lower() == "mva" else 1000)
        return [
            (service.amps_of(mva(m), v), v, m)
            for m in filter(real, KVA.finditer(text))
            if not STEP_DOWN.match(text, m.end())
        ]

    # What the listing says of the service itself comes first, and a panel or switchgear only when it says nothing else
    for look in (lambda: amps(False), megawatts, transformers, lambda: amps(True), lambda: amps(True, True)):
        found = [f for f in look() if 100 <= f[0] <= 400_000]
        if found:
            break
    if not found:
        nothing = {"amps": None, "volts": None, "quote": "", "own": None}
        return {**nothing, "each": max(each, default=None), "also": also(text, each)}
    # Two services at two voltages don't add up in amps, so the stronger one speaks for the building
    strong = max(f[0] * f[1] for f in found)
    at_ = next(f[1] for f in found if f[0] * f[1] == strong)
    found = [f for f in found if f[1] == at_]
    # "1x 1,800 amp ... 1x 4,000 amp" are two services that add up
    counted = [(times(f[2]), f[0]) for f in found if f[2].re is not MW and times(f[2])]
    # and the same two in the highlights and again in the table are still two
    counted = [a for _, a in (counted[:1] if len({*counted}) == 1 and counted[0][0] > 1 else counted)]
    # and so are "2,000A + 2,600A"
    runs = [[found[0]]]
    for a, b in zip(found, found[1:]):
        between = text[a[2].end() : b[2].start()] if a[2].end() <= b[2].start() else "no"
        joined = (
            JOINED.fullmatch(between) or COUNTED_AND.search(text[: a[2].start(2)]) and between.strip() in ("and", ",")
        )
        runs[-1].append(b) if joined else runs.append([b])
    together = max(sum(f[0] for f in run) for run in runs)
    most, _, m = max(found, key=lambda f: f[0])
    starts = [f[2].start() for f in found]
    own = [f[0] for f in found if of_suite(text, f[2], min([a for a in starts if a > f[2].start()], default=len(text)))]
    # 225 amps stays 225, and what megawatts or a transformer come to is rounded
    even = lambda amps: float(round(amps, -1 if any(f[2].re in (MW, KVA) for f in found) else 0))
    return {
        "own": even(max(own)) if own else None,  # the suite's, when the words say so
        "amps": even(max(most, sum(counted), together)),
        "volts": at_,
        "each": None,  # one suite's, when that is all it says
        "quote": around(text, m),
        "also": also(text, [most, *(f[0] for f in found if f[0] == most), sum(counted), together, *own]),
    }


# "Available space: 60,000 SF", "Sublease: 60,000 SF", "Suite 200 - 60,000 SF" and LoopNet's "1st Floor - 200" over it
OPEN = re.compile(
    r"(?:\bspace[ \t]+(?:size|sf|area)\b[ \t]*[:=–-]?|\b(?:we|i)(?:[ \t]+have|['’]ve[ \t]+got)(?:[ \t]+about)?|\b(?:avail\w*|vacan\w*|(?:for[ \t]+)?(?:sub-?)?lease|sublet|premises)\b(?:[ \t]+(?:is|are|of|for|(?:sub)?lease|space|size|area|sf|sq\.?[ \t]*ft\.?|square[ \t]+feet|footage"
    r"|premises|total|approx\w*\.?|about|industrial|warehouse))*[ \t]*[:=–-]?"
    r"|\b(?:suite|unit)\b(?:(?:[ \t]+#?[\w-]+){0,2}[ \t]*[:=–(-]?|[ \t]+#?\d+[a-z]?,)|\b\d(?:st|nd|rd|th)[ \t]+fl(?:oor)?\b[ \t]*[,–-][ \t]*[\w-]+)"
    r"[ \t]*\n?[ \t]*[±+/~-]*[ \t]*$",
    re.I,
)
# "Suite A | 60,000 SF", "Suite 100, Industrial, 60,000 SF" and "SUITE 100" with the size on the next line. Another number
# in between, or a word about the whole building, and the size is about something else
IN_SUITE = re.compile(
    r"(?:\b(?:suite|unit)[ \t]+#?[\w-]{1,6}\b|\b\d(?:st|nd|rd|th)[ \t]+fl(?:oor)?\b[ \t]*[,–-][ \t]*[\w-]+)"
    r"(?!(?s:.)*\b(?:building|bldg|property|total|rba|site)\b)[^\n\d]*(?:\n[^\n\d]*)?\Z",
    re.I,
)
OPEN_AFTER = re.compile(
    r"[ \t]*(?:of[ \t]+)?(?:(?!expan|office|mezz)[a-z/-]+[ \t]+){0,3}?(?:is[ \t]+|are[ \t]+)?"
    r"(?:avail|vacan|remain|(?<!the )left\b|(?<=is )open\b|suite\b|unit\b|for[ \t]+(?:sub-?)?lease|(?:sub-?)?lease\b|space\b(?=[^.;\n]{0,30}\b(?:avail|vacan|(?:sub-?)?lease|(?:with)?in[ \t]+(?:an?|the)\b)))|\W*\n\W*avail\w*[ \t]*(?:space|sf|size|area)?[ \t]*(?:\n|$)",
    re.I,
)
# "Available now, 60,000 SF of cooler" is a part of the floor and not of the lease
ROOM = re.compile(
    r"[ \t]*(?:of[ \t]+)?(?:[a-z-]+[ \t]+){0,2}?(?:offices?|cooler|freezer|refrigerat\w*|cold|air[ -]?condition\w*|climate|hvac"
    r"|temperature|mezz\w*|showroom|canopy|production|manufacturing|expansion|addition|clean ?room|yard|storage)\b",
    re.I,
)
# "100,000 SF of 581,500 SF", "150,000 / 632,234 SF" and "150,000 SF sublease in 632,234 SF warehouse"
OUT_OF = re.compile(
    rf"(?<![\d.,])(\d{{1,3}},\d{{3}}(?:,\d{{3}})*)[ \t]*(?:{FEET}[ \t]*)?(?:/|(?:out[ \t]+)?of\b|(?:with)?in\b|(?:for[ \t]+)?(?:sub)?lease[ \t]+(?:with)?in\b)"
    rf"[ \t]*(?:(?:an?|the)[ \t]+)?[±+/~-]*(\d{{1,3}},\d{{3}}(?:,\d{{3}})*)[ \t]*{FEET}\b",
    re.I,
)
# "Average unit size is 11,300 SF" and "the seller occupies 30,000 SF" are not for lease
NOT_OPEN = re.compile(
    r"\b(?:(?:average|avg)\b\.?[^.;\n]*|(?:occup(?:y|ies|ied|ying)|leases|leased)\b[^.;,\n]{0,20})\Z", re.I
)


def space(text: str, found: list[tuple[int, re.Match]]) -> int | None:
    """The part of a building that is for lease, when a text says how big both are."""
    most = max((s for s, _ in found), default=0)
    words = STREET.sub(lambda m: re.sub(r"\d", "x", m[0]), text)  # "Suite 130 at 1200 Valwood Parkway is 18,000 SF"
    before = lambda m: words[max(0, m.start("n") - 80) : m.start("n")]
    says_so = lambda m: OPEN.search(before(m)) or IN_SUITE.search(before(m)) or OPEN_AFTER.match(text, m.end())
    is_open = lambda m: says_so(m) and not NOT_OPEN.search(before(m))
    part = [s for s, m in found if s < most and is_open(m) and not ROOM.match(text, m.end())]
    out_of = [m for m in OUT_OF.finditer(text) if not NOT_OPEN.search(text[max(0, m.start() - 80) : m.start()])]
    part += [round(number(m[1])) for m in out_of if 5000 <= number(m[1]) < number(m[2]) == most]
    return max(part, default=None)


# "Address: 1441 Wolf Creek Pass", for a street no rule knows
ADDRESS = re.compile(
    r"(?:^|\n)\W*(?:(?:property|street|site|building)\s+)?address\s*[:=]\s*(\d{1,6}\s+[A-Za-z][^,\n]{2,45})", re.I
)
# "14000 S Broadway" and "41 Bergen Tpke" are streets, but "Exit 8A New Jersey Turnpike" and "200 Park Plaza" under a name
# are not the building. So these count only when a text has no other street. "4801 Interstate 35" and "990 Avenida Acaso" too
RARE_WAY = re.compile(
    rf"(?<![\w.,-])(?<!exit )(\d{{2,5}}\s+(?:{SIDE}\s+)?(?:broadway\b|(?<=\d{{3}}\s)(?:(?:interstate|ih|i|us)[\s-]+\d{{1,3}}\b"
    rf"|(?:el\s+)?(?:calle|avenida|via|camino|paseo)\s+(?:de[l]?\s+(?:la\s+)?)?(?-i:[A-Z])[\w'’-]+\b(?:[ \t]+(?!(?:suite|ste|unit|bldg|building)\b)(?-i:[A-Z])[\w'’-]+\b)?)|(?-i:(?:[A-Z][\w.'’]+\s+){{1,2}}?"
    rf"(?:Turnpike|Tpke|Pointe?|Plaza|Plz))\b)(?:\s+{SIDE}\b)?)(?!\s+(?:interchange|exit|corridor|business|\d))",
    re.I,
)
FIELD = re.compile(r"\b(?:city|town|state|zip(?: ?code)?)\s*[:=]\s*", re.I)


# Where an older message starts in an email: "From: Marcy" and "On Tue, Dec 1, Marcy wrote:"
OLDER = re.compile(r"[ \t>]*(?:from:[ \t]|on [^\n]{6,90}wrote:|-+[ \t]*(?:original|forwarded))", re.I)


def messages(text: str) -> list[str]:
    """An email chain, the newest message first. An older one also starts where the lines get one more ">" before them."""
    out, deep = [""], 0
    for line in text.splitlines(keepends=True):
        now = line[: len(line) - len(line.lstrip("> \t"))].count(">")
        if OLDER.match(line) or now > deep:
            out.append("")
        deep = now if line.strip(" \t\n>") else deep
        out[-1] += line
    return out


def newest(text: str) -> dict:
    """The power in the newest message of an email chain that names any. "It is 1,200 amps, not the 3,000 on the flyer" can
    stand over the flyer."""
    parts = [power(part) for part in messages(text)]
    told = next((p for p in parts if p["amps"]), None) or next((p for p in parts if p["each"]), parts[0])
    if len(parts) > 1:
        told["also"] = also(text, [told["amps"], told["own"], told["each"]])
    return told


# "Total Building Size: 245,002 SF" is about the building itself. "Next door a chain runs a 925,000 square foot
# warehouse", further down on the same flyer, isn't
ITS_SIZE = re.compile(
    r"\b(?:building|bldg\.?|warehouse)[ \t]+(?:size|area|sf|sq\.?[ \t]*ft\.?|square[ \t]+f(?:ee|oo)t(?:age)?)\b[^\w\n]{0,8}\n?[^\w\n]{0,8}\Z"
    r"|\btotal[ \t]+(?:sf|square[ \t]+feet)\b[^\w\n]{0,8}\Z",
    re.I,
)
IN_A_STORY = re.compile(r"(?:\b[\w'’-]+,?[ \t\n]+){4,}[±+/~-]*\Z")


def its_size(text: str, found: list[tuple[int, re.Match]]) -> int | None:
    """The whole building's size, the biggest that is told. Next to one said to be its own, a bigger one that comes up
    once in a story is about somebody else's building."""
    own = max((n for n, m in found if ITS_SIZE.search(text, max(0, m.start() - 40), m.start())), default=0)
    often = [n for n, _ in found]
    story = lambda n, m: often.count(n) == 1 and IN_A_STORY.search(text[max(0, m.start() - 60) : m.start()])
    return max((n for n, m in found if not own or n <= own or not story(n, m)), default=None)


def read(text: str) -> dict:
    """`streets` are the addresses in it, and `after` is what follows each one, where the town usually is."""
    text = re.sub(r"(?m)^([^\n.]{3,30}?)[ \t]*\.{3,}[ \t]*(?=[±~]?\d)", r"\1: ", text)  # "Building size.....44,700 SF"
    text, streets = re.sub(r"[^\S\n]{9,}", " " * 8, text), {}
    # In "Do you have anything, 50 to 100k SF?" under a listing, the size is what somebody asked for
    parts = messages(text)
    listed = [bool(STREET.search(part) and sizes(part)) for part in parts]
    told = "".join(p if ok or not any(listed) else re.sub(r"\d", "x", p) for p, ok in zip(parts, listed))
    found = sizes(told)
    for m in [*STREET.finditer(text)] or [*RARE_WAY.finditer(text)] or ADDRESS.finditer(text):
        after = FIELD.sub("", text[m.end() : m.end() + 100])[:70]
        streets.setdefault(" ".join(m[1].split()).rstrip("."), after.split()[:7])
    return {
        **newest(text),
        "sqft": its_size(told, found),
        "space": space(told, found),
        "streets": list(streets)[:8],
        "after": list(streets.values())[:8],
    }
