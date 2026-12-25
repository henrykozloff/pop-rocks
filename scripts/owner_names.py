"""Reads the owner's name and mailing address the way counties write them, and leaves every private person out.

A parcel map names whoever holds a lot, in capitals, cut short, the last name first, with the wife's name after the
company's. Only companies and public bodies may go in the app, so a name has to say that it is one."""

from __future__ import annotations

import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks.names import STATES  # noqa: E402

# Words that say a company, a trust with a purpose or a public body owns it
SURE = re.compile(
    r"\b(?:\w*llc|l\.? ?l\.? ?c|l\.? ?l\.? ?l?\.? ?p|l\.? ?p|inc|incorporated|corp|corporation|company|companies|cos|ltd|limited|plc|"
    r"pllc|gmbh|reit|dst|county|cnty|city of|town of|village of|state of|board of|university|authority|"
    r"(?:baptist|lutheran|methodist) church)\b",
    re.I,
)
LIKELY = re.compile(
    r"\b(?:co|na|holdings?|partners?|partnership|ptnrs?|ptnrs?h?i?p|prtnrs?|propert(?:y|ies)|props?|realty|rlty|real est(?:ate)?|"
    r"invest(?:ors?|ments?)|invs?|assoc(?:iates|iation)?s?|assn|enterprises?|group|grp|industr(?:y|ies|ial)|ind|manufacturing|"
    r"mfg|logistics|warehous(?:e|es|ing)|distribution|distributors?|distributing|center|centre|cntr|park|ventures?|jv|development|"
    r"developers?|dev|management|mgmt|funds?|capital|banks?|foundation|fdn|church|ministries|diocese|univ|college|schools?|"
    r"isd|district|dist|board|bd|auth|city|town|township|village|commonwealth|usa|u\.? ?s\.?|united states|america|american|"
    r"department|dept|agency|airport|port|hospital|health|medical|stores?|foods?|systems?|services?|products?|international|"
    r"intl|national|global|storage|leasing|equities|assets?|acquisitions?|borrower|owner|landlord|lessor|delaware|apartments|"
    r"mall|plaza|shopping|hotels?|supply|steel|paper|plastics?|chemicals?|electric|energy|power|railroad|railway|"
    r"transport(?:ation)?|trucking|motors?|automotive|cooperative|co-?op|union|club|institute|society|council|housing|"
    r"commission|redevelopment|economic|farms|markets?|works|resources|mills|water|sewer|sons|bros|brothers|packaging|"
    r"precision|tobacco|machine(?:ry)?|equipment|concrete|lumber|furniture|textiles?|fabrics|beverages?|bottling|brewing|"
    r"dairy|poultry|tires?|metals|glass|tech(?:nology|nologies)?|solutions|lab(?:s|oratories)?|pharma\w*|construction|"
    r"contractors?|builders|homes|retail|commerce|business|corporate|portfolio|phase|metropolitan|regional|municipal)\b",
    re.I,
)
# And words that say it is somebody's own
OWN = re.compile(
    r"\b(?:trustees?|ttee|tr(?:st)? et ?al|et ?als?|heirs|estate of|life est(?:ate)?|revocable|irrev\w*|"
    r"(?:rev|living|family|marital) tr\w*|tr(?= &)|co-?trs?|exempt tr\w*|beneficiary tr\w*|& ?wf|& ?wife|h/?w|jtwros|mr|mrs|jr|sr|of \w+ co(?= &$))\b",
    re.I,
)
NAMES = {
    "park",
    "na",
    "dev",
    "church",
    "power",
    "steel",
    "town",
    "port",
    "ind",
    "co",
    "banks",
    "mills",
    "sons",
    "city",
    "glass",
}
GIVEN = """aaron adam alan albert alex alice amanda amy andrea andrew angela ann anna anthony arthur barbara benjamin betty
bill bob bobby bradley brandon brenda brian bruce bryan carl carol carolyn catherine charles cheryl christina
christine christopher cindy craig cynthia daniel david deborah debra dennis diane donald donna dorothy douglas edward
elizabeth emily eric eugene frances frank gary george gerald gloria gregory harold heather helen henry jack jacob
james janet janice jason jean jeff jeffrey jennifer jeremy jerry jessica jim joan joe john jonathan jose joseph joshua
joyce juan judith judy julia julie justin karen kate katherine kathleen kathy keith kelly kenneth kevin kim kimberly kyle
larry laura laurie lawrence linda lisa lori louis margaret maria marie marilyn mark martha martin mary matthew
melissa michael michelle mike nancy nathan nicholas nicole pamela patricia patrick paul paula peter philip phillip
rachel ralph randy raymond rebecca richard rick robert roger ronald roy russell ruth ryan samantha samuel sandra sara
sarah scott sean sharon shirley stephanie stephen steve steven susan teresa terry theresa thomas timothy tina todd tom
tony tyler victoria vincent virginia walter wayne wendy william zachary
abdul adriana ahmed albert alejandro alexandra alfred alfredo ali alicia allison amit amy anil anita antonio arturo ashley
barry beatrice bernard beth beverly bonnie brad brent brett camille carla carlos cesar chad chris claire claudia
colleen connie courtney crystal curtis danny darrell darren david debbie denise derek diana dominic don
donna doris doug dustin dylan eduardo edwin eileen elaine ellen enrique erica erik ernest esther ethan eva evelyn
felipe fernando francisco fred frederick gabriel gail gene geoff geoffrey gerard gilbert gina gordon greg guillermo harry
hector herbert herman holly howard hugo irene isaac jaime jamie jane jared javier jay jeffery jenny jerome jesse jesus
jill jimmy joan joel jorge josef joseph kaitlyn kathryn katie kelli kent kristen kristin kristina lauren leonard leroy
leslie lillian lois lorraine lucas luis lynn manuel marc marcia marco marcus marvin maurice mauricio megan mehmet melanie
melvin miguel mitchell mohamed mohammad mohammed monica nathaniel neil norma norman oscar pablo pat patsy pedro peggy phyllis rafael
raj rajesh ramon raul regina renee ricardo rita rob roberto roland ronnie rosa rosemary ruben sally salvador samir
sanjay sergio seth shannon shawn sherrie sherry sheila stacy stanley stella sue suresh sylvia tamara tammy tara ted
theodore tiffany tim tracey tracy travis troy valerie vanessa vera veronica vicki victor vijay vincent vivian wanda
warren wesley willie yolanda yvonne""".split()
FIRST = "|".join(GIVEN)
CALLED = re.compile(rf"\b(?:{FIRST})\b(?: [a-z]\b\.?)? ([a-z][a-z'-]+)", re.I)
COUPLE = re.compile(rf"\b[a-z'-]+, ?(?:{FIRST})\b", re.I)  # "DOE, JOHN & DOE, JANE"
THEIRS = re.compile(  # "DOE BOB & MARY LF ESTATE DOE BUILDING CO LLC", "DOE JAY I TR 60 OAK RLTY"
    rf"\b(?:lf|life|l) est\w*\b|^[a-z'-]+ (?:{FIRST})(?: [a-z])? tr\b|^[a-z'-]+ [a-z&]{{1,3}} tr [a-z\d]|^[a-z'-]+, (?:{FIRST})\b.* tr\w* & |"
    rf"\b(?:{FIRST})(?: [a-z])? asset (?:\w+ )?tr(?:ust)?\b",
    re.I,
)
ALONE = re.compile(  # "JOHN P BANKS", "DOE JOHN & JANE PARK"
    rf"(?:{FIRST}) [a-z]\.? [a-z]+|"
    rf"[a-z'-]+ (?:{FIRST})(?: [a-z]\.?)? & (?!sons?\b|bro|assoc|co\b|comp|part|daught)(?:{FIRST})? ?[a-z]*",
    re.I,
)
CARE_OF = r"^\s*(?:c/?[o0]\b(?![ -]?op)|c o\b|%|attn\b|attention\b)[:. ]*"
CARE = re.compile(r"\s*(?:(?:\b|(?<=\d))c/[o0]\b|\bc o\b|%|\battn\b|\battention\b|\bdba\b).*$", re.I)


