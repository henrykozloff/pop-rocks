"""How often a pasted email comes back whole: every building in it, each with its own size and its own amps.

Every test writes four real addresses down in one of ten layouts, with the kind of names, greetings and details brokers
put around them, and holds what Pop Rocks reads against what went in.

    python scripts/benchmark_paste.py [how many emails] [a number to draw them with]"""

from __future__ import annotations

import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from sqlalchemy import select

from poprocks import roster
from poprocks.buildings import Buildings, buildings

NAMES = [
    "Gateway Center",
    "Airport Logistics Park",
    "Building C",
    "Crossroads Industrial Building",
    "The Property at Dell Road",
    "Bldg 4",
    "Commerce Center 100",
    "Hi-Lex",
    "Canada Dry Building",
]
DETAILS = [
    "36' clear, ESFR, 40 dock doors",
    "on-site parking",
    "heavy power, hi-bay",
    "5,000 SF office",
    "12 acres, fenced yard",
    "available June 2027",
    "LED lighting, 185' truck court",
    "Zoned M-1, near I-10",
    "Asking $0.95/SF NNN",
    "5,000 SF of office and a 2,000 SF mezzanine",
]
GREETINGS = [
    "",
    "Hi,\n\nSee below:\n\n",
    "Hi team, here is what we have:\n\n",
    "December availability\n\n",
]
# a: address, t: town, n: name, s: size, p: amps, d: details
LAYOUTS = [
    "{a}, {t}, {s} SF, {p} amps",
    "{a}\n{t}\n{s} SF, {p} amps, {d}",
    "{n}\n{a}, {t}\n{s} SF | {p} amps | {d}",
    "{a}, {t}\n{s} SF available, {d}\n{p}A 480V service",
    "- {a}, {t} - {s} SF - {p} amps - {d}",
    "{n}, {t}\n{a}\nSize: {s}\nPower: {p} amps\n{d}",
    "{A}, {T}\n{s} SF WITH {p} AMPS, {D}",
    "{a}, {t}, {d}, {s} SF, {p} amps",
    "{a}\n{n}, {t}, {s} SF, {p} amps",
    "{n}, {t}, {s} SF, {p} amps\n{a}",
]


def main(emails: int = 1000, seed: int = 7):
    rng, b = random.Random(seed), buildings.c
    with Buildings().engine.connect() as db:
        known = db.execute(select(b.address, b.city, b.state, b.zip, b.sqft).where(b.address != "", b.city != "")).all()
    wrong = Counter()
    for k in range(emails):
        layout, parts, wanted = LAYOUTS[k % len(LAYOUTS)], [], []
        for a, city, state, code, sqft in rng.sample(known, 4):
            t = f"{city}, {state}" + (f" {code}" if code and rng.random() < 0.4 else "")
            amps, d = rng.choice([800, 1200, 2000, 3000, 4000]), rng.choice(DETAILS)
            told = {"a": a, "t": t, "n": rng.choice(NAMES), "s": f"{sqft:,}", "p": f"{amps:,}", "d": d}
            parts.append(layout.format(**told, A=a.upper(), T=t.upper(), D=d.upper()))
            wanted.append((sqft, amps))
        gap = "\n" if "\n" not in layout or rng.random() < 0.3 else "\n\n"
        text = rng.choice(GREETINGS) + gap.join(parts) + rng.choice(["", "\n\nThanks,\nDana"])
        if [(r["sqft"], r["amps"]) for r in roster.read(text)["rows"]] != wanted:
            wrong[layout] += 1
    print(f"{emails - sum(wrong.values()):,} of {emails:,} emails came back whole")
    for layout, n in wrong.most_common():
        print(f"{n:5} of {emails // len(LAYOUTS)} wrong in  {layout!r}")


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
