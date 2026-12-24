"""Everything the panel says about one site for one factory, in plain words. Every line says where it came from."""

from __future__ import annotations

import math
import re

from poprocks import buildings, comps, energy, power, scout, service, waits
from poprocks.plants import KINDS, acres_needed, sized_by, why as why_mw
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
        else why_mw(kind),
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
                *sized_by(kind),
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
                price_note(util),
                tag("price"),
                flag=odd_price(util),
            )
        )
    return out


def odd_price(util: dict) -> bool:
    """A few odd accounts can throw a small utility's average far off."""
    return bool(util["own_price"] and util["state_cents"] and not 0.6 < util["cents"] / util["state_cents"] < 1.5)


def price_note(util: dict) -> str:
    if not util["own_price"]:
        return "State average. A plant this size would get its own rate."
    whose = f"{util['name']}{chr(39) if util['name'].endswith('s') else chr(39) + 's'} average"
    if odd_price(util):
        return f"{whose}. That is far from the state's {util['state_cents']:.1f}¢ and may come from a few odd accounts, so ask for the real rate."
    return whose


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


# ---------- a building that already stands ----------

HOSTS = "Hines, on what warehouses were built with"
MAKERS = "Pop Rocks' own guess, from EIA's 2022 manufacturing survey"
SCALED = "Pop Rocks' own guess, scaled down from what Hines says bigger warehouses were built with"


def percent(share: float) -> str:
    return "All" if share > 0.994 else "None" if share < 0.01 else f"{100 * share:.0f}%"


def amps(a: float) -> str:
    return f"{round(a, -1) if a < 1000 else round(a, -2):,.0f} amps"


def powered(row: dict, facts: dict, plant: dict, has: dict, ifs: list, plan: dict) -> dict:
    """The numbers every list of buildings shows, and the building's own page starts from."""
    share, sqft, factory = plan["cases"]["grid"]["share"], plant["sqft"], buildings.is_factory(row)
    need = service.amps_for(plan["need_mw"], has["volts"])
    supply = power.source(facts["grid"], plant["mw"])
    way = scout.compass(facts["lon"], facts["lat"], supply["lon"], supply["lat"]) if supply else None
    answer = power.answer(facts["grid"], plant["mw"])
    wait = waits.wait(way_to(plan, has, answer))["says"] if need > has["amps"] else ""
    return {
        "name": buildings.title(row),
        "place": ", ".join(p for p in (row["city"], row["state"]) if p),
        "lon": row["lon"],
        "lat": row["lat"],
        **plant,
        "building": {
            "sqft": row["sqft"],
            "space": sqft if sqft < row["sqft"] else None,
            "use": row["use"],
            "name": row["name"] if row["address"] else "",
            "height": row["height"],
        },
        "service": {
            **has,
            "ifs": [{**i, "says": percent(i["share"])} for i in ifs],
            "main": has.get("main"),
            "need_amps": round(need),
            "short_amps": round(max(0.0, need - has["amps"])),
            "cap_mw": round(plan["cap_mw"], 3),
            "share": share,
            "helped": plan["cases"]["both"]["share"],
            "says": percent(share),
            "source": "" if has["known"] else guessed_from(row),
            "plant": factory,
        },
        "outside": {
            "level": answer["level"],
            "label": power.LEVELS[answer["level"]],
            "why": answer["why"],
            "wait": wait,
        },
        "supply": supply and {**supply, "way": way, "text": sub_name(supply)},
        "utility": facts["utility"]["name"],
    }