def bare(owner: str) -> str:
    """The name alone: "C/O PROLOGIS RE TAX" is Prologis, and so is "PROLOGIS LP C/O SOMEBODY"."""
    return re.sub(
        r"[\s-]+(?:re[\s-]+)?tax(?: dep\w*)?$", "", CARE.sub("", re.sub(CARE_OF, "", owner, flags=re.I)), flags=re.I
    )


def is_firm(owner: str) -> bool:
    """A company or a public body, and not a person. Whatever could be either counts as a person."""
    name = bare(owner)
    if THEIRS.search(name):
        return False
    if SURE.search(name):
        return True
    said = {m[0].lower() for m in LIKELY.finditer(name)}
    if not said or OWN.search(name) or len(COUPLE.findall(name)) > 1 or ALONE.fullmatch(name):
        return False
    return not (said <= NAMES and len(name.split()) < 4)  # Park Sung Ho, or James Church


squeeze = lambda s: " ".join(str(s or "").replace("\r", " ").replace("\n", " ").split()).strip(" ,;")


# How to write what most counties write in capitals: what stays that way, and the short words that aren't initials
UP = set(
    "llc lp llp lllp pllc plc usa us na nv ii iii iv vi vii viii ix xi xii po dst reit jv n s e w ne nw sw se al ar az "
    "ca ct dc de fl ga ia id il ks ky la ma md me mi mn mo ms mt nc nd nh nj nm ny oh ok or pa ri sc sd tn tx ut va vt "
    "wa wi wv wy".split()
)
SHORT = set(
    "the and for new old big sun bay oak air ice all key red one two six ten gas oil sea sky art car box van des las los "
    "san del der el inc ltd co corp ave ste apt way st rd dr ln ct pl hwy blvd pkwy fwy cir ter trl bldg sq plz cnty dept "
    "assn assoc log top hub fox elk ash elm fir bed pet toy fit gym spa bar tea web low mid far net end run mill road ft "
    "mt of at in on by to mr dba bros grp mgmt mfg intl ctr dist bd ed tr mc sr jr hq box flr wal tax bus sub aka fka pro con par joe roy lee amy tom sam ann "
    "ptnr prtn cmty svcs bank cir ind inv dev son tri fee we up gen day bel div com lot row lay wis am die ark jim rio so "
    "own fla med rex god ray inn ben dan ivy max may lab joy pat hot jet tex add too my fed fan can ken go eau dry fab gem "
    "mun sys und res cap ins est dis oz pub fam gin an no et al cub dog saw bat cat cow rug mat map arm gun ink jam kid leg "
    "mix mud nut pan pen pie pin pit pot rod she tin tip toe ton toy tub van vet win zoo ptnsp ptnrp prtnr ptnrs hldgs mngmt "
    "ptshp bldgs prtns mgmnt prtsp spfld frght ptrsp shpng wdstk chstr hdqrs ptnrshp grv vlg hts spgs spg pky bch mtn crk stn xing lndg jct vly pt cntr brg".split()
)
SMALL = {"of", "and", "the", "for", "at", "by", "to"}
BY_NAME = {name.upper(): code for code, name in STATES.items()} | {code: code for code in STATES}
BY_NAME |= {"HI": "HI", "HAWAII": "HI", "AK": "AK", "ALASKA": "AK", "PR": "PR", "PUERTO RICO": "PR"}


