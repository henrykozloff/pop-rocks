"""Everything the panel says about one site for one factory, in plain words. Every line says where it came from."""

from __future__ import annotations

import re

from poprocks import energy, power, scout
from poprocks.plants import KINDS, acres_needed, why
from poprocks.sources import SOURCES, tag

RULE = "Pop Rocks rule of thumb"
BIGGEST_SQUARE = 350  # acres. The land search stops measuring there, so a site that big may be bigger
THIRSTY = {
    "chips": "Chip plants can use millions of gallons a day",
    "food": "Food plants use a lot of water",
    "cells": "Cooling a battery plant takes a lot of water",
}


def row(label, value, detail="", source="", flag=False) -> dict:
    return {"label": label, "value": value, "detail": detail, "source": source, "flag": flag}


def sub_name(s: dict) -> str:
    if s.get("tap"):
        return f"New substation on the {s['kv']:.0f} kV line"
    kv = f"{s['kv']:.0f} kV" if s["kv"] > 0 else "voltage not mapped"
    return f"{'Where mapped lines end' if s['est'] else s['name'] or 'Unnamed substation'}, {kv}"


def build(facts: dict, site: dict, plant: dict, sun, air, zoning: dict, flood: dict, land: dict, drawing: dict) -> dict:
    """`facts` comes from Atlas.facts, `site` is the row poprocks/scout.py scores, `drawing` is what the blueprint needs."""
    grid, util, (kind, sqft, mw) = facts["grid"], facts["utility"], (plant["kind"], plant["sqft"], plant["mw"])
    scored = scout.score(site, mw, sqft)
    answer = scored["answer"]
    supply = power.source(grid, mw)
    way = scout.compass(facts["lon"], facts["lat"], supply["lon"], supply["lat"]) if supply else None
    return {
        "id": site.get("id"),
        "lon": facts["lon"],
        "lat": facts["lat"],
        "name": facts["place"],
        "county": facts["county"],
        "state": facts["state"],
        **plant,
        "kind_name": KINDS[kind]["name"],
        "acres": site.get("acres"),
        "needs_acres": round(acres_needed(sqft)),
        "score": scored["score"],
        "parts": scored["parts"],
        "answer": {
            **answer,
            "label": power.LEVELS[answer["level"]],
            "reach_mw": power.reach(grid, mw),
            "source": f"{grid['spare']['source']}"
            if answer["basis"] == "utility"
            else f"{RULE}, from {tag('substations')} and {tag('lines')}",
        },
        "supply": supply and {**supply, "way": way, "text": sub_name(supply)},
        "groups": [
            {"title": "The grid here", "rows": grid_rows(facts, mw, supply, way, answer["level"])},
            {"title": "The land", "rows": land_rows(site, sqft, land, zoning, flood, drawing["spot"]["crosses"])},
            {"title": "People and freight", "rows": other_rows(facts)},
        ],
        "why_mw": "You set this number yourself. The split between systems is still the estimate for this kind of plant."
        if plant["own_mw"]
        else why(kind),
        "call": call(facts, supply, mw),
        "gaps": gaps(kind, zoning, flood),
        "energy": energy.plan(kind, sqft, sun, air, util["cents"], mw),
        **drawing,
        "sources": [
            SOURCES[k]
            for k in (
                "substations",
                "lines",
                "plants",
                "price",
                *(("cells", "cell_split") if kind == "cells" else ("mecs",)),
                "sun",
                "clock",
                "land",
                "height",
                "use",
                "buildings",
                "highways",
                "rail",
                "labor",
            )
        ],
    }


