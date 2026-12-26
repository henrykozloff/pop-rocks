"""Everything the panel says about one site for one factory, in plain words. Every line says where it came from."""

from __future__ import annotations

import math
import re
from datetime import date

from poprocks import (
    buildings,
    comps,
    contacts,
    energy,
    letters,
    mix,
    power,
    records,
    scout,
    service,
    shortlist,
    unfit,
    waits,
)
from poprocks.plants import KINDS, MARGIN, acres_needed, ask_mw, sized_by, why as why_mw
from poprocks.sources import SOURCES, served_by, tag

RULE = "Pop Rocks rule of thumb"
THIRSTY = {
    "chips": "Chip plants can use millions of gallons a day",
    "food": "Food plants use a lot of water",
    "cells": "Cooling a battery plant takes a lot of water",
}
# Two states let a big new customer choose between utilities: the MW it starts at, and what to ask then. From Georgia's
# Public Service Commission and South Dakota's law 49-34A-56
CHOOSE = {
    "GA": (0.9, "Georgia lets a new customer of 900 kW or more pick its utility once. What would you offer us?"),
    "SD": (
        2,
        "Outside city limits, South Dakota lets a new customer of 2 MW or more ask for another utility. What would you offer us?",
    ),
}


# Names that go with a building full of robots, whose service was built for them
ROBOTS_IN = re.compile(r"amazon|fulfillment", re.I)