def nice(text: str, name: bool = False) -> str:
    """LIBERTY PROPERTY LP as people write it: Liberty Property LP. Whatever isn't all in capitals is fine already."""
    if text != text.upper():
        return text

    def one(m: re.Match) -> str:
        w = m[0].lower()
        if re.fullmatch(r"\d+(?:st|nd|rd|th)", w):
            return w
        if any(ch.isdigit() for ch in w):
            return m[0]
        if re.fullmatch("x{0,3}(?:ix|iv|v?i{0,3})", w):  # Fund XXIII
            return m[0]
        if w in SMALL and m.start():
            return w
        if w == "com" and m.start() and text[m.start() - 1] == ".":
            return w
        if name and w in ("co", "la", "de", "me", "or", "in"):  # a word in a name before it is a state
            return w.capitalize()
        initials = w not in SHORT and (not re.search("[aeiouy]", w) or name and len(w) < 4)
        return m[0] if w in UP or initials else w.capitalize()

    return re.sub(r"[A-Z0-9]+(?:['`][A-Z]+)?", one, text)


def forms(text: str) -> str:
    """Acorn Llc on 12 Nw Elm Street is Acorn LLC on 12 NW Elm Street, for the counties that write it like that."""
    return re.sub(r"\b(?:Llc|Llp|Lp|Nw|Ne|Sw|Se)\b", lambda m: m[0].upper(), text)


ZIP = r"(\d{5})(?:-?\d{4})?"
STREET = re.compile(r"\d|\bbox\b", re.I)
EAST = {"CT", "MA", "ME", "NH", "NJ", "RI", "VT"}  # their ZIP codes start with a zero, which some files drop
ROOM = r"(?:\b(?:ste|suite|unit|floor|fl|flr|rm|room|apt)\b|#)"
KIND = r"(?:st|street|ave|avenue|rd|road|dr|drive|blvd|boulevard|pkwy|parkway|ln|lane|way|ct|court|pl|place|cir|hwy)"


SPELLED = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
COUNTED = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")
FLOOR = "floor|fl|flr"
CARED = r"c/o|%|(?<![a-z])(?:att?n|att|atten|attention)\b"
MARK = re.compile(rf"({CARED})[:. ]*((?:(?!{CARED})[^\d,])*)", re.I)
TAX_DESK = re.compile(
    r"(?:[a-z&]+ ){0,2}(?:tax(?:es)?|legal|accounting|accounts payable|real estate|re|lease)"
    r"(?:[ -](?:tax|dep\w*|admin\w*|management))?",
    re.I,
)
ROLE = r"(?:^|,)\s*(?:cfo|ceo|coo|mgr|manager|president|treasurer|controller|e?s?vp|vice president|director|agent)\b[^\d,]*"


def ordinary(word: str) -> bool:
    return bool(SURE.fullmatch(word) or LIKELY.fullmatch(word))