def building(
    row: dict,
    facts: dict,
    plant: dict,
    has: dict,
    ifs: list,
    plan: dict,
    others: list,
    zoning: dict,
    flood: dict,
    drawing: dict,
):
    """How much automation one real building can power, and what would power the rest. `has` is its electrical service:
    what someone typed in, or what a building its size usually gets."""
    told = powered(row, facts, plant, has, ifs, plan)
    kind, sqft, mw = plant["kind"], plant["sqft"], plant["mw"]
    util, volts, supply = facts["utility"], has["volts"], told["supply"]
    share, factory = told["service"]["share"], told["service"]["plant"]
    need = service.amps_for(plan["need_mw"], volts)
    short = max(0.0, need - has["amps"])
    answer = power.answer(facts["grid"], mw)
    part = sqft < row["sqft"]
    known, main = usually(has, row, volts), has.get("main")
    one = KINDS[kind]["one"]
    floor = f"all {sqft:,} square feet" if part else "the whole floor"
    why = f"{known} {one[0].upper()}{one[1:]} on {floor} needs a service of about {amps(need)}{f' at {volts:,.0f} volts' if has['known'] or volts == service.VOLTS else ''}."
    tight = share > 0.994 and need > (0.9 if has["known"] else 0.8) * has["amps"]
    if plan["starved"]:
        why = f"{known} That looks too small even for the lights and forklifts of {floor}, so check the number or look for a second service."
    elif tight:
        why += " It only just fits" + (
            ", with little left for a heat wave." if has["known"] else ", so get the real number before counting on it."
        )
    elif main and main["share"] > share + 0.005:
        rest = "all of it" if main["share"] > 0.994 else percent(main["share"])
        why += f" With what the rest of the building likely leaves unused it could run {rest}, so ask how many amps the lease can promise."
    elif 0.005 < share <= 0.994:
        why += " Whatever it can't reach would go on as plain storage."
    return {
        **{k: v for k, v in told.items() if k != "utility"},
        "id": None,
        "place": f"{told['place']} {row['zip'] or ''}".strip(),
        "county": facts["county"],
        "state": facts["state"],
        "kind_name": KINDS[kind]["name"],
        "service": {
            **told["service"],
            "like": comps.like(row["sqft"], factory),
            "tested": comps.tested(factory),
            "grown": plan["big_mw"] and grown(plan["need_mw"], volts),
        },
        "answer": {
            "level": "yes" if share > 0.994 else "maybe" if share >= 0.3 else "no",
            "label": percent(share),
            "why": why,
            "basis": "rule",
            "reach_mw": 0,
            "source": "",
        },
        "score": round(100 * share),
        "parts": [],
        "closest": None,
        "fixes": fixes(plan, has, answer, mw, facts["state"]),
        "others": sorted(others, key=lambda o: o["amps"]),
        "groups": [
            {"title": "The grid outside", "rows": outside_rows(facts, mw, supply, supply and supply["way"], answer)},
            {"title": "The building", "rows": inside_rows(row, zoning, flood)},
            {"title": "People and freight", "rows": other_rows(facts)},
        ],
        "why_mw": "You set this number yourself. The split between systems is still the estimate for this kind of plant."
        if plant["own_mw"]
        else why_mw(kind),
        "call": {
            "utility": util["name"],
            "sure": util["sure"],
            "others": util["others"],
            "desk": "new service or load desk",
            "ask": questions(has, part, short or tight, mw, need),
        },
        "gaps": [
            {
                "what": "The service it has",
                "text": "No public map lists a building's amps. The main breaker or the switchgear nameplate says it, and so does the landlord's electrician.",
            },
            {
                "what": "The local wires",
                "text": "The street lines and transformers that feed it aren't mapped here. Only the utility knows what they have left.",
            },
            {
                "what": "The floor and the roof",
                "text": "Clear height, slab strength and what the roof can carry aren't on any national map. A site visit settles all of them.",
            },
            {"what": "Who owns it", "text": "Pop Rocks doesn't track owners, tenants or listings."},
            *([] if zoning["known"] else [{"what": "Zoning", "text": zoning["text"]}]),
            *([] if flood["known"] else [{"what": "Flood risk", "text": flood["text"]}]),
        ],
        "energy": plan,
        **drawing,
        "sources": [
            SOURCES[k]
            for k in (
                "buildings",
                "addresses",
                *(() if has["known"] else ("service",)),
                *sized_by(kind),
                "substations",
                "lines",
                "plants",
                "price",
                "sun",
                "clock",
                "highways",
                "rail",
                "labor",
            )
        ],
    }