def grid_rows(facts: dict, mw: float, supply: dict | None, way: str | None, level: str) -> list[dict]:
    g, util, out = facts["grid"], facts["utility"], []
    if supply:
        named, away = tag("lines" if supply.get("tap") else "substations"), f"{power.fmt_mi(supply['mi'])} {way}"
        if level == "no":
            weak = f"{sub_name(supply)}. Too weak or too far for {power.fmt_mw(mw)}."
            out.append(row("Closest it could plug in", away, weak, named, flag=True))
        else:
            out.append(row("Would plug in at", away, sub_name(supply), named))
    if supply and level != "no":
        second = power.backup(g, mw)
        out.append(
            row(
                "Backup source",
                power.fmt_mi(second["mi"]) if second else "None that suits it within 5 miles",
                f"{sub_name(second)}. A second feed keeps the plant running if the first one trips."
                if second
                else "One line down would stop the plant.",
                tag("substations"),
                flag=not second,
            )
        )
    near = g["subs"]["any"]
    if near and (not supply or abs(near["mi"] - supply["mi"]) > 0.05):
        out.append(row("Closest local substation", power.fmt_mi(near["mi"]), sub_name(near), tag("substations")))
    spare = g["spare"]
    if spare:
        out.append(
            row(
                "Spare room on local lines",
                power.fmt_mw(spare["mw"]),
                f"Published by {spare['utility']}",
                spare["source"],
            )
        )
    else:
        out.append(
            row(
                "Spare room on local lines",
                "Not published",
                "The utility here doesn't put this on a public map, so only it can say.",
                flag=True,
            )
        )
    hv = g["line220"]
    out.append(
        row(
            "Closest big power line",
            power.fmt_mi(hv["mi"]) if hv else "Over 60 miles",
            f"{hv['kv']:.0f} kV" if hv else "220 kV and up",
            tag("lines"),
        )
    )
    out.append(
        row(
            "Power plants within 25 miles",
            power.fmt_mw(g["gen_mw"]),
            f"{g['gen_n']} running"
            + (f", with {power.fmt_mw(facts['coming_mw'])} more planned" if facts["coming_mw"] else ""),
            tag("plants"),
        )
    )
    if util["cents"]:
        out.append(
            row(
                "Industrial power price",
                f"{util['cents']:.1f}¢ a kWh",
                f"{util['name']}{chr(39) if util['name'].endswith('s') else chr(39) + 's'} average"
                if util["own_price"]
                else "State average. A plant this size would get its own rate.",
                tag("price"),
            )
        )
    return out


def land_rows(site: dict, sqft: int, land: dict, zoning: dict, flood: dict, crosses: list[str]) -> list[dict]:
    need, out = acres_needed(sqft), []
    if site.get("acres"):
        short = site["acres"] < scout.ENOUGH * need
        out.append(
            row(
                "Open land in one piece",
                f"{'At least ' if site['acres'] >= BIGGEST_SQUARE else 'About '}{site['acres']:.0f} acres",
                f"This plant wants about {need:.0f}. It was {site['cover']} in 2021, and no large building has been mapped on it since.",
                f"{tag('land')}. {tag('buildings')}",
                flag=short,
            )
        )
        out.append(row("Slope", f"{site['slope']:.1f}%", "Under 2.5% keeps earthwork cheap", tag("height")))
        mi = site["industrial_mi"]
        out.append(
            row(
                "Closest industrial land",
                "Next door" if mi < 0.25 else "Over 5 miles" if mi > 5 else power.fmt_mi(mi),
                "A hint that industry is welcome here",
                tag("use"),
            )
        )
    elif land["water"]:
        out.append(row("Open land", "Water", "Most of this spot is under water.", tag("land"), flag=True))
    elif land["protected"]:
        out.append(
            row(
                "Open land",
                "Hard to build on",
                "Most of the half mile around it is homes, a park, a base or protected land.",
                tag("use"),
                flag=True,
            )
        )
    else:
        out.append(
            row(
                "Open land",
                f"{100 * land['open']:.0f}% open",
                "Within about half a mile, in 2021. The rest is built up, wooded, wet or protected.",
                tag("land"),
                flag=land["open"] < 0.35,
            )
        )
        out.append(
            row(
                "Slope",
                land["steep"],
                "Across the same half mile",
                tag("height"),
                flag=land["steep"] in ("Rolling", "Steep"),
            )
        )
    if crosses:
        out.append(
            row(
                "In the way",
                " and ".join(crosses)[:1].upper() + " and ".join(crosses)[1:],
                "The building as drawn would sit across it. A smaller or longer building might clear it.",
                tag("lines"),
                flag=True,
            )
        )
    if zoning["known"]:
        out.append(
            row("Zoning for a factory", zoning["verdict"], zoning["text"], zoning["source"], flag=not zoning["good"])
        )
    if flood["known"]:
        out.append(row("Flood risk", flood["verdict"], flood["text"], tag("flood"), flag=not flood["good"]))
    return out