# Whatever follows "LLC" or "INC" is a note of the county's or somebody's name, unless it is a part of the company's own
FORM = r"(?:\w*llc|l\.l\.c\.?|inc|incorporated|corp|corporation|l\.?l?\.?p|ltd|limited partnership)\b\.?"
AFTER = re.compile(rf"(.*\b{FORM})[\s,;&/(*-]+(\S.*)", re.I)
ITS = re.compile(
    r"of\b|the\)?$|liab|[ivx]+$|\d$|(?:no\b|#) ?\d+$|ps$|(?=\w*(?:rt|tn|tr|pn|pts))p[artneship]+\b|.*\b(?:serie|div)",
    re.I,
)
HOME = re.compile(rf"(.*\b{FORM})[\s,(]+an? (?:{'|'.join(STATES.values())})\b.*", re.I)
SAYS_WHO = re.compile(rf"\b(?:{FIRST})\b", re.I)
OF_CO = re.compile(rf"(.*\b(?:co|company)) ((?:{FIRST})(?: [a-z]\.?)? [a-z'-]+)", re.I)  # "ACORN COMPANY JOHN DOE"
NAME_LAST = re.compile(
    rf"(.*\w) ((?!of|st|saint|san|west|eau|at)[a-z'-]+ (?:{FIRST}))", re.I
)  # "ACORN SUPPLY DOE JOHN"
AND_LAST = re.compile(
    rf"(.*\w) [a-z'-]+ (?:{FIRST}) [a-z]\.?|(.*\w) ?/ ?[a-z'-]+ (?:{FIRST})\b.*|"
    rf"[a-z'-]+ (?:{FIRST})(?: [a-z]\.?)? ?/ ?(.+)",
    re.I,
)
BISHOP = re.compile(r".*\b(?:bishop|most rev\w*)\b.*?((?:roman )?(?:catholic )?diocese of .*)", re.I)


# A city can hold the title for a company, and the map says so beside its name: "BLYTHEVILLE CITY OF (NUCOR CORP)". It
# says "(AIRPORT)" and "- SCHOOL" there too, which are the city's own.
TURNED_NOTE = re.compile(
    r"((?:(?!\b(?:the|of|and|for)\b)[a-z.' ])+?),? (city|town|county|state) of\b(?! the\b)\W*(\w.*)", re.I
)
BESIDE = re.compile(
    r"((?:city|town|village|county|state) of [a-z][a-z.' ]*?|[a-z][a-z.' -]*? county)"
    r"(?: ?\(|(?<! \w)/| -|-(?=.*\b(?:works|dept|jail|court|bova|board|street|tax|odot))| (?=c-?\d|parcel\b))\W*(\w.*)",
    re.I,
)
IDA = re.compile(r"(town of [a-z]+ ida)(?! ?of\b)[ -]*([a-z\d].+)", re.I)  # "TOWN OF BROOKHAVEN IDAACORN FOODS CORP"
OFFICE = re.compile(
    r"\b(?:airport|schools?|port|dep(?:t|artment)|dpw|water\w*|sewer|sewage|wpca|health|hosp\w*|jail|sheriff|tax|land|vacant|"
    r"education|educatio|bd|board|foreclosure|parks?|works|service|lessor|parcel|c-?\d+|street|field|mpu|ffh|haven|lec|"
    r"annex|hwy|highway|stadium|prop|pky|court|system|commission|bldgs?|goaa|csd|bova|farm|county|authority|energy plant)\b",
    re.I,
)
SPELL_OUT = {"BLY": "BLYTHEVILLE", "INDPLS": "INDIANAPOLIS", "MILW": "MILWAUKEE"}


def city_first(name: str) -> str:
    """A city without what the county wrote beside its name, unless that is a company it holds the title for."""
    if m := IDA.fullmatch(name):
        return f"{m[1]} ({m[2].split('/')[0]})"
    if (m := TURNED_NOTE.fullmatch(name)) and not is_firm(m[1]):
        kind, at, note = m[2], SPELL_OUT.get(m[1].upper(), m[1]), m[3]
        if kind.lower() == "state":
            if m[1].upper() not in BY_NAME:
                return name
            at = STATES.get(BY_NAME[m[1].upper()], at)
        at = f"{kind} {'OF' if name.isupper() else 'of'} {at.upper() if name.isupper() else at}"
    elif m := BESIDE.fullmatch(name):
        at, note = m[1], m[2]
    else:
        return name
    beside = r"\W*\bact ?9\b\W*|\W*\(.*|^lease[ds]?\b\W*(?:(?:with|to)\b\W*)?|\W*\bleasee$"
    note = re.sub(beside, " ", note.rstrip(") "), flags=re.I).strip(" -/")
    its_own = len(note) < 3 or OFFICE.search(note) or CALLED.search(note) or at.lower().startswith("state")
    return at if its_own else f"{at} ({note})"


