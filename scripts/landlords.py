"""Finds which of the names on the tax bills are one landlord.

Most keep every building in a company of its own, so the names say little. The address the bills go to says more, once
the ways counties write it are one and the tax advisers with a hundred clients are out of the way."""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks.owners import TITLE, plain  # noqa: E402
from scripts.owner_names import JOB, CARE_OF, FIRST, is_firm, nice, ordinary  # noqa: E402

# Many companies have their tax bills sent to an adviser, or to the agent they are registered with. General Electric and
# AMB share PO Box 4900 in Scottsdale that way and are no one owner, so at such an address only the same name counts.
ADVISER = re.compile(
    r"\b(?:ryan (?:llc|tax|pts)|marvin f?|poer|ducharme|mcmillen|ernst (?:&|and) young|deloitte|kpmg|paradigm tax|mcelroy|altus group|advantax|invoke tax|kroll llc|modern tax|national tax se\w*|inland property tax|millennium tax|"
    r"thomson reuters|walker & assoc\w*|corporation serv\w*|ct corp\w*|registered agents?|"
    r"tax (?:consult\w*|compliance|services?|solutions?|assoc\w*|partners))\b",
    re.I,
)
# The ones that never say so, but where a dozen unrelated companies get their mail
SHARED = {
    ("847", "box", "92018"),
    ("1368", "box", "92018"),
    ("130339", "box", "92013"),
    ("30428", "box", "28230"),
    ("13470", "box", "23225"),
    ("80610", "box", "46280"),
    ("71970", "box", "85050"),
    ("9202", "box", "75019"),
    ("638", "box", "75001"),
    ("2629", "box", "75001"),
    ("2424", "ridge", "75087"),
    ("2727", "lyndon", "75234"),
    ("2727", "lbj", "75234"),
    ("6191", "state", "75038"),
    ("2539", "box", "78299"),
    ("22845", "box", "73123"),
    ("14400", "metcalf", "66223"),
    ("850", "box", "44202"),
    ("6500", "box", "17013"),
    ("3666", "box", "60522"),
    ("a3879", "box", "60690"),
    ("a", "box", "60690"),
    ("320099", "box", "22320"),
    ("47", "main", "11702"),
    ("1209", "orange", "19801"),
    ("2711", "centerville", "19808"),
    ("20197", "box", "30325"),
    ("250509", "box", "30305"),
    ("250509", "box", "30325"),
    ("56607", "box", "30343"),
    ("13155", "noel", "75240"),
    ("3001", "hackberry", "75063"),
    ("7557", "rambler", "75231"),
    ("92108", "box", "78709"),
    ("460169", "box", "77056"),
    ("460189", "box", "77056"),
}


def meet(owners: list[tuple[str, tuple, str]]) -> dict[tuple, str]:
    """One key for each address, whatever a county left out of it. The ZIP code comes from the others that have it. An
    address without its suite goes with the one suite there is, or with the one where somebody's name starts the same,
    and a PO box with two ZIP codes in one town is one box if the names say so too."""
    first = lambda name: name.split()[0] if name else ""
    zips, rooms = defaultdict(set), defaultdict(lambda: defaultdict(Counter))
    boxes = defaultdict(lambda: defaultdict(set))
    for name, at, _ in owners:
        if at and at[3]:
            zips[at[:2]].add(at[3:])
            if at[1] == "box" and at[4]:
                boxes[at[0], at[4]][at[3]].add(first(name))
    whole = {}
    for name, at, _ in owners:
        if not at:
            continue
        number, street, room, code, town = at
        if not code:
            known = zips[at[:2]]
            code = next((z for z, t in known if t == town), "") or (
                next(iter(known))[0] if len({z for z, _ in known}) == 1 and not town else ""
            )
        if street == "box" and (codes := boxes.get((number, town))):
            main = max(codes, key=lambda z: (len(codes[z]), z))
            code = main if codes[main] & codes.get(code, set()) else code
        whole[at] = (number, street, room, code or town)
        if code or town:
            rooms[number, street, code or town][room][first(name)] += 1
    advised = {whole[at][:2] + whole[at][3:] for _, at, mail in owners if at and ADVISER.search(mail)}
    keys = {}
    for name, at, _ in owners:
        if not at or not whole[at][3]:
            keys[name, at] = ""
            continue
        number, street, room, place = whole[at]
        here = number, street, place
        if here in SHARED or here in advised:
            keys[name, at] = " ".join((*here, name))
            continue
        if not room:
            there = {r: names for r, names in rooms[number, street, place].items() if r}
            mine = max(there, key=lambda r: there[r][first(name)], default="")
            most = max(there, key=lambda r: there[r].total(), default="")
            main = most if there and there[most].total() > 0.8 * sum(n.total() for n in there.values()) else ""
            room = mine if mine and there[mine][first(name)] else main
        keys[name, at] = " ".join(filter(None, (number, street, room, place)))
    return keys