def guessed_from(row: dict) -> str:
    return MAKERS if buildings.is_factory(row) else HOSTS if row["sqft"] >= 200_000 else SCALED


def usually(has: dict, row: dict, volts: float) -> str:
    """What is known, or guessed, about the service of a building and of the part someone would take."""
    main, plant = has.get("main"), buildings.is_factory(row)
    amps_ = lambda a: f"{a:,.0f} amps"
    whole = main["amps"] if main else has["amps"]
    if has["known"]:
        return f"{'Your space' if main else 'It'} has {amps_(has['amps'])}."
    if main and main["known"]:
        told = f"The building has {amps_(whole)}"
    elif volts != service.VOLTS:
        told = f"A building this size would need about {amps_(whole)} at {volts:,.0f} volts to match the power it usually has"
    elif plant:
        told = f"Pop Rocks guesses a factory this size has about {amps_(whole)}, from 2.4 times the average use in EIA's survey"
        if whole > 3 * service.SIZES[-1]:
            told += ". That is counted at 480 volts, and one this big likely gets its power at a higher voltage"
    elif row["sqft"] > 1_000_000:
        told = f"No public rule covers a building over a million square feet, so this guesses about {amps_(whole)}"
    else:
        told = f"Buildings this size usually have about {amps_(whole)}"
    return f"{told}. An even share of that for your space is about {amps_(has['amps'])}." if main else f"{told}."


def grown(mw: float, volts: float) -> str:
    """The name of that service, short enough for a switch."""
    if volts > 600:
        return f"{math.ceil(service.amps_for(mw, volts)):,} amps"
    n, size = service.order(service.amps_for(mw))
    return "its own feed" if n > service.MANY else f"{size:,} amps" if n == 1 else f"{n} of {size:,} amps"


def bigger(has: dict, mw: float) -> str:
    """The service to ask for, in the sizes it is sold in. New ones this big come at 480 volts, or higher still."""
    n, size = service.order(service.amps_for(mw))
    now = f"{has['amps']:,.0f} amps at {has['volts']:,.0f} volts it {'has' if has['known'] else 'likely has'}"
    if has["volts"] > 600:
        need = service.amps_for(mw, has["volts"])
        return f"Ask the utility to raise the {now} to about {math.ceil(need):,}. The transformers after it may need to grow too."
    if n > service.MANY:
        return f"A load this big usually gets its own feed at a higher voltage, with its own transformers. That is instead of the {now}."
    gap = service.amps_for(mw, has["volts"]) - has["amps"]
    close = (
        f"The whole floor is only about {max(gap, 1):,.0f} amps short, so ask what trimming the plan would save first. "
        if gap < 0.1 * has["amps"]
        else ""
    )
    asked = f"{size:,} amps at 480 volts" if n == 1 else f"{n} services of {size:,} amps at 480 volts"
    return f"{close}Ask for {asked}, in place of the {now}."


def fixes(plan: dict, has: dict, answer: dict, mw: float, state: str) -> list[dict]:
    """What would power the rest of the floor, and how far each way gets."""
    own, both = (plan["cases"][c]["share"] for c in ("grid", "both"))
    if own > 0.994:
        return []
    store = plan["battery_mwh"]
    solar, battery = power.fmt_mw(plan["solar_mwp"]), power.fmt_mwh(store)
    gain = both - own
    if gain <= 0.005:
        helps = "don't stretch this service any further."
    else:
        far = "all of it" if both > 0.994 else percent(both)
        helps = (
            f"take the floor from {percent(own)} to {far}, even on a dull day, with no more power from the utility."
            if gain > 0.05
            else f"barely help. The floor goes from {percent(own)} to {far} on a dull day."
        )
        if (plan["solar_peak_mw"] + plan["battery_mw"]) * 1e6 > has["amps"] * has["volts"] * math.sqrt(3):
            helps += " Together they can push more than the switchgear is rated for, so tying them in takes new gear or controls that hold them back."
        helps += " The utility still has to approve the hookup, and the landlord the roof."
    return [
        {
            "what": "Use the roof and a battery",
            "share": both,
            "text": f"{solar} of solar and a {battery} battery {helps}",
            "wait": waits.roof(plan["solar_peak_mw"] + plan["battery_mw"], state),
        },
        {
            "what": "Get a bigger service",
            "share": 1,
            "text": f"{bigger(has, plan['need_mw'])}{leaner(plan)} Can the grid outside bring {power.fmt_mw(mw)}? {power.LEVELS[answer['level']]}. {answer['why']}",
            "wait": waits.wait(way_to(plan, has, answer)),
        },
    ]