def tidy(name: str) -> str:
    """The name in the order people write it: "THE TIMKEN COMPANY", not "TIMKEN COMPANY, THE". Some counties cut a
    name off where their column ends."""
    name = re.sub(r"\s*\*\*.+\*\*$|[\s*]+$", "", name)
    if " " in name and is_firm(
        last := re.split(r"\s*(?<!\*)\*(?!\*)\s*", name)[-1]
    ):  # "ACORN HOLD * ACORN HOLDINGS LLC"
        name = last
    name = re.sub(r"\bIN$", "INC", re.sub(r"\bL ?L$", "LLC", name))
    name = re.sub(r"\bIn$", "Inc", name)
    name = re.sub(r"[\s,-]+(?:of|for|and|&|at|care of)(?: the)?$", "", name, flags=re.I)
    if m := re.fullmatch(r"([^;]+?)(?:,? |/)\(?the\)?", name, re.I):
        name = f"{'THE' if name.isupper() else 'The'} {m[1]}"
    if m := re.fullmatch(r"(.+ (?:co|inc|corp|company)), ((?!L P|N A)[a-z](?: [a-z])+)", name, re.I):
        name = f"{m[2]} {m[1]}"
    return name


def own_words(said: str) -> list[str]:
    """The words of a company's name that only it has."""
    small = {"the", "of", "and", "at", "in"}
    return [w for w in re.findall(r"[a-z\d.]{2,}", said, re.I) if not ordinary(w) and w.lower() not in small]


# Where a county names only the tax adviser or the agent, or says that it won't say, nobody knows the owner from it
AGENT = (
    r"(?:ryan (?:& co|llc|(?:property )?tax\b.*|pts\b.*)|marvin f?\.? ?poer\b.*|national tax se\w*|altus group|"
    r"paradigm tax\b.*|thomson (?:reuters|prop\w* tax)\b.*|prop\w* tax serv\w*(?: co)?|ct corp\w*(?: system)?|"
    r"real est\w* tax\b.*|(?:prop\w* )?tax dep\w*\b.*)"
)
NOBODY = re.compile(
    rf"(?:.*\bcounty property|current|unavailable|unknown|private) owner|(?:owner )?unknown|{AGENT}", re.I
)
BY_AGENT = re.compile(rf"(.+?)[\s,&/-]+(?:c/?o?/? )?{AGENT}", re.I)
TURNED = re.compile(
    r"((?:(?!\b(?:board|inc|co|and)\b)[a-z.' ])+?)[,/ -]+(city (?:&|and) county|city|county|town|village|state|township|borough|"
    r"commonwealth) of(?: the)?(?:\W*%.*|,)?",
    re.I,
)
AGAIN = re.compile(r"([a-z'-]+), [a-z]+(?: [a-z]\.?)? (\1 .*)", re.I)  # "DOE, JOHN H. DOE CONTAINERS INC"
WITH = re.compile(rf"[a-z'-]+ (?:{FIRST}) [a-z] (?:and|&) (.+)", re.I)  # "DOE JOHN C AND ACORN MACHINE LLC"


def firm_only(owner: str) -> str:
    """An owner's name without the people who share it. "ACORN LLC & DOE JANE" is Acorn LLC here, and so is "ACORN LLC
    JANE DOE"."""
    its = [p for p in map(squeeze, owner.split(";")) if is_firm(p)]
    if ";" in owner and its and all(map(own_words, its)):
        return "; ".join(map(firm_only, its))
    owner = HOME.sub(r"\1", BISHOP.sub(r"\1", bare(owner))).rstrip(" &/(")
    if (m := BY_AGENT.fullmatch(owner)) and is_firm(m[1]) and own_words(m[1]):
        return firm_only(m[1])
    if m := TURNED.fullmatch(owner):
        return f"{m[1]} {m[2]}" if m[2].lower() == "county" else f"{m[2]} {'OF' if owner.isupper() else 'of'} {m[1]}"
    if (m := AGAIN.fullmatch(owner)) and not ordinary(m[1]):
        return m[2]
    if (m := WITH.fullmatch(owner)) and SURE.search(m[1]) and own_words(m[1]):
        return m[1]
    if " & " in owner and OWN.search(owner.split(" & ")[0]) and SURE.search(rest := owner.split(" & ", 1)[1]):
        return firm_only(rest)
    for tail in OF_CO, NAME_LAST:
        if (m := tail.fullmatch(owner)) and is_firm(m[1]) and own_words(m[1]) and not is_firm(m[2]):
            return m[1]
    if (m := AFTER.fullmatch(owner)) and not is_firm(m[2]) and (SAYS_WHO.search(m[2]) or not ITS.match(m[2])):
        return firm_only(m[1]) if own_words(m[1]) else owner
    if (m := AND_LAST.fullmatch(owner)) and is_firm(rest := m[1] or m[2] or m[3]) and own_words(rest):
        return rest
    return owner


JOB = re.compile(
    r"[\s,-]*\b(?:att?n|att|attention|atten|re[ -]?tax|prop(?:erty)? tax|tax(?:es)?|accounting|real estate|legal|"
    r"accounts payable|lease|president|mgr|manager|suite|ste|dept|po box)\b.*$",
    re.I,
)