PUBLIC = re.compile(
    r"\b(?:city|county|town|township|village|state|board|schools?|isd|district|university|college|church|parish|"
    r"authority|commission|united states|u ?s ?a?|postal|housing|development|trustees)\b"
)


def moved(rows: list[tuple[str, str, int]]) -> dict[str, str]:
    """Which addresses are one owner's: it moved, has a second office or a PO box. Two addresses with three names in
    common are, and so is one where most buildings are under a name with ten or more at another address. The rows are
    a name, an address and how many buildings it has there."""
    at, there = defaultdict(Counter), Counter()
    for name, desk, n in rows:
        at[name][desk] += n
        there[desk] += n
    goes = {}

    def end(desk: str) -> str:
        while desk in goes:
            desk = goes[desk]
        return desk

    def join(a: str, b: str) -> None:
        few, many = sorted((end(a), end(b)), key=lambda d: (there[d], d))
        if few != many:
            goes[few] = many

    common = Counter()
    for name, desks in at.items():
        if PUBLIC.search(name):
            continue
        if len(desks) < 40:
            common.update((a, b) for a in desks for b in desks if a < b)
        main, most = desks.most_common(1)[0]
        for desk, n in desks.items():
            if most >= 10 and 2 * n >= there[desk]:
                join(desk, main)
    for (a, b), n in common.items():
        if n > 2:
            join(a, b)
    return {desk: end(desk) for desk in there}


KNOWN = re.compile(r"(?:c/o|%|\bC O\b)[:. ]*([^,\d%]+)")
# A building or a department isn't a landlord, and neither is the broker who manages for one
NOT_ITS = re.compile(
    r"\b(?:tower|cent(?:er|re)|plaza|building|bldg|school|department|real property|colliers|cbre|cushman|jones lang|jll|"
    r"newmark|nai|avison|transwestern)\b",
    re.I,
)


def landlord(mail: str) -> str:
    """The company an address is in care of, or the one on the line above the street."""
    first = mail.split(",")[0]
    said = KNOWN.search(mail)
    said = said[1] if said else first if mail.count(",") > 2 and not re.search(r"\d|box", first, re.I) else ""
    said = re.sub("^the ", "", JOB.sub("", re.sub(CARE_OF, "", said, flags=re.I)).strip(" .-*#:&"), flags=re.I)
    out = ADVISER.search(said) or NOT_ITS.search(said) or PUBLIC.search(plain(said)) or not is_firm(said)
    return "" if out or len(plain(said)) < 3 else said


def start(said: list[tuple[str, int]]) -> list[str]:
    """The first words that most of these share, so INVESTCORP INT REALTY and INVESTCORP INTL are Investcorp. Each comes
    with how many buildings it stands for."""
    words, every = [], sum(n for _, n in said)
    split = [(text.lower().split(), n) for text, n in said]
    while True:
        then = Counter()
        for its, n in split:
            if its[: len(words)] == words:
                then[its[len(words)] if len(its) > len(words) else ""] += n
        word, n = then.most_common(1)[0]
        if not word or 10 * n <= 6 * every or n < 3:
            return words
        words.append(word)