def row(label, value, detail="", source="", flag=False, url="") -> dict:
    return {"label": label, "value": value, "detail": detail, "source": source, "flag": flag, "url": url}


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
        "call": call(facts, supply, plant),
        "gaps": gaps(kind, zoning, flood),
        "energy": energy.plan(kind, sqft, sun, air, util["cents"], mw),
        "mix": mix.at(facts["lon"], facts["lat"]),
        **drawing,
        "sources": [
            SOURCES[k]
            for k in (
                "substations",
                "lines",
                "plants",
                "mix",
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
        ]
        + [served_by(util)],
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
                "Not in our data",
                "Only Southern California Edison and Con Edison share it in a form the app can use. Ask the utility here, which may have a map of its own.",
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
        return f"{whose}. That is far from the state's {util['state_cents']:.1f}¢, so ask for the real rate."
    return whose


def land_rows(site: dict, sqft: int, land: dict, zoning: dict, flood: dict, crosses: list[str]) -> list[dict]:
    need, out = acres_needed(sqft), []
    if site.get("acres"):
        short, biggest = site["acres"] < scout.ENOUGH * need, site["acres"] >= scout.BIGGEST_SQUARE
        past = " No land past that was measured, so check how far it goes." if short and biggest else ""
        out.append(
            row(
                "Open land in one piece",
                f"{'At least ' if biggest else 'About '}{site['acres']:.0f} acres",
                f"This plant wants about {need:.0f}.{past} It was {site['cover']} in 2021, and no large building has been mapped on it since.",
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
    where = labor["where"]
    pay = (
        f"In {where} they pay ${labor['wage']:,.0f} a week, against ${labor['us_wage']:,.0f} nationally."
        if labor["wage"]
        else f"BLS doesn't publish what they pay in {where}."
    )
    out = [
        row(
            "Factory jobs within a drive",
            f"{labor['near']:,}",
            f"Counties within about 40 miles. {pay}",
            tag("labor"),
            flag=labor["near"] < 5000,
        ),
        row("Closest big city", power.fmt_mi(city["mi"]), city["name"], tag("cities")),
        row("Freeway", power.fmt_mi(hw["mi"]), hw["name"] or "Interstate or freeway", tag("highways")),
        row("Freight rail", power.fmt_mi(rl["mi"]), rl["owner"] or "", tag("rail")),
    ]
    if gas:
        out.append(row("Gas pipeline", power.fmt_mi(gas["mi"]), gas["operator"] or "", tag("gas")))
    return out


def to_call(
    util: dict, state: str, desk: str, ask: list[dict], sent: dict[str, str], owner: dict | None = None
) -> dict:
    """The utility, how sure that is and who says so, how to reach it, who owns the building, and what to ask everyone
    who can answer, with a letter for the ones who get one."""
    others = [{"name": name, "contact": contacts.of(name, state)} for name in util["others"]]
    return {
        "utility": util["name"],
        "sure": util["sure"],
        "map": bool(util["map"]),
        "contact": contacts.of(util["name"], state),
        "others": others,
        "desk": desk,
        "owner": owner,
        "ask": [{**a, "letter": sent.get(a["who"], "")} for a in ask],
    }


def call(facts: dict, supply: dict | None, plant: dict) -> dict:
    """Who to ring next, and what to ask so the answer is useful."""
    mw = plant["mw"]
    where = "the closest substation"
    if supply and (supply.get("tap") or (supply["kv"] and (supply["est"] or not supply["name"]))):
        kind = "line" if supply.get("tap") else "substation"
        where = f"the {supply['kv']:.0f} kV {kind} {power.fmt_mi(supply['mi'])} away"
    elif supply and supply["name"]:
        where = f"the {re.sub(r' substation$', '', supply['name'], flags=re.I)} substation"
    ask = [
        f"Does {where} have room for {power.fmt_mw(mw)} of new load, and what is the earliest date it could flow?",
        "How much new load is ahead of us, and what does the study cost and how long does it take?",
        "What voltage would you serve us at, and who pays for the line and the transformer?",
        "If a battery on site covers your busiest hours, could the plant connect sooner?",
    ]
    if facts["state"] in CHOOSE and mw >= CHOOSE[facts["state"]][0]:
        ask.append(CHOOSE[facts["state"]][1])
    desk = "economic development or large load desk"
    where = f"{facts['place']}, {facts['state']}" if not facts["place"].endswith(facts["state"]) else facts["place"]
    letter = letters.to_utility(f"{where} ({spot(facts)})", plant, power.fmt_mw(plant["mw"]), "", ask, None)
    return to_call(facts["utility"], facts["state"], desk, [{"who": "utility", "ask": ask}], {"utility": letter})


def spot(at: dict) -> str:
    return f"{at['lat']:.5f}, {at['lon']:.5f}"


def gaps(kind: str, zoning: dict, flood: dict) -> list[dict]:
    out = [
        {
            "what": "Who owns it",
            "text": "Pop Rocks knows the owners of big buildings, but not of open land, and nothing here says if it is for sale. The county assessor's map shows the parcel and its owner.",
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
MAKERS = "Pop Rocks' own guess, from what the listings of real factories say"
SCALED = "Pop Rocks' own guess, scaled down from what Hines says bigger warehouses were built with"


def percent(share: float) -> str:
    return "All" if share >= service.ALL else "None" if share < 0.01 else f"{100 * share:.0f}%"


def of_it(share: float) -> str:
    """The same inside a sentence: "take the floor from none of it to 24%"."""
    return {"All": "all of it", "None": "none of it"}.get(says := percent(share), says)


def an(size: str) -> str:
    """An 800 kWh battery and an 11 MWh one, but a 1.1 MWh one."""
    return f"{'an' if re.match(r'8|1[18](?![0-9,.])', size) else 'a'} {size}"


def count_amps(a: float) -> str:
    return f"{a:,.0f} amp{'' if round(a) == 1 else 's'}"


def about(a: float, has: float = 0) -> int:
    """The amps the way people say them, but never on the other side of the ones there are."""
    steps = (100 if a >= 1000 else 10 if a >= 100 else 1, 10, 1)
    sets = lambda x: math.ceil(x / service.SIZES[-1])  # 4,007 amps take two services, so they aren't "about 4,000"
    fits = lambda r: r > 0 and (r > has) == (a > has) and sets(r) == sets(a)
    return next((r for s in steps if fits(r := round(a / s) * s)), math.ceil(a))


def amps(a: float, has: float = 0) -> str:
    return count_amps(about(a, has))


def takes(plan: dict, volts: float) -> float:
    """The amps of the service the whole floor needs, which is the client's own number when they named one."""
    return plan["wants"].amps * service.VOLTS / volts if plan.get("wants") else service.amps_for(plan["need_mw"], volts)


def needs(plan: dict, volts: float, has: float = 0) -> str:
    """The same in words. What a client asked for stays the way they said it, with the amps of this building's voltage
    behind it when they said it another way."""
    a = takes(plan, volts)
    if not (asked := plan.get("wants")):
        return f"about {amps(a, has)}"
    same = asked.unit == "amps" and asked.volts == volts
    return asked.full if same else f"{asked.full}, which is {count_amps(a)} at {volts:,.0f} volts"


def asks(facts: dict, plan: dict, has: dict, mw: float) -> dict:
    """What the grid outside says about the part of the load the building can't bring itself."""
    if plan["cases"]["grid"]["share"] >= service.ALL:
        why = f"Its own service already covers {'what they ask for' if plan.get('wants') else 'the whole floor'}."
        return {"level": "yes", "label": "Not needed", "basis": "service", "why": why, "builds": ""}
    told = power.answer(facts["grid"], mw, max(mw, plan["need_mw"]) - plan["cap_mw"])
    return {**told, "label": power.LEVELS[told["level"]]}


# For a building that isn't on the map, so nobody can say what the grid outside is like
UNKNOWN = {"level": "", "builds": ""}


def powered(
    row: dict, facts: dict, plant: dict, has: dict, ifs: list, plan: dict, by: tuple | None = None, placed: bool = True
) -> dict:
    """The numbers every list of buildings shows, and the building's own page starts from. `by` is the month it has to
    be running and the months until then, when someone gave one. `placed` is whether it stands where the map says, and
    not just somewhere in that town."""
    share, sqft, factory = plan["cases"]["grid"]["share"], plant["sqft"], buildings.is_factory(row)
    need = takes(plan, has["volts"])
    supply = power.source(facts["grid"], plant["mw"]) if placed else None
    way = scout.compass(facts["lon"], facts["lat"], supply["lon"], supply["lat"]) if supply else None
    answer = asks(facts, plan, has, plant["mw"]) if placed else UNKNOWN
    utility = facts["utility"]["name"] if placed else None
    ways = waited(plan, has, answer, facts["state"], utility)
    return {
        "name": buildings.title(row),
        "place": ", ".join(p for p in (row["city"], facts["state"]) if p),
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
            **{k: v for k, v in has.items() if k != "record"},
            "ifs": [{"amps": round(i["amps"]), "share": i["share"], "says": percent(i["share"])} for i in ifs],
            "main": has.get("main"),
            "need_amps": round(need) if plan["wants"] else about(need, has["amps"]),
            "amps": stated(has),
            "usual": service.said(has["usual"], has["volts"]) if has.get("main") else round(has["usual"]),
            "usual_by": has["usual_by"],
            "paper": paper(has["record"], has["volts"]),
            "short_amps": round(max(0.0, need - has["amps"])) if share < service.ALL else 0,
            "cap_mw": round(plan["cap_mw"], 3),
            "share": share,
            "helped": plan["cases"]["both"]["share"],
            "says": percent(share),
            "source": rests_on(has, row),
            "note": to_type(has, factory),
            "plant": factory,
        },
        "outside": {
            "level": answer["level"],
            "label": answer["label"],
            "why": answer["why"],
            "wait": ways["service"]["says"] if share < service.ALL else "",
        }
        if placed
        else None,
        "day": by and on_the_day(by, plan, has, answer, ways),
        "supply": supply and {**supply, "way": way, "text": sub_name(supply)},
        "utility": utility,
    }


def building(
    row: dict,
    facts: dict,
    plant: dict,
    has: dict,
    ifs: list,
    plan: dict,
    others: list,
    on_file: dict,
    zoning: dict,
    flood: dict,
    drawing: dict,
    by: tuple | None = None,
    owner: dict | None = None,
    suite: str = "",
):
    """How much automation one real building can power, and what would power the rest. `has` is its electrical service:
    what someone typed in, what a city permit or its own meter says, or what a building its size usually gets.
    `on_file` is everything on record about its electricity."""
    told = powered(row, facts, plant, has, ifs, plan, by)
    kind, sqft, mw = plant["kind"], plant["sqft"], plant["mw"]
    util, volts, supply = facts["utility"], has["volts"], told["supply"]
    share, factory = told["service"]["share"], told["service"]["plant"]
    need = needs(plan, volts, has["amps"])
    answer = asks(facts, plan, has, mw)
    part = sqft < row["sqft"]
    known, main = usually(has, row, volts, mixed(plan, volts)), has.get("main")
    sure = firm(has)
    one, told_by = KINDS[kind]["one"], recorded(on_file, row, kind)
    floor = f"all {sqft:,} square feet" if part else "the whole floor"
    at_volts = f" at {volts:,.0f} volts" if has["known"] or volts == service.VOLTS else ""
    if plan["wants"]:
        why = f"{known} Your client asks for {need}."
        if share >= service.ALL and has["amps"] < takes(plan, volts) - 0.5:
            why += " That is a few amps short, and close enough to count as all of it."
    else:
        why = f"{known} {one[0].upper()}{one[1:]} on {floor} needs a service of {need}{at_volts}."
    tight = share >= service.ALL and snug(plan, has)
    if plan["starved"]:
        why = f"{known} That looks too small even for the lights and forklifts of {floor}, so check the number or look for a second service."
    elif tight:
        why += " It only just fits" + (
            ", with little left for a heat wave." if sure else ", so get the real number before counting on it."
        )
    elif main and main["share"] > share + 0.005:
        rest = "all of it" if main["share"] >= service.ALL else percent(main["share"])
        why += f" With what the rest of the building likely leaves unused it could run {rest}, so ask how many amps the lease can promise."
    elif 0.005 < share < service.ALL:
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
            "note": to_type(has, factory, next((words for k, words in SILENT.items() if on_file[k]), "")),
            "like": comps.like(row["sqft"], factory, but=records.spot(row["lon"], row["lat"]))
            if has["by"] in ("size", "typed", "share")
            else [],
            "tested": comps.tested(factory),
            "grown": plan["big_mw"] and grown(plan["need_mw"], volts),
        },
        "answer": {
            "level": "yes" if share >= service.ALL else "maybe" if share >= 0.3 else "no",
            "label": percent(share),
            "why": why,
            "basis": "rule",
            "reach_mw": 0,
            "source": "",
        },
        "score": round(100 * share),
        "parts": [],
        "closest": None,
        "fixes": fixes(plan, has, answer, mw, facts, on_file["solar"]),
        "others": sorted(others, key=lambda o: o["amps"]),
        "record": {"title": "On record for this building", "rows": told_by} if told_by else None,
        "groups": [
            {"title": "The grid outside", "rows": outside_rows(facts, mw, supply, supply and supply["way"], answer)},
            {"title": "The building", "rows": inside_rows(row, zoning, flood)},
            {"title": "People and freight", "rows": other_rows(facts)},
        ],
        "why_mw": "The size comes from the service your client asks for. The split between systems is still the estimate for this kind of plant."
        if plan["wants"]
        else why_mw(kind),
        "call": ring(facts, has, for_letter(row, facts, plant, has, plan, owner, suite), by),
        "gaps": [
            {
                "what": "The service it has",
                "text": NAMEPLATE.get(has["by"], NAMEPLATE[""]),
            },
            {
                "what": "The local wires",
                "text": "The street lines and transformers that feed it aren't mapped here. Only the utility knows what they have left.",
            },
            {
                "what": "The floor and the roof",
                "text": "Clear height, slab strength and what the roof can carry aren't on any national map. A site visit settles all of them.",
            },
            {"what": "Who rents it", "text": "Pop Rocks doesn't track tenants or what is for lease."},
            *([] if zoning["known"] else [{"what": "Zoning", "text": zoning["text"]}]),
            *([] if flood["known"] else [{"what": "Flood risk", "text": flood["text"]}]),
        ],
        "energy": {k: v for k, v in plan.items() if k != "wants"},
        "mix": mix.at(facts["lon"], facts["lat"]),
        **drawing,
        "sources": [
            SOURCES[k]
            for k in (
                "buildings",
                "addresses",
                *(("service",) if has["by"] == "size" else ()),
                *sized_by(kind),
                "substations",
                "lines",
                "plants",
                "mix",
                "price",
                "sun",
                "clock",
                "highways",
                "rail",
                "labor",
            )
        ]
        + [served_by(util)]
        + ([mapped(owner["source"])] if owner else [])
        + filed(on_file),
    }


def mapped(source: dict) -> dict:
    """The parcel map an owner comes from, as a source."""
    return {"short": "Owner", "as_of": source["as_of"], "name": source["name"], "url": source["page"]}


def stands(row: dict, state: str) -> str:
    """Where it is, to go after the word building: "at 12 Elm Street, Dayton, OH 45402" or "on Elm Street, Dayton, OH".
    Nobody finds it by its street or its name alone, so those come with the spot on the map."""
    town = ", ".join(p for p in (row["city"], " ".join(p for p in (state, row["zip"]) if p)) if p)
    if row["address"]:
        return f"at {buildings.title(row)}, {town}" + ("" if row["number"] else f" ({spot(row)})")
    if row["name"]:
        return f"known as {buildings.name_of(row)}, {town} ({spot(row)})"
    near = f"{'' if ' miles ' in row['street'] else 'on '}{row['street']}, " if row["street"] else "in "
    return f"{near}{town} ({spot(row)})"


def its_power(has: dict) -> str:
    """What to tell the utility about the service. It feeds the whole building, whatever part of it a client takes."""
    main, by = has.get("main"), has["by"]
    told = lambda amps, volts=has["volts"]: f"{count_amps(amps)} at {volts:,.0f} volts"
    if has["known"]:
        return f"{'That space' if main else 'It'} has {told(has['amps'])}."
    whole, record = told(main["amps"] if main else has["amps"]), has["record"]
    # They can look these up, so each one stays in its own numbers
    if main and main["known"]:
        now = f"The building has {whole}."
    elif by == "noted":
        now = f"As far as I know the building has {told(record['amps'], record['volts'])}."
    elif by == "permit":
        now = f"The building has {approved(record)} by its city permit{'' if record['volts'] else ', which gives no volts'}."
    elif by == "part":
        now = f"A city permit names {approved(record)}{'' if record['volts'] else ' and no volts'}, and it may be for only a part of the building."
    elif by == "listing":
        silent = "volts not given" in record["words"]
        now = f"The building has {count_amps(record['amps']) if silent else told(record['amps'], service.VOLTS)} by its listing{', which gives no volts' if silent else ''}."
    elif by in ("contract", "least"):
        now = f"{dealt(record)}."
    elif by == "meter":
        now = f"Its meter records point to a service of about {whole}."
    else:
        now = f"I don't know its service yet. Buildings like it usually have about {whole}."
    return f"{now} My client would take a part of the building." if main else now


def wants_more(plan: dict, has: dict) -> bool:
    """Whether the floor needs more power than the building surely has."""
    return plan["cases"]["grid"]["share"] < service.ALL or snug(plan, has)


def for_letter(
    row: dict, facts: dict, plant: dict, has: dict, plan: dict, owner: dict | None, suite: str = "", need: int = 0
) -> dict:
    """What a letter to the owner says of a building, for a client who wants `need` square feet of it, when they said."""
    part, more = plant["sqft"] < row["sqft"], wants_more(plan, has)
    asks = questions(has, part, more, plant["mw"], needs(plan, has["volts"]))
    return {
        "id": row["id"],
        "owner": owner,
        "place": stands(row, facts["state"]),
        "name": buildings.name_of(row),
        "spot": spot(row),
        "sqft": row["sqft"],
        "suite": suite or "",
        "floor": need or (plant["sqft"] if part else None),
        "plant": plant,
        "asks": asks,
        "ask": next(a["ask"] for a in asks if a["who"] == "landlord"),
        "wants": plan["wants"] and plan["wants"].full,
        "amps": round(about(takes(plan, has["volts"]), has["amps"])),
        "volts": has["volts"],
        "part": part,
        "more": more,
        "known": has["known"] or has["by"] == "noted",
    }


def ring(facts: dict, has: dict, told: dict, by: tuple | None) -> dict:
    """Everyone to call about a building, with a letter for its owner and one for the utility. `told` is what the letter
    to the owner says."""
    where, plant, day = letters.alone(told["place"]), told["plant"], by and by[0]
    if told["suite"]:
        where = f"{told['suite']}, {where}"
    draws, wants = power.fmt_mw(plant["mw"]), told["wants"]
    if not wants:
        draws += f", which takes about {count_amps(told['amps'])} at {told['volts']:,.0f} volts"
    elif wants.endswith(("MW", "kW")):  # that is what it draws, and a service of so many amps or kVA carries it
        draws = f"{wants}, which is what they asked for"
    else:
        draws += f". They asked for a service of {wants}"
    asks = next(a["ask"] for a in told["asks"] if a["who"] == "utility")
    sent = {
        "landlord": letters.to_owner(told, day),
        "utility": letters.to_utility(
            where.replace("A building", "a building", 1), plant, draws, its_power(has), asks, day
        ),
    }
    return to_call(facts["utility"], facts["state"], "new service or load desk", told["asks"], sent, told["owner"])


# What is still missing about its service, by where the amps come from
NAMEPLATE = {
    "noted": "Its amps were noted by hand. The main breaker or the switchgear nameplate says what is there today.",
    "permit": "A permit says what the city approved, and service can change after it. The main breaker or the switchgear nameplate says what is there today.",
    "listing": "A listing says what the broker was told. The main breaker or the switchgear nameplate says what is there today.",
    "contract": "A contract says how much power the utility keeps ready. The main breaker or the switchgear nameplate says what the building can take.",
    "": "No public map lists a building's amps. The main breaker or the switchgear nameplate says it, and so does the landlord's electrician.",
}


def rests_on(has: dict, row: dict) -> str:
    """Where the amps come from, in a few words."""
    if has["by"] == "typed":
        return ""
    if has["by"] == "share":
        return "An even share of the building's own amps"
    if has["by"] == "noted":
        return f"Noted by hand on {on_day(has['record']['day'])}"
    if has["by"] == "permit":
        return f"{has['record']['city']} permit {has['record']['number']}"
    if has["by"] == "part":
        return f"{has['record']['city']} permit {has['record']['number']}, which may be for only a part of it"
    if has["by"] == "listing":
        return "Its own listing"
    if has["by"] in ("contract", "least"):
        return f"{promised(has['record'])}{'' if has['by'] == 'contract' else ', the least it likely has'}"
    if has["by"] == "meter":
        return f"What its meter showed in {has['record']['year']}, reported to {has['record']['to']['name']}"
    return MAKERS if buildings.is_factory(row) else HOSTS if row["sqft"] >= 200_000 else SCALED


def to_type(has: dict, factory: bool, silent: str = "") -> str:
    """What to do about the amps box, right under it. `silent` names a record that leaves the building's amps out."""
    if has["by"] == "typed":
        return ""
    if has["by"] == "share":
        return "The lease decides how many amps this space really gets."
    if has["by"] == "noted":
        return "Every search starts from these amps too."
    nameplate = "is on the main switchgear, so type it when you have it"
    if has["by"] == "listing":
        return f"From its own listing. What is there today {nameplate}."
    if has["by"] == "permit":
        return f"From {rests_on(has, {})}. What is there today {nameplate}."
    if has["by"] == "contract":
        return f"From its {has['record']['year']} contract with the utility. What is there today {nameplate}."
    if has["by"] == "least":
        return f"The least it likely has, going by {promised(has['record'])}. The real number {nameplate}."
    if has["by"] == "part":
        return f"The least it has if {has['record']['city']} permit {has['record']['number']} was built. The real number {nameplate}."
    if has["by"] == "meter":
        return f"About what its meter points to. The real number {nameplate}."
    if silent:
        return f"{silent} say what the whole building has. The real number {nameplate}."
    if factory:
        return f"Factories vary a lot. We found no public record of the real number, but it {nameplate}."
    return f"We found no public record of this one. The real number {nameplate}."


def paper(record: dict | None, volts: float) -> str:
    """What a record says in its own numbers when those aren't the amps on the page, to go right after its name: "for
    4,000 amps at 208 volts". Anyone who looks it up finds that and not what it comes to at another voltage."""
    if not record:
        return ""
    by, at_usual = record["by"], volts == service.VOLTS
    if by == "noted":
        return "" if record["volts"] == volts else f" of {count_amps(record['amps'])} at {record['volts']:,.0f} volts"
    if by in ("permit", "part"):
        if not record["volts"]:
            same = by == "permit" and record["count"] == 1 and at_usual
            return " that gives no volts" if same else f" for {approved(record)}, with no volts given"
        return "" if record["volts"] == volts and record["count"] == 1 else f" for {approved(record)}"
    if by in ("contract", "least"):
        return f" for {record['power']:,} {record['unit']}"
    if by == "listing":
        silent = "volts not given" in record["words"]
        if at_usual:
            return " that gives no volts" if silent else ""
        return f" for {count_amps(record['amps'])}{', with no volts given' if silent else f' at {service.VOLTS} volts'}"
    return ""


def mixed(plan: dict, volts: float) -> bool:
    """Whether two voltages are in play, so that every number of amps has to name its own."""
    asked = plan.get("wants")
    return volts != service.VOLTS or bool(asked) and (asked.unit != "amps" or asked.volts != volts)


def usually(has: dict, row: dict, volts: float, named: bool = False) -> str:
    """What is known, or guessed, about the service of a building and of the part someone would take. The volts are only
    `named` when it takes them to tell these amps from others on the page."""
    main, plant = has.get("main"), buildings.is_factory(row)
    # Its own service is many times that, and nobody publishes it
    ordinary = ""
    if unfit.is_data_center(row):
        ordinary = (
            " That is for an ordinary building, and this looks like a data center, so the guess doesn't apply here."
        )
    elif ROBOTS_IN.search(row["name"] or ""):
        ordinary = " That is for an ordinary building. If robots already run through this one, it has far more."
    amps_ = (lambda a: f"{count_amps(a)} at {volts:,.0f} volts") if named else count_amps
    whole = main["amps"] if main else has["amps"]
    if has["known"]:
        return f"{'Your space' if main else 'It'} has {count_amps(has['amps'])} at {volts:,.0f} volts."
    if main and main["known"]:
        told = f"The building has {amps_(whole)}"
    elif has["by"] == "noted":
        told = on_note(has["record"], whole, volts)
    elif has["by"] == "permit":
        told = on_permit(has["record"], whole, volts)
    elif has["by"] == "part":
        told = on_part(has["record"], whole, volts)
    elif has["by"] in ("contract", "least"):
        told = on_contract(has["record"], has["by"], amps_(whole))
    elif has["by"] == "listing":
        told = on_listing(has["record"], whole, volts)
    elif has["by"] == "meter":
        m = has["record"]
        told = f"The {million(m['kwh'])} kWh on record for {m['year']} usually takes a service of about {amps_(whole)}"
    elif volts != service.VOLTS:
        told = f"A building this size would need about {count_amps(whole)} at {volts:,.0f} volts to match the power it usually has"
    elif plant:
        told = f"Pop Rocks guesses a factory this size has about {amps_(whole)}, from what {comps.tested(True)['of']} real ones are listed with"
        if whole > 3 * service.SIZES[-1]:
            told += ". That is counted at 480 volts, and one this big likely gets its power at a higher voltage"
    elif row["sqft"] > 1_000_000:
        told = f"No public rule covers a building over a million square feet, so this guesses about {amps_(whole)}"
    else:
        told = f"Buildings this size usually have about {amps_(whole)}"
    if main:
        told += f". An even share of that for your space is about {amps_(service.said(has['amps']))}"
    return f"{told}.{ordinary if has['by'] == 'size' else ''}"


def on_day(day: str) -> str:
    """ "2026-12-26" the way people write it."""
    d = date.fromisoformat(day)
    return f"{d:%B} {d.day}, {d.year}"


def on_note(said: dict, whole: float, volts: float) -> str:
    """The amps somebody noted for a building, in their own numbers."""
    told = f"This building has {count_amps(said['amps'])} at {said['volts']:,.0f} volts, noted on {on_day(said['day'])}"
    return told if said["volts"] == volts else f"{told}. That is {count_amps(whole)} at {volts:,.0f} volts"


def on_listing(said: dict, whole: float, volts: float) -> str:
    """The amps on a building's listing, or what its megawatts and transformers come to when it names no amps."""
    if f"{said['amps']:,}" in said["words"] or str(said["amps"]) in said["words"]:
        told = f"Its listing says this building has {count_amps(said['amps'])}"
    else:
        told = f"What its listing says about power comes to about {count_amps(round(said['amps'], -2))}"
    if silent := "volts not given" in said["words"]:
        told += ". It leaves out the volts, so this takes the usual 480"
    if volts != service.VOLTS:
        told += f"{'' if silent else f' at {service.VOLTS} volts'}. That is {count_amps(whole)} at {volts:,.0f} volts"
    return told


def promised(deal: dict) -> str:
    """A power contract in a few words."""
    if deal["is"] == "share":
        return "the power New York State set aside for it"
    return f"its {deal['year']} contract with the utility"


def dealt(deal: dict) -> str:
    """How much power it is for, in its own numbers."""
    who = promised(deal)
    return f"{who[0].upper()}{who[1:]} {'comes to' if deal['is'] == 'share' else 'is for'} {deal['power']:,} {deal['unit']}"


def on_contract(deal: dict, by: str, whole: str) -> str:
    """What someone promised to bring here, and the service that takes, which is the `whole` in words."""
    told = f"{dealt(deal)}. That {'takes about' if records.rough(deal) else 'is'} {whole}"
    return told if by == "contract" else f"{told}, so it likely has that many or more"


def on_permit(p: dict, whole: float, volts: float) -> str:
    """What the city approved, in its own amps and volts, and what that comes to at the volts on the page."""
    when = f"A {p['year']} {p['city']}" if p["year"] else f"{'An' if p['city'][0] in 'AEIO' else 'A'} {p['city']}"
    told = f"{when} permit gives this building {approved(p)}"
    if not p["volts"]:
        told += ". It leaves out the volts, so this takes the usual 480"
    if (p["volts"] or service.VOLTS) != volts or p["count"] > 1:
        told += f". That is {count_amps(whole)} at {volts:,.0f} volts"
    return told


def on_part(p: dict, whole: float, volts: float) -> str:
    """A permit that may be for a wing or a tenant, which is the least the building has."""
    when = f"A {p['year']} city permit" if p["year"] else "A city permit"
    told = f"{when} was for {approved(p)}, maybe for only a part of the building"
    if not p["volts"]:
        told += f". It leaves out the volts, and even at {records.LOWEST}, the lowest they could be, that is {count_amps(whole)} at {volts:,.0f} volts"
    elif p["volts"] != volts or p["count"] > 1:
        told += f". That is {count_amps(whole)} at {volts:,.0f} volts"
    return f"{told}, so it likely has that many or more"


def approved(p: dict) -> str:
    """The service on a permit, as the city wrote it down."""
    each = f"{p['count']} services of {count_amps(p['amps'])}" if p["count"] > 1 else count_amps(p["amps"])
    return f"{each} at {p['volts']:,} volts" if p["volts"] else each


def million(kwh: float) -> str:
    return f"{kwh / 1e6:,.{0 if kwh >= 2e7 else 1}f} million" if kwh >= 1e6 else f"{kwh:,.0f}"


COVERS = {
    "building": "It is for the whole building.",
    "part": "It is for one part of the building.",
    "": "It doesn't say how much of the building this feeds.",
}


# What is on record but says nothing of how big the service is
SILENT = {
    "permits": "The permits further down don't",
    "contract": "The power deal further down doesn't",
    "meter": "Its meter doesn't",
    "solar": "The solar record further down doesn't",
}
# What a power contract promises
PROMISES = {
    "all": "The most the utility agreed to keep ready here for {who}.",
    "least": "What the utility agreed to keep ready here for {who}. More may come on top of it, like power it can cut off when the grid is short.",
    "share": "Set aside for {who} by the New York Power Authority at a low price. It is only a part of what a plant like this draws, and the state says not every one is in use yet.",
}
# Whose power the solar on a roof is
FEEDS = {
    "building": "It is wired behind this building's own meter, so it already covers part of what goes on inside.",
    "neighbors": "It is community solar, which sells to homes and shops nearby and not to this building.",
    "": "The survey, drawn from photos taken from the air, doesn't say if it feeds this building or sells to the grid.",
}


NOTED = {"": "", "listing": "From its listing or flyer", "list": "From a list of buildings"}


def noted_row(mine: dict) -> dict:
    """The amps somebody wrote down for this building."""
    return row(
        "Noted by hand",
        f"{count_amps(mine['amps'])} at {mine['volts']:,.0f} volts",
        NOTED[mine["source"]],
        f"Noted on {on_day(mine['day'])}",
    )


def recorded(on_file: dict, r: dict, kind: str) -> list[dict]:
    """What is on record about this one building's electricity: city permits, its own listing, its own meter and the
    solar on its roof."""
    listing, meter, solar, deal = (on_file[k] for k in ("listing", "meter", "solar", "contract"))
    rows = [noted_row(on_file["noted"])] if on_file["noted"] else []
    rows += [
        row(
            f"Permit {p['number']}",
            approved(p),
            f"“{p['words'].strip()}” {COVERS[p['covers']]}",
            f"{p['city']}, {p['year'] or 'undated'}",
            url=p["url"],
        )
        for p in on_file["permits"][:3]
    ]
    if deal:
        rows.append(
            row(
                "Power from New York State" if deal["is"] == "share" else f"Power contract, {deal['year']}",
                f"{deal['power']:,} {deal['unit']}",
                PROMISES[deal["is"]].format(who=deal["who"])
                + ("" if deal["here"] else " That is too much for this roof alone, so it is for the whole site."),
                deal["to"]["name"],
                url=deal["url"],
            )
        )
    if listing:
        at_480 = f"{count_amps(listing['amps'])} at {service.VOLTS} volts"
        rows.append(
            row(
                "What its listing says",
                at_480,
                f"“{re.sub(r' [(]volts not given.*?[)]', '', listing['words']).strip()}”",
                listing["list"] or "The broker's page",
                url=listing["url"],
            )
        )
    if meter:
        mean, foot = meter["kwh"] / records.HOURS, meter["kwh"] / meter["sqft"]
        plant = ask_mw(kind, meter["sqft"]) / MARGIN / KINDS[kind]["swing"] * 1000
        more = f" The report counts {meter['sqft']:,} square feet, so it takes in more than this outline."
        rows.append(
            row(
                f"What its meter counted in {meter['year']}",
                f"{million(meter['kwh'])} kWh",
                f"That is about {mean:,.0f} kW around the clock, or {foot:,.{int(foot < 10)}f} kWh a square foot. "
                f"{KINDS[kind]['one'].capitalize()} on that much floor would average about {plant:,.0f} kW."
                + (more if meter["sqft"] > 1.1 * r["sqft"] else ""),
                meter["to"].get("said") or f"Reported by the owner to {meter['to']['name']}",
                url=meter["to"]["url"],
            )
        )
    if solar:
        rows.append(
            row(
                "Solar already on its roof",
                power.fmt_mw(solar["kw"] / 1000),
                f"{f'Up there since {solar["year"]}. ' if solar['year'] else ''}{FEEDS[solar['feeds']]}",
                solar["to"]["name"],
                url=solar["to"]["url"],
            )
        )
    return rows


def filed(on_file: dict) -> list[dict]:
    """The same records as sources, each city once."""
    listing, meter, solar, deal = (on_file[k] for k in ("listing", "meter", "solar", "contract"))
    cities = {
        p["city"]: {
            "short": f"{p['city']} permits",
            "as_of": "Dec 2026",
            "name": f"{p['city']} building and electrical permits",
            "url": p["url"],
        }
        for p in on_file["permits"]
    }
    said = [*cities.values()]
    if listing:
        name = listing["list"] or "The broker's page for this building"
        said.append({"short": "Its listing", "as_of": "2026", "name": name, "url": listing["url"]})
    if deal:
        said.append({k: deal["to"][k] for k in ("short", "as_of", "name")} | {"url": deal["url"]})
    if solar:
        said.append({k: solar["to"][k] for k in ("short", "as_of", "name", "url")})
    if not meter:
        return said
    to, name = meter["to"], meter["to"]["name"].removeprefix("the ")
    return [
        *said,
        {
            "short": name,
            "as_of": str(meter["year"]),
            "name": to.get("said") or f"{name}, yearly energy reports from owners of large buildings",
            "url": to["url"],
        },
    ]


def grown(mw: float, volts: float) -> str:
    """The name of that service, short enough for a switch. It says its volts when they aren't today's."""
    if volts > 600:
        return f"{service.raised(mw, volts):,} amps"
    n, size = service.order(service.amps_for(mw))
    if n > service.MANY:
        return "its own feed"
    name = f"{size:,} amps" if n == 1 else f"{n} services of {size:,} amps"
    return name if volts == service.VOLTS else f"{name} at {service.VOLTS} volts"


def holds(has: dict) -> str:
    """How sure the amps are, as a verb. A tenant's even share of a real number is still a guess."""
    if has["known"]:
        return "has"
    if has.get("main"):
        return "likely has"
    if has["by"] == "noted" and has["record"]["volts"] == has["volts"]:
        return "has"
    return {
        "noted": "has by a note",
        "permit": "has by its permit",
        "listing": "has by its listing",
        "contract": "has by its contract",
    }.get(has["by"], "likely has")


def stated(has: dict) -> float:
    """The amps to print: round for an even share of a building's, and as they are for anything else."""
    if has["known"]:
        return has["amps"]
    return service.said(has["amps"], has["volts"]) if has.get("main") else round(has["amps"])


def bigger(has: dict, plan: dict) -> str:
    """The service to ask for, in the sizes it is sold in. New ones this big come at 480 volts, or higher still."""
    mw, named = plan["need_mw"], plan.get("wants")
    n = service.order(service.amps_for(mw))[0]
    quoted = paper(has["record"], has["volts"]) if firm(has) and not has["known"] and not has.get("main") else ""
    now = f"{stated(has):,.0f} amps at {has['volts']:,.0f} volts it {holds(has)}{quoted}"
    if has["volts"] > 600:
        return f"Ask the utility to raise the {now} to about {service.raised(mw, has['volts']):,}. The transformers after it may need to grow too."
    if n > service.MANY:
        return f"A load this big usually gets its own feed at a higher voltage, with its own transformers. That is instead of the {now}."
    gap = service.amps_for(mw, has["volts"]) - has["amps"]
    short = f"{'a few' if gap < 10 else f'about {service.said(gap):,}'} amps short{' of what they ask for' if named else ''}"
    what = "It" if named else "That space" if plan.get("part") else "The whole floor"
    close = (
        f"{what} is only {short}, so ask what trimming the plan would save first. " if gap < 0.1 * has["amps"] else ""
    )
    low = named and named.volts < service.VOLTS
    down = f" A transformer inside brings that down to the {named.volts:,.0f} volts they use." if low else ""
    return f"{close}Ask for {grown(mw, service.VOLTS)} at 480 volts, in place of the {now}.{down}"


FIRM = ("noted", "permit", "listing", "contract")  # the records that name a service


def firm(has: dict) -> bool:
    """Whether the amps are somebody's own number, and not a guess."""
    return has["known"] or has["by"] in FIRM


def snug(plan: dict, has: dict) -> bool:
    """Whether a floor that runs only just fits its service. A guess needs more room to spare than a real number, and a
    client who names a service has left themselves room already."""
    if plan.get("wants") and firm(has):
        return False
    return plan["need_mw"] > (shortlist.SURE if firm(has) else shortlist.SNUG) * shortlist.HAIR * plan["cap_mw"]


def waited(plan: dict, has: dict, answer: dict, state: str, utility: str | None) -> dict:
    """How long others have waited for each way to more power, where that way brings any."""
    own, both = (plan["cases"][c]["share"] for c in ("grid", "both"))
    roof = both - own > 0.005 and waits.roof(plan["solar_mwp"], state)
    return {"roof": roof or None, "service": waits.wait(way_to(plan, has, answer), utility)}


# The ways to more power inside a sentence, the soonest first when two get as far
WAYS = {
    "lease": "more of the building's power in the lease",
    "roof": "the roof and a battery",
    "service": "a bigger service",
}


def on_the_day(by: tuple[str, float], plan: dict, has: dict, answer: dict, ways: dict) -> dict:
    """What runs in the month a client has to open: on the service that is there, and on whatever others got done in that
    much time. `share` is what to count on, and `maybe` is how far it gets if what could go either way is done too, which
    `needs` names. `ask` says when the utility has to hear about it."""
    own, both = (plan["cases"][c]["share"] for c in ("grid", "both"))
    day, months = by
    when, sure = waits.spell(day), firm(has)
    out = {"by": day, "months": months, "own": own}
    if own >= service.ALL:
        has_it = f"It {'has' if sure else 'likely has'} the power already"
        waits_on = f"{when} doesn't wait on the utility"
        if snug(plan, has):
            says = f"{has_it}, but only just, so " + (
                waits_on if sure else f"get the real amps before promising {when}"
            )
        else:
            says = f"{has_it}, so {waits_on}"
        return {**out, "share": own, "maybe": own, "ways": {}, "needs": "", "says": f"{says}.", "ask": ""}
    main, reach = has.get("main"), {"roof": both, "service": 1.0}
    will = {
        "roof": waits.in_time(ways["roof"], months),
        "service": waits.in_time(ways["service"], months, answer["level"] == "yes"),
    }
    if main and main["share"] > own + 0.005:
        will, reach = {"lease": "maybe", **will}, {**reach, "lease": main["share"]}
    will = {k: v for k, v in will.items() if v}

    def best(*ok: str) -> tuple[float, str]:
        """How far the best of them gets, and which one that is."""
        return max([(own, ""), *((reach[k], k) for k in will if will[k] in ok)], key=lambda way: way[0])

    (share, how), (most, hope) = best("yes"), best("yes", "maybe")
    says = (
        f"{'Count on' if sure and not how else 'Likely'} {of_it(share)} in {when}{f' with {WAYS[how]}' if how else ''}"
    )
    needs = hope if most > share + 0.005 else how
    if needs == how and not how:
        says += ", since more power usually takes longer than that"
    elif needs != how:
        says += f", or {of_it(most)} if {'the lease promises more' if needs == 'lease' else f'{WAYS[needs]} {ARE[needs]} done in time'}"
    ask = ""
    if needs and needs != "lease":
        first, likely = ways[needs]["window"]
        last = waits.ask_by(by, likely if needs == how else first)
        if needs == how:
            ask = f"That counts on asking the utility {f'by {last}' if last else 'this month'}."
        elif last:
            ask = f"Ask the utility soon. After {last} it would likely come too late."
        else:
            ask = "Ask the utility this month, or it would likely come too late."
    return {**out, "share": share, "maybe": most, "ways": will, "needs": needs, "says": f"{says}.", "ask": ask}


ARE = {"roof": "are", "service": "is"}


def fixes(plan: dict, has: dict, answer: dict, mw: float, facts: dict, solar: dict | None = None) -> list[dict]:
    """What would power the rest of the floor, and how far each way gets."""
    own, both = (plan["cases"][c]["share"] for c in ("grid", "both"))
    if own >= service.ALL:
        return []
    wait = waited(plan, has, answer, facts["state"], facts["utility"]["name"])
    helps = roofed(plan, has, own, both)
    if solar:
        helps += f" There is already {power.fmt_mw(solar['kw'] / 1000)} of solar up there, so there is less room for more than this counts on."
    ways = [
        {"id": "roof", "what": "Use the roof and a battery", "share": both, "text": helps, "wait": wait["roof"]},
        {
            "id": "service",
            "what": "Get a bigger service",
            "share": 1,
            "text": f"{bigger(has, plan)}{leaner(plan, has)} Can the grid outside bring {power.fmt_mw(mw)}? {answer['label']}. {answer['why']}",
            "wait": wait["service"],
        },
    ]
    return leased(plan, has, own) + ways


def leased(plan: dict, has: dict, own: float) -> list[dict]:
    """A tenant can often get more of the power that is already in the building, and that is the fastest way."""
    main = has.get("main")
    if not main or main["share"] <= own + 0.005:
        return []
    enough = main["share"] >= service.ALL
    ask = needs(plan, has["volts"]) if enough else f"about {amps(main['left'])}"
    if not (enough and plan.get("wants")):  # what a client asked for has its volts already
        ask += f" at {has['volts']:,.0f} volts"
    text = (
        f"The rest of the building likely leaves enough unused to run {of_it(main['share'])}. "
        f"Ask the landlord for a lease that promises this space {ask}"
        f"{'' if enough else ', which is all there is to spare'}."
    )
    what = "Get more of the building's power in the lease"
    return [{"id": "lease", "what": what, "share": main["share"], "text": text, "wait": waits.lease()}]


def roofed(plan: dict, has: dict, own: float, both: float) -> str:
    """What the roof and a battery do for the floor, in words."""
    solar, battery = power.fmt_mw(plan["solar_mwp"]), power.fmt_mwh(plan["battery_mwh"])
    where = "sized to that space" if plan.get("part") else "on a bit under half of the roof"
    start = f"{solar} of solar, {where}, and {an(battery)} battery"
    if both - own <= 0.005:
        return f"{start} don't stretch this service any further."
    went = f"from {of_it(own)} to {of_it(both)}"
    if both >= service.ALL or both - own > 0.05:
        helps = f"take the floor {went}, even on a dull day, with no more power from the utility."
    else:
        helps = f"barely help. The floor goes {went} on a dull day."
    if (plan["solar_peak_mw"] + plan["battery_mw"]) * 1e6 > has["amps"] * has["volts"] * math.sqrt(3):
        helps += " Together they can push more than the switchgear is rated for, so tying them in takes new gear or controls that hold them back."
    return f"{start} {helps} The utility still has to approve the hookup, and the landlord the roof."


def way_to(plan: dict, has: dict, answer: dict) -> str:
    return waits.path(plan["need_mw"], plan["need_mw"] - plan["cap_mw"], has["volts"], answer["builds"])


def leaner(plan: dict, has: dict) -> str:
    """A roof and a battery can also make the new service a smaller one."""
    lean = plan["lean_amps"]
    n, size = service.order(service.amps_for(plan["need_mw"]))
    if not lean or lean >= n * size or has["volts"] > 600:  # a high voltage feed is built to fit, not picked from sizes
        return ""
    return f" With the roof and battery, {lean:,} amps{f' at {service.VOLTS} volts' if mixed(plan, has['volts']) else ''} would do."


def outside_rows(facts: dict, mw: float, supply, way, answer) -> list[dict]:
    covered, level = answer["basis"] == "service", answer["level"]
    by_utility = answer["basis"] == "utility"
    rows = [
        row(
            "More from the utility" if covered else f"Can it bring {power.fmt_mw(mw)}?",
            answer["label"],
            answer["why"],
            facts["grid"]["spare"]["source"]
            if by_utility
            else ""
            if covered
            else f"{RULE}, from {tag('substations')} and {tag('lines')}",
            flag=level == "no",
        )
    ]
    if supply and supply.get("tap"):
        rows.append(
            row("Closest line it could tap", f"{power.fmt_mi(supply['mi'])} {way}", sub_name(supply), tag("lines"))
        )
    elif supply:
        weak = f". Too weak or too far for {power.fmt_mw(mw)}." if level == "no" else ""
        rows.append(
            row(
                "Closest substation" if weak or mw <= 5 else "Closest substation that suits it",
                f"{power.fmt_mi(supply['mi'])} {way}",
                f"{sub_name(supply)}{weak}",
                tag("substations"),
            )
        )
    skip = {"Would plug in at", "Closest it could plug in", "Backup source"}
    return rows + [r for r in grid_rows(facts, mw, supply, way, level) if r["label"] not in skip]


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


def questions(has: dict, part: bool, more: bool, mw: float, need: str) -> list[dict]:
    """What to ask whom, the question that changes the answer most first. `part` when they'd take only some of the
    building, `more` when it needs more power than it surely has, and `need` is the amps that takes, in words."""
    utility, landlord, electrician = [], [], []
    if part:
        landlord.append(
            f"How many amps can the lease promise this space, after what the other tenants have? It needs {need}."
        )
    elif not has["known"] and has["by"] != "noted":  # nobody asks what they wrote down themselves
        still = f" The city's permit says {approved(has['record'])}." if has["by"] == "permit" else ""
        landlord.append(f"How many amps is the main switchgear rated for, and at what volts?{still}")
    if more:
        utility += [
            f"Can the lines on this street carry {power.fmt_mw(mw)} at this address, and what is the earliest date?",
            "Who pays for the transformer and the line work?",
        ]
        landlord.append(
            "May a tenant put in bigger switchgear or solar on the roof, and who owns it when the lease ends?"
        )
        electrician.append("Is there room for new switchgear, and how long is the wait for it today?")
    else:
        utility.append("Can the transformer outside carry the whole service around the clock, or would it need a swap?")
        landlord.append("What was the highest demand on the last twelve power bills, in kW?")
        electrician.append("What does the label on the main switchgear say, and what shape is it in?")
    asked = {"utility": utility, "landlord": landlord, "electrician": electrician}
    return [{"who": who, "ask": ask} for who, ask in asked.items()]