def no_contact(said: str) -> str:
    """A company's line without the person who opens its mail. "Tyson Foods Robert Cox" and "Mark Doe Ryan LLC" name a
    company of their own, and "Paul Smith Properties" is one."""
    if (name := CALLED.fullmatch(JOB.sub("", said))) and not ordinary(name[1]):
        return ""
    for m in CALLED.finditer(said):
        rest = squeeze(said[: m.start()] + " " + said[m.end() :])
        if not ordinary(m[1]) and own_words(rest) and is_firm(rest):
            return rest.strip(" &-,")
    return "" if re.search(r"\b(?:partner|president|manager)$", said, re.I) and CALLED.search(said) else said


def a_person(said: str) -> bool:
    return not re.search(r"\d", said) and not is_firm(said) and any(not ordinary(m[1]) for m in CALLED.finditer(said))


def unnamed(line: str) -> str:
    """The line without the person it is for. "C/O Prologis" and "ATTN TAX DEPT" stay, and "ATTN JANE DOE, CFO" goes."""

    def one(m: re.Match) -> str:
        said = m[2].strip(" .-")
        if "att" in m[1].lower():
            return m[0] if TAX_DESK.fullmatch(said) else ","
        said = no_contact(said) if is_firm(said) else ""
        return f"{m[1]} {said} " if said else ","

    left = MARK.sub(one, line)
    return line if left == line else squeeze(re.sub(r"(?:\s*,)+", ",", re.sub(ROLE, ",", left, flags=re.I))).strip(" ,")


# What some counties write between the lines of an address
NOTES = re.compile(r"\W*(?:expires|exempt|see (?:also|ppin))\b.*|\*.*\*|\(.*\)|\\x[\da-f]{2}", re.I)
SPLIT = re.compile(rf";|,(?!\s*{FORM})", re.I)
SIGNED = re.compile(
    r"(.*\w)(?:\W*/\W*| )(?:[a-z]\.? ){1,2}([a-z'-]{3,})", re.I
)  # "ACORN GROUP J DOE", "ACORN BANK/J DOE"
PLACE = re.compile(
    rf"\b(?:{KIND}|{'|'.join(SPELLED)}|plaza|plz|tower|cent(?:er|re)|ctr|hall|bldg|building|park|route|rt|box|suite|ste)\b",
    re.I,
)


# Courts, mounts and other words that look like a state when a county writes all in capitals
NO_STATE = re.compile(r"\b(?:CT|LA|MT|DE|ST|RD|PK|DR|BL|BV|LN|RT|WY|PL|LK|CV|VL|ML|TH|AL|RM|FL)\b")


def mended(line: str) -> str:
    """The line without the slips of whoever typed it: "40 PO Box", "PO BOX4900" and "Ste 400 Ste 400"."""
    line = re.sub(r"^b'(.*)'$", r"\1", squeeze(line))
    line = line.replace('" "', ",")  # 'PO BOX 1104" "ASHEBORO" "27204'
    line = re.sub(r"^(\d+) (p\.? ?o\.? ?box)$", r"\2 \1", line, flags=re.I)
    line = re.sub(r"(?<=[a-z]{3})(p\.? ?o\.? ?box)\b", r", \1", line, flags=re.I)  # "COOKED PRODUCTSP O BOX 2020"
    line = re.sub(r"\b(?:p\.? ?o\.? ?(?:box|bx)|pob) ?(?=\d)", "PO BOX ", line, flags=re.I)
    return re.sub(rf"({ROOM} ?#?\w+)[ ,]+\1\b", r"\1", line, flags=re.I)


def pieces(parts: list[str]) -> list[str]:
    """An address line by line, without the county's notes and the people it is for."""
    if len(parts) == 4 and re.fullmatch(
        r"\d{4}-", parts[3]
    ):  # "ROCKY MOUNT NC 27804-", and then its last letters again
        parts = [parts[0], parts[1].rstrip("-")]
    lines = [mended(p) for p in parts]
    lines = [re.sub(r"parcels?#.*|\*[^*]+\*", "", squeeze(p), flags=re.I) for line in lines for p in SPLIT.split(line)]
    return [p for p in (squeeze(unnamed(p)) for p in lines if not NOTES.fullmatch(p)) if p.strip("0-. ")]


def is_street(line: str) -> bool:
    if re.match(rf"(?:{'|'.join(SPELLED)}) .*\b{KIND}\b", line, re.I):  # One Federal Street
        return True
    town = re.fullmatch(rf"\D*{ZIP}", line) and not re.match("PO BOX", line)
    return bool(STREET.search(line) and re.search("[a-z]{2}", line, re.I) and not town)