def tells(words: list[str]) -> bool:
    """These say whose it is. "Industrial Properties" doesn't, and neither does "123 Main"."""
    return len("".join(words)) > 2 and any(not ordinary(w) and not re.search(r"\d", w) for w in words)


def as_written(words: list[str], said: list[str]) -> str:
    while words[-1] in ("of", "and", "&", "at", "the", "in"):
        words = words[:-1]
    cut = Counter(" ".join(t.split()[: len(words)]) for t in said if t.lower().split()[: len(words)] == words)
    return nice(cut.most_common(1)[0][0], name=True).strip(" ,.-&")


def somebody(words: list[str]) -> bool:
    """A person's whole name, as in JANE A DOE FAMILY LTD and JANE A DOE HOLDINGS."""
    return bool(re.fullmatch(rf"(?:{FIRST})(?: [a-z]\.?)? [a-z'-]{{3,}}", " ".join(words))) and not is_firm(
        " ".join(words)
    )


def known_as(rows: list[tuple[str, str, str, int]]) -> dict[str, str]:
    """The landlord people know behind an address: 445 buildings of companies such as PSBP Industrial LLC get their tax
    bills care of Link Logistics. Where no line says it, the names can: Exeter 100 Sea Lane LLC and a hundred more are
    Exeter. A single word has to be mostly theirs, which "First" and "Johnson" never are. The rows are an address to
    compare by, a name there, the address in full and how many buildings."""
    care, names, out = defaultdict(list), defaultdict(list), {}
    first = Counter(plain(name).split()[0] for name in {name for _, name, _, _ in rows} if plain(name))
    for desk, name, mail, n in rows:
        names[desk].append((name, n))
        if said := landlord(mail):
            care[desk].append((said, n))
    for desk, its in names.items():
        for said in (care[desk], its):
            words = start(said) if len({t.lower() for t, _ in said}) > 1 + (said is its) else []
            if len(words) == 1 and (ordinary(words[0]) or words[0] == "waste"):  # "Waste" is no name, Waste Mgmt is
                words = (
                    Counter(t.lower() for t, _ in said if t.lower().startswith(words[0])).most_common(1)[0][0].split()
                )
            if len(words) == 1 and said is its:
                here = {t for t, _ in its if t.lower().startswith(words[0])}
                words = words if 2 * len(here) > first[words[0]] else []
            if tells(words) and not PUBLIC.search(" ".join(words)) and not somebody(words):
                name = as_written(words, [t for t, _ in said])
                if tells(name.lower().split()):
                    out[desk] = name
                    break
    return out


VAGUE = re.compile(
    r"(?:memorial|midtown|downtown|uptown|first|united|southern|northern|eastern|western|central|general)\b"
)


def one_brand(rows: list[tuple[str, str, int]], towns: set[tuple[str, str]] = frozenset()) -> dict[str, str]:
    """The addresses near each other where the names start the same way. Counties write 100 Federal Street, 29th Floor in
    six ways, and STAG has two hundred buildings there. A town's name says nothing near that town: Plano ISD and Plano
    4100 LLC are two. The rows are a name, an address and how many buildings, and a town goes with the first two digits
    of its ZIP code."""
    at, goes = defaultdict(list), {}
    for name, desk, n in rows:
        if not PUBLIC.search(name):
            at[desk].append((name, n))
    many = lambda desk: sum(n for _, n in at[desk])
    near = lambda desk: desk.split()[-1][:3]
    heads = defaultdict(list)
    for desk in sorted(at, key=many, reverse=True):
        words = start(at[desk]) if len(at[desk]) > 2 else at[desk][0][0].split() if len(at[desk]) == 1 else []
        if not words or len(words[0]) < 4 or not tells(words[:1]) or not near(desk).isdigit():
            continue
        if VAGUE.match(words[0]) or any((near(desk)[:2], " ".join(words[: i + 1])) in towns for i in range(3)):
            continue
        for main, brand in heads[near(desk)]:
            if words[: len(brand)] == brand or (len(at[desk]) > 2 and brand[: len(words)] == words):
                goes[desk] = main
                break
        else:
            if len(at[desk]) > 2:
                heads[near(desk)].append((desk, words))
    return goes


