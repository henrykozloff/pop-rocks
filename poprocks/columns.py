"""A table on a page of a PDF. The file only says where each word stands, and a cell can go on for several lines, so the
rows are put back together here."""

from __future__ import annotations

import re
from collections import Counter

from poprocks.listing import WAY
from poprocks.roster import AREA, NAMES, _names_columns, lead

TALLEST = 4  # lines in the names of the columns
ADDRESS = "Address"  # what its column is called here, whatever else is in the name: "Location / Contact"
PHONE = re.compile(r"\d{3}\W{1,2}\d{3}\W\d{4}")
Phrase = tuple[int, int, str]  # where it starts and ends on its line, and what it says


def phrases(line: str) -> list[Phrase]:
    """The words of a line that stand together. More than one space means another column, except inside a phone number."""
    line = re.sub(r"(\d{3}-)( +)(\d{4})\b", r"\1\3\2", line)
    return [(*m.span(), m[0]) for m in re.finditer(r"\S+(?: \S+)*", line)]


def table(page: str, names: list[Phrase] = ()) -> tuple[list[list[str]], list[Phrase], int]:
    """The rows of the table on a page whose words stand where they are printed, the names of its columns, and the line
    those are on. A table that goes on from the page before has the `names` it had there."""
    lines = [phrases(line) for line in page.splitlines()]
    at, below = 0, 0
    if found := head(lines):
        names, at, below = found
        if over := stacked(lines[at:below], names):
            rows = _numbered(lines[below:], names, over)
            return (rows, [(0, 0, name) for name in (ADDRESS, *over.values())], at) if rows else ([], names, 0)
    if not names:
        return [], [], 0
    rows, filled = _rows([[], *lines[below:]], names)
    if not found and len(filled) < 2 and (starts := [line[0][0] for line in lines if line]):
        # The next page can have another margin, and then everything ends up under one name
        moved = names[0][0] - min(starts)
        rows, filled = _rows([[], *lines], [(a - moved, b - moved, name) for a, b, name in names])
    for i, (_, _, name) in enumerate(names[:-1]):
        # In some files the names are set wider than what stands under them, and the sizes end up under the next one
        if AREA.search(name) and i not in filled and all(re.search(r"\d,?\d{3}", row[i + 1]) for row in rows):
            rows = [[*row[:i], row[i + 1], "", *row[i + 2 :]] for row in rows]
    return (rows, names, at) if len(rows) > 1 else ([], names, 0)


def _rows(lines: list[list[Phrase]], names: list[Phrase]) -> tuple[list[list[str]], set[int]]:
    """The rows under the names of the columns, and which columns have anything in them."""
    home = next(i for i, (_, _, name) in enumerate(names) if name == ADDRESS)
    cells = [{} for _ in lines]  # the phrases of each line, under the name they stand below
    for line, here in zip(lines, cells):
        for phrase in line:
            here.setdefault(_under(phrase, names), []).append(phrase[2])
    addresses, rows = [" ".join(c.get(home, [])) for c in cells], []
    for start, street, end in records(addresses, [not line for line in lines]):
        row = [" ".join(text for c in cells[start:end] for text in c.get(i, [])) for i in range(len(names))]
        # Without the name of the park above it and the brokers under it
        row[home] = " ".join(text for text in addresses[street:end] if text and not PHONE.search(text))
        rows.append(row)
    return rows, {i for c in cells for i in c}


def stacked(top: list[list[Phrase]], names: list[Phrase]) -> dict[tuple[int, int], str]:
    """The names of the columns when there are several over each other, by their column and their line: "Available SF"
    over "Office SF" over "Bldg SF". The first line of a row then has the first of them, and so on."""
    of = {(_under(phrase, names), j): phrase[2] for j, line in enumerate(top) for phrase in line}
    sizes = Counter(i for (i, _), name in of.items() if AREA.search(name) and names[i][2] != ADDRESS)
    return (
        {at: name for at, name in sorted(of.items()) if names[at[0]][2] != ADDRESS}
        if max(sizes.values(), default=0) > 1
        else {}
    )