def its_line(line: str) -> str:
    """A line above the street, if it is a company or a department, without the person who works there."""
    care = re.match(CARE_OF, line, re.I)
    mark, said = (care[0], line[care.end() :]) if care else ("", line)
    said = re.sub(rf"^(?:{FIRST}) [\w'-]+ (?=(?:property )?tax dep)", "", said, flags=re.I)  # "JANE DOE TAX DEPT"
    if TAX_DESK.fullmatch(said):
        return f"{mark}{said}"
    if (desk := re.search(r"\W+attn\W+(.+)", said, re.I)) and TAX_DESK.fullmatch(desk[1]):  # "ACORN LP ATTN TAX DEPT"
        company = its_line(mark + said[: desk.start()])
        return f"{company}{desk[0]}" if company else desk[0].strip()
    if re.match(ROLE, said, re.I):  # "SVP-ASSETS"
        return ""
    if len(line) < 6 or not is_firm(said) or re.search(r"\bdep", said, re.I) and not SURE.search(said):
        return ""
    if (m := SIGNED.fullmatch(said)) and is_firm(m[1]) and own_words(m[1]) and not ordinary(m[2]):
        said = m[1]
    said = no_contact(firm_only(said))
    return f"{mark}{said}" if said else ""


def address(parts: list[str]) -> tuple[str, tuple]:
    """Where the tax bill goes, to show and to compare by."""
    parts = pieces(parts)
    streets = [i for i, p in enumerate(parts) if is_street(p)]
    if not streets:
        return "", ()
    # "Two Newton Place, 255 Washington Street" and "12 Acorn LLC, 9 Elm Street" are both at the second one
    street = min(streets, key=lambda i: (bool(SURE.search(parts[i])), not STREET.search(parts[i]), i))
    above = [its_line(p) for p in parts[:street]]
    first, rest = parts[street], parts[street + 1 :]
    if (
        (lead := re.match(r"(\D+?) (?=\d|p\.? ?o\.? ?box)", first, re.I))
        and not PLACE.search(lead[1])
        and not is_firm(lead[1])
    ):
        if SAYS_WHO.search(lead[1]) or re.search(rf"\bl/e\b|{ROLE}", lead[1], re.I):  # "JOHN DOE 12 ELM ST"
            first = first[lead.end() :]
    if (care := re.match(rf"{CARE_OF}(\D*)", first, re.I)) and not is_firm(care[1]):
        first = first[care.end() :]
    if rest and rest[-1].isdigit() and len(rest[-1]) == 4 and rest[-2:-1] and BY_NAME.get(rest[-2].upper()) in EAST:
        rest[-1] = f"0{rest[-1]}"
    code = next((z[1] for p in reversed([first, *rest]) if (z := re.search(rf"\b(?<!box ){ZIP}$", p, re.I))), "")
    if code:  # some counties say the ZIP code twice, and some run it into its last four digits
        cut = lambda p: re.sub(rf"[\s,]*\b{code}(?:-?\d{{4}})?$", "", p)
        first, rest = cut(first) if "box" not in cut(first).lower()[-4:] else first, [cut(p) for p in rest]
    if rest and re.match(
        rf"{ROOM}|\d{{1,4}}[A-Z]?$|\d+[A-Z]{{2}} (?:{FLOOR})\b", rest[0], re.I
    ):  # on a line of its own
        room = rest.pop(0)
        first = f"{first} {'#' if room[0].isdigit() else ''}{room}"
    rest = [p for i, p in enumerate(rest) if re.search("[A-WYZa-wyz]", p) and p not in (first, *rest[:i])]
    towns = 2 if rest and (rest[-1].upper() in BY_NAME or re.fullmatch(r"[A-Z]\d[A-Z] ?\d[A-Z]\d", rest[-1])) else 1
    rest = [p for p in rest[:-towns] if re.search(r"\d", p) or is_firm(p)] + rest[-towns:]  # no names in between either
    state = BY_NAME.get(rest[-1].upper()) if rest else None
    if state:
        rest = rest[:-1]
    elif rest and (tail := re.search(r",? ([A-Z]{2})$", rest[-1])) and tail[1] in STATES:
        state, rest[-1] = tail[1], rest[-1][: tail.start()]
    if state and rest:
        rest[-1] = re.sub(rf",? {state}$", "", rest[-1])
    last = " ".join(filter(None, (state, code)))
    if (
        not rest and not state and (tail := re.search(r",? ([A-Z]{2}),?$", first)) and tail[1] in STATES
    ):  # all on one line
        first, last = first[: tail.start()], " ".join(filter(None, (tail[1], code)))
    if a_person(first):
        first = ""
    lines = [*map(nice, above), *(NO_STATE.sub(lambda m: m[0].capitalize(), nice(p)) for p in (first, *rest))]
    shown = ", ".join(p for p in (*lines, last) if p)
    shown = re.sub(r"\bFL (?=\d{1,3}\b)", "Fl ", re.sub(r"\bP\.? ?O\.? ?Box\b", "PO Box", shown, flags=re.I))
    if re.match(ROOM, first, re.I) and rest:
        first, rest = f"{rest[0]} {first}", rest[1:]
    return shown, desk(first, rest[-1] if rest else "", code)


