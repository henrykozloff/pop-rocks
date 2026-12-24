"""Puts the towns in data/app/towns.json where they really are.

GeoNames has a few hundred towns at the wrong spot. Jackson, New Jersey, was 34 miles away in Camden County, and Holly
Springs, Mississippi, was there twice, with the wrong one first. The Census Bureau's gazetteer and the post office's own
name for the closest ZIP code say where each one is. A place neither of them knows, mostly a neighborhood of a big city,
stays as it was.

    python3 scripts/data/fetch.py gazetteer
    python3 scripts/check_towns.py          after scripts/build_towns.mjs, and again changes nothing"""

import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW, TOWNS, ZIPS = (
    ROOT / "data" / "raw" / "towns",
    ROOT / "data" / "app" / "towns.json",
    ROOT / "data" / "app" / "zips.json",
)
KIND = re.compile(
    r" (?:city|town|village|borough|cdp|township|charter|municipality|plantation|gore|grant|(?:urban|metro\w*|unified"
    r"|consolidated)\b.*|\(balance\))$",
    re.I,
)
NEAR_MI = 5.0  # how far from the edge of a town its point can be
POST_MI = 12.0  # how far a ZIP code's point can be from the town it is named after
# 29,131 people live in Voorhees Township, and GeoNames has them at a small place of the same name 50 miles away
WRONG = {("voorhees", "NJ")}


def key(name: str) -> str:
    name = re.sub(r"\b(?:saint|st\.?)\b", "st", name.lower()).removesuffix(", d.c.")
    return re.sub(r"[^a-z]", "", name)


def miles(a: tuple, b: tuple) -> float:
    return math.hypot((a[0] - b[0]) * math.cos(math.radians(a[1])) * 69.17, (a[1] - b[1]) * 69)


def gazetteer() -> dict[tuple, list[tuple]]:
    """Every city, town and township by name and state: where its middle is, and how far its edge is from there."""
    found = defaultdict(list)
    for name in ("place", "cousubs"):
        for row in csv.DictReader(open(RAW / f"2024_Gaz_{name}_national.txt", encoding="utf-8-sig"), delimiter="\t"):
            row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
            town = row["NAME"]
            if town.endswith(" CCD") or row["USPS"] == "PR":
                continue  # the Census Bureau's own way to cut up a county, not a town
            while (short := KIND.sub("", town)) != town:
                town = short
            edge = math.sqrt(float(row["ALAND_SQMI"]) / math.pi)
            found[key(town), row["USPS"]].append((float(row["INTPTLONG"]), float(row["INTPTLAT"]), edge))
    return found


def post_office() -> dict[tuple, list[tuple]]:
    """The ZIP codes that go by each town's name."""
    z, found = json.loads(ZIPS.read_text()), defaultdict(list)
    for i, c in enumerate(z["city"]):
        town, _, state = z["cities"][c].rpartition(", ")
        found[key(town), state].append((z["xy"][2 * i] / 1000, z["xy"][2 * i + 1] / 1000))
    return found


def main():
    t, census, post = json.loads(TOWNS.read_text()), gazetteer(), post_office()
    xy = [(t["xy"][2 * i] / 1e4, t["xy"][2 * i + 1] / 1e4) for i in range(len(t["names"]))]
    names = [(key(n), t["states"][s]) for n, s in zip(t["names"], t["st"])]
    there = lambda i: (
        names[i] not in WRONG
        and any(miles(xy[i], p) < p[2] + NEAR_MI for p in census[names[i]])
        or any(miles(xy[i], p) < POST_MI for p in post[names[i]])
    )
    same = defaultdict(list)
    for i, name in enumerate(names):
        same[name].append(i)
    gone, moved = set(), 0
    for name, rows in same.items():
        right = [i for i in rows if there(i)]
        for i in set(rows) - set(right):
            # The same town twice has about as many people both times
            twin = [j for j in right if 0.75 < (t["pop"][i] + 1) / (t["pop"][j] + 1) < 1.33]
            spots = [p for p in census[name] if any(miles(p, z) < p[2] + POST_MI for z in post[name])]
            if twin:
                gone.add(i)
                print(
                    f"twice  {t['names'][i]}, {name[1]}: {t['pop'][i]:,}, {miles(xy[i], xy[twin[0]]):.0f} miles from the right one"
                )
            elif not right and spots:
                to = min(spots, key=lambda p: min(miles(p, z) for z in post[name]))
                print(f"moved  {t['names'][i]}, {name[1]}: {t['pop'][i]:,}, {miles(xy[i], to):.0f} miles")
                xy[i], moved = to, moved + 1
    left = [i for i in range(len(names)) if i not in gone]
    for field in ("names", "st", "pop"):
        t[field] = [t[field][i] for i in left]
    t["xy"] = [round(v * 1e4) for i in left for v in xy[i][:2]]
    t["source"] = (
        "GeoNames, places of 1,000 people or more (CC BY 4.0), checked against the US Census Bureau's gazetteer"
    )
    TOWNS.write_text(json.dumps(t, separators=(",", ":"), ensure_ascii=False))
    print(f"{len(names):,} towns: {moved} moved, {len(gone)} were there twice")


if __name__ == "__main__":
    main()