def known_desks(names: dict, desks: dict) -> dict[str, str]:
    """The address of a name that has the same one in several states. Ohio's map leaves addresses out, and this is how
    Duke Realty's buildings there still meet the ones it has elsewhere."""
    seen: dict = defaultdict(lambda: defaultdict(set))
    for name, at, state in names:
        if desk := desks[name, at]:
            seen[name][desk].add(state)
    out = {}
    for name, its in seen.items():
        most = max(its, key=lambda d: len(its[d]))
        if len(its[most]) > 1 and 2 * len(its[most]) >= sum(map(len, its.values())):
            out[name] = most
    return out


# Every county has a board of education, and they are no one owner
EVERYWHERE = re.compile(
    r"(?:county )?(?:board of (?:education|public instruction|(?:county )?commissioners|supervisors|trustees)|schools?|"
    r"school (?:board|district)|public schools|(?:independent|consolidated) school district|county|city|town|church|housing authority|"
    r"(?:first |st \w+ )?(?:united methodist|baptist|presbyterian|lutheran|catholic|christian) church)"
)


def one_each(rows: list[tuple[tuple, str, int]]) -> dict[tuple, str]:
    """Puts every name in exactly one group, so an owner has the same buildings whichever of them you came from. The rows
    are who (a name, an address and a state), the group its address is in or "", and how many buildings.

    A name with no address goes where the same name is in that state. One with two addresses there is one owner if the
    smaller address is mostly its own. A city or a school board has to be at home at both, since a company can pay the
    taxes on a building that a public body owns, and a development authority never brings its buildings along."""
    there, titled = Counter(), Counter()
    at: dict = defaultdict(Counter)
    for (name, _, state), desk, n in rows:
        there[desk] += n
        titled[desk] += n * bool(TITLE.search(name))
        at[name, state][desk] += n
    out, goes = {}, {}
    for (name, state), desks in at.items():
        alone = f"{name}, {state}"
        home = lambda d: 2 * desks[d] >= there[d]
        if TITLE.search(name):
            fits = lambda d: titled[d] == there[d]
        elif PUBLIC.search(name):
            fits = home
        else:
            fits = lambda d: True
        main = max((d for d in desks if d and fits(d)), key=lambda d: (desks[d], there[d], d), default="")
        for desk in desks:
            if not desk:
                out[name, state, desk] = main or alone
            elif main and desk != main and home(desk) and fits(desk):
                goes[desk] = main
    end = lambda d, seen=(): d if d not in goes or d in seen else end(goes[d], (*seen, d))
    return {who: end(out.get((who[0], who[2], desk), desk)) for who, desk, _ in rows}


# Offices of the largest landlords, read by a person. Many send their tax bills to more than one, and some of these say
# nowhere on the line whose they are. tests/test_owners.py checks that a bill at each of them does name the landlord.
LANDLORDS = json.loads((ROOT / "scripts" / "landlords.json").read_text())
HOMES = {desk: its["at"][0] for its in LANDLORDS.values() for desk in its["at"]}


def landlords_of(names: dict, has: Counter) -> dict[tuple, str]:
    """Which landlord every name belongs to, as the address most of its tax bills go to."""
    n = lambda who: has[names[who]["id"]]
    desks = meet([(who[0], who[1], o["mail"]) for who, o in names.items()])
    towns = {(at[3][:2], at[4]) for _, at, _ in names if at and at[3]}
    for same in (lambda rows: one_brand(rows, towns), moved):
        goes = same([(who[0], desks[who[:2]], n(who)) for who in names if desks[who[:2]]])
        desks = {who: goes.get(desk, desk) for who, desk in desks.items()}
    desks = {who: HOMES.get(desk, desk) for who, desk in desks.items()}
    known = known_desks(names, desks)
    return one_each([(who, desks[who[:2]] if who[1] else known.get(who[0], ""), n(who)) for who in names])