def spilled(name: str, mail: str) -> tuple[str, str]:
    """A name that didn't fit its column goes on in the first line of the address: "ACORN AUTOMOTIVE SERVICE" and then
    "SOLUTIONS LLC, 1 ELM ST". Nothing in that line names a company of its own."""
    mail = re.sub(rf"^{FORM} (?=\d)", "", mail, flags=re.I)  # "ACORN, LLC" and "LLC 12 ELM ST"
    first, _, rest = mail.partition(", ")
    if (
        not rest
        or re.search(rf"\d|{CARE_OF}", first, re.I)
        or re.search(rf"\b(?:{FORM}|co|company|trust)$", name, re.I)
    ):
        return name, mail
    goes_on = re.fullmatch(rf"(?:.* )?(?:{FORM}|company)", first, re.I) and not own_words(first)
    if not goes_on and not re.match("of ", first, re.I):
        return name, mail
    *words, last = name.split()
    cut = first.lower().startswith(last.lower())  # "ACORN CONTR SUPP" and "SUPPLY CO INC"
    return f"{' '.join(words) if cut else name} {re.sub('^Of ', 'of ', first)}", rest


def alike(a: str, b: str) -> bool:
    """Whether two towns are one: "N Billerica" and North Billerica, "Hunt Valley" and "Huntvalley"."""
    low = lambda t: re.sub(r"[^a-z]", "", t.lower())
    return SequenceMatcher(None, low(a), low(b)).ratio() > 0.75


def completed(mail: str, towns: dict[str, str]) -> str:
    """The address with the town and the state that its ZIP code belongs to, where the county left them out, ran them
    into the street or took another state's letters. `towns` has the one of each ZIP code, as "Dayton, OH"."""
    m = re.fullmatch(r"(.*?)(?:[ ,]+([A-Z]{2})\.?)?,? ?(?<!\d)(\d{5})", mail)
    if not m or m[3] not in towns or re.search(r"\bbox$", m[1], re.I):
        return mail
    said, state, code = m[1], m[2], m[3]
    town, its = towns[code].rsplit(", ", 1)
    *street, last = said.split(", ")
    if ran := re.fullmatch(rf"(.*\d.*?) ({re.escape(town)})", last, re.I):  # "PO Box 744 Bloomington, IN 47402"
        street, last = [*street, ran[1]], ran[2]
    if alike(last, town) and street:
        return f"{', '.join(street)}, {last}, {its} {code}"
    if state in STATES and state != its:
        return mail  # the state or the ZIP code is a slip, and nobody knows which
    if not state and alike(last, STATES[its]) and street:  # "100 Front St, Pennsylvania, 19428"
        last = street.pop()
    if re.search(rf"\d\w*$|\b(?:{KIND}|{FLOOR}|broadway|americas|plaza)\.?$", last, re.I):  # no town after the street
        return f"{', '.join([*street, last])}, {town}, {its} {code}"
    return mail


def desk(street: str, town: str, code: str) -> tuple:
    """The parts of an address that every county writes the same way: its number, the first word of its street, its
    suite, its ZIP code and its town. "1800 WAZEE ST STE 500" and "1800 Wazee Street, Suite 500" are one."""
    low = " ".join(re.sub(r"[^a-z0-9# ]", " ", street.lower().replace(".", "")).split())
    low = re.sub(r"\b[a-z]+\b", lambda m: str(SPELLED.index(m[0]) + 1) if m[0] in SPELLED else m[0], low)
    low = re.sub(r"\b[a-z]+\b", lambda m: f"{COUNTED.index(m[0]) + 1}th" if m[0] in COUNTED else m[0], low)
    low = re.sub(rf"\b(\d+)(?:st|nd|rd|th) (?=(?:{FLOOR})\b)", r"fl \1 ", low)  # the 29th floor is floor 29
    low = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", r"\1", low)  # and 5th Avenue is Fifth
    if box := re.search(r"\b(?:box|po drawer|pob) (\w+)", low):
        return (box[1], "box", "", code, town.lower())
    at = re.search(r"\b((?:[nsew]\d+)?[nsew]?\d+[a-z]?) (?:(?:n|s|e|w|ne|nw|se|sw|north|south|east|west) )?(\w+)", low)
    if not at:
        return ()
    return (at[1], at[2], suite(low[at.end() :]), code, town.lower())


def suite(low: str) -> str:
    """The room in the rest of an address. A suite says more than a floor or a building, and suite 2-250 is suite 250 in
    building 2."""
    for kind in r"\b(?:ste|suite)\b", ROOM, r"\bbldg\b":
        if room := re.search(rf"{kind} ?#? ?(\w+)(?: (\d{{3,}})\b)?", low):
            return room[2] or room[1]
    room = re.search(rf"\b{KIND} (\d+[a-z]?)$", low)
    return room[1] if room else ""