def way_to(plan: dict, has: dict, answer: dict) -> str:
    return waits.path(plan["need_mw"], has["volts"], answer["level"])


def leaner(plan: dict) -> str:
    """A roof and a battery can also make the new service a smaller one."""
    lean = plan["lean_amps"]
    n, size = service.order(service.amps_for(plan["need_mw"]))
    return f" With the roof and battery, {lean:,} amps would do." if lean and lean < n * size else ""


def outside_rows(facts: dict, mw: float, supply, way, answer) -> list[dict]:
    rows = [
        row(
            f"Can it bring {power.fmt_mw(mw)}?",
            power.LEVELS[answer["level"]],
            answer["why"],
            facts["grid"]["spare"]["source"]
            if answer["basis"] == "utility"
            else f"{RULE}, from {tag('substations')} and {tag('lines')}",
            flag=answer["level"] == "no",
        )
    ]
    skip = {"Would plug in at", "Closest it could plug in", "Backup source"}
    if supply:
        rows.append(
            row(
                "Closest substation that suits it",
                f"{power.fmt_mi(supply['mi'])} {way}",
                sub_name(supply),
                tag("substations"),
            )
        )
    return rows + [r for r in grid_rows(facts, mw, supply, way, answer["level"]) if r["label"] not in skip]


def inside_rows(r: dict, zoning: dict, flood: dict) -> list[dict]:
    out = [
        row(
            "Footprint",
            f"{r['sqft']:,} square feet",
            "Measured from its outline. Upper floors and mezzanines aren't counted.",
            tag("buildings"),
        ),
        row(
            "Height",
            f"{r['height'] * 3.281:.0f} feet" if r["height"] else "Not mapped",
            "To the roof. Clear height inside is less." if r["height"] else "The blueprint draws an ordinary 32 feet.",
            tag("buildings") if r["height"] else "",
        ),
        row("Marked on the map as", r["use"] or "Not marked", "", tag("buildings") if r["use"] else ""),
    ]
    if zoning["known"]:
        out.append(
            row("Zoning for a factory", zoning["verdict"], zoning["text"], zoning["source"], flag=not zoning["good"])
        )
    if flood["known"]:
        out.append(row("Flood risk", flood["verdict"], flood["text"], tag("flood"), flag=not flood["good"]))
    return out


def questions(has: dict, part: bool, more: bool, mw: float, need: float) -> list[str]:
    """`part` when they'd take only some of the building, `more` when it needs more power than it surely has."""
    ask = []
    if not has["known"]:
        where = "serve this space" if part else "are on the main switchgear"
        ask.append(f"For the landlord: how many amps {where}, and at what volts?")
    ask += [
        "For the landlord: is any of that power promised to another tenant?",
        "For the landlord: what was the highest demand on the last twelve power bills, in kW?",
    ]
    if part:
        ask.insert(1, f"For the landlord: can the lease promise this space about {amps(need)}?")
    if more:
        ask += [
            "For the landlord: may a tenant put solar on the roof and a battery in the yard, and how old is the roof?",
            "For the landlord: who pays for new switchgear, who owns it, and does it have to come out when the lease ends?",
            f"For the utility: can the lines on this street carry {power.fmt_mw(mw)} at this address, and what is the earliest date?",
            "For the utility: who pays for the transformer and the line work, and does the building have to go dark for the switch?",
        ]
    ask.append("For an electrician: is there room for new switchgear, and what is the delivery time on it today?")
    if more:
        ask.append("For an electrician: how much solar and battery can the switchgear take before it needs changes?")
    return ask