def _numbered(lines: list[list[Phrase]], names: list[Phrase], over: dict[tuple[int, int], str]) -> list[list[str]]:
    """The rows under names that are `stacked`. Each begins with its place in the list."""
    home = next(i for i, (_, _, name) in enumerate(names) if name == ADDRESS)
    starts, count = [], None
    for i, line in enumerate(lines):
        first = line and _under(line[0], names) == home and re.match(r"(\d{1,3})(?: |$)", line[0][2])
        if first and int(first[1]) == (int(first[1]) if count is None else count + 1):
            starts, count = [*starts, i], int(first[1])
    rows = []
    for start, end in zip(starts, [*starts[1:], len(lines)]):
        cells = {}
        for j, line in enumerate(lines[start:end]):
            for phrase in line:
                i = _under(phrase, names)
                text = re.sub(r"^\d{1,3}(?: |$)", "", phrase[2]) if j == 0 and phrase is line[0] else phrase[2]
                cells.setdefault(0 if i == home else (i, j) if (i, j) in over else max(over), []).append(text)
        rows.append([" ".join(cells.get(at, [])).strip() for at in (0, *over)])
    return rows


def head(lines: list[list[Phrase]]) -> tuple[list[Phrase], int, int] | None:
    """The names of the columns, the first line they are on and the line after them."""
    for i, line in enumerate(lines):
        if len(line) < 2:
            continue
        names, best = [], None
        for j in range(i, min(i + TALLEST, len(lines))):
            if any(re.search(r"\d", text) for _, _, text in lines[j]):
                break
            names = _joined(names, lines[j])
            if _is_head([text for _, _, text in names]):
                best = names, i, j + 1
        if best:
            names, *at = best
            home = next(i for i, (_, _, name) in enumerate(names) if _is_address(name))
            names[home] = (*names[home][:2], ADDRESS)
            return names, *at
    return None


def _is_head(names: list[str]) -> bool:
    return len(names) > 2 and any(map(_is_address, names)) and any(map(AREA.search, names)) and _names_columns(names)


def _is_address(name: str) -> bool:
    return any(p.search(name) for p in NAMES["address"])


def _joined(names: list[Phrase], line: list[Phrase]) -> list[Phrase]:
    """The names so far with another line of them, each part under the one it belongs to."""
    out = list(names)
    for a, b, text in line:
        over = [n for n in out if a < n[1] and n[0] < b]
        if over:
            out = [n for n in out if n not in over]
            a, b = min(a, *(n[0] for n in over)), max(b, *(n[1] for n in over))
            text = " ".join([*(n[2] for n in over), text])
        out.append((a, b, text))
    return sorted(out)


def _under(phrase: Phrase, names: list[Phrase]) -> int:
    """The column a phrase is in: the name it shares the most room with, or else the closest."""
    a, b, _ = phrase
    return max(range(len(names)), key=lambda i: min(b, names[i][1]) - max(a, names[i][0]))


# "Rhyne Road & Mount Holly Road", for a building that has no number yet
CORNER = re.compile(rf"(?:[A-Z][\w.'’]* ){{1,3}}{WAY}\b\.? (?:&|and|at) (?:[A-Z][\w.'’]* ){{1,3}}{WAY}\b\.?$", re.I)


def _street(texts: list[str], i: int) -> bool:
    """Whether a line starts with a street, which can go on on the next one: "2400 SW Kanner", "Highway"."""
    on_two = re.match(r"\d", texts[i]) and lead(" ".join(texts[i : i + 2]))
    return bool(lead(texts[i]) or on_two or CORNER.match(texts[i]))


def records(addresses: list[str], blank: list[bool]) -> list[tuple[int, int, int]]:
    """Every row's first line, the line with its street and the line after its last, given what stands under "Address"
    on each line and which lines are `blank`. A row begins with its street, or with the name above it."""
    streets = [i for i in range(len(addresses)) if _street(addresses, i)]
    starts = []
    for before, i in zip([-1, *streets], streets):
        top = i
        # The words right above a street are the name of the building, unless they belong to the row before
        while top - 1 > before and addresses[top - 1]:
            top -= 1
        if top - 1 <= before:
            top = i
        # Other cells can be taller than the address, so a row begins after the last blank line above it
        gap = next((j + 1 for j in range(top - 1, before, -1) if blank[j]), top)
        starts.append(gap)
    return list(zip(starts, streets, [*starts[1:], len(addresses)]))