def other_rows(facts: dict) -> list[dict]:
    hw, rl, gas, city, labor = facts["highway"], facts["rail"], facts["gas"], facts["city"], facts["labor"]
    pay = (
        f"In the county they pay ${labor['wage']:,.0f} a week, against ${labor['us_wage']:,.0f} nationally."
        if labor["wage"]
        else "The county's own number is hidden, because so few employers are there."
    )
    out = [
        row(
            "Factory jobs within a drive",
            f"{labor['near']:,}",
            f"Counties within about 40 miles. {pay}",
            tag("labor"),
            flag=labor["near"] < 5000,
        ),
        row("Closest big city", power.fmt_mi(city["mi"]), city["name"], tag("towns")),
        row("Freeway", power.fmt_mi(hw["mi"]), hw["name"] or "Interstate or freeway", tag("highways")),
        row("Freight rail", power.fmt_mi(rl["mi"]), rl["owner"] or "", tag("rail")),
    ]
    if gas:
        out.append(row("Gas pipeline", power.fmt_mi(gas["mi"]), gas["operator"] or "", tag("gas")))
    return out


def call(facts: dict, supply: dict | None, mw: float) -> dict:
    """Who to ring next, and what to ask so the answer is useful."""
    util = facts["utility"]
    where = "the closest substation"
    if supply and (supply.get("tap") or (supply["kv"] and (supply["est"] or not supply["name"]))):
        kind = "line" if supply.get("tap") else "substation"
        where = f"the {supply['kv']:.0f} kV {kind} {power.fmt_mi(supply['mi'])} away"
    elif supply and supply["name"]:
        where = f"the {re.sub(r' substation$', '', supply['name'], flags=re.I)} substation"
    ask = [
        f"Does {where} have room for {power.fmt_mw(mw)} of new load, and what is the earliest date it could flow?",
        "How much new load is already promised to others ahead of us?",
        "What voltage would you serve us at, and who pays for the line and the transformer?",
        "What does the study cost, and how long does it take?",
        "If a battery on site covers your busiest hours, could the plant connect sooner?",
    ]
    return {
        "utility": util["name"],
        "sure": util["sure"],
        "others": util["others"],
        "ask": ask,
        "desk": "economic development or large load desk",
    }


def gaps(kind: str, zoning: dict, flood: dict) -> list[dict]:
    out = [
        {
            "what": "Who owns it",
            "text": "Pop Rocks doesn't track owners or listings. The county assessor's map shows the parcel and its owner.",
        }
    ]
    if not zoning["known"]:
        out.append({"what": "Zoning", "text": zoning["text"]})
    if not flood["known"]:
        out.append({"what": "Flood risk", "text": flood["text"]})
    water = f"{THIRSTY[kind]}, so ask" if kind in THIRSTY else "Ask"
    return out + [
        {"what": "Water and sewer", "text": f"{water} the city what its mains and treatment plant have left."},
        {
            "what": "Earthquakes, wetlands and soil",
            "text": "None of these are checked. USGS maps the shaking, and an environmental survey finds the rest.",
        },
    ]
