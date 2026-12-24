"""Everything the panel says about one site for one factory, in plain words.

Every line says where it came from. `made` marks the ones Pop Rocks worked out itself, so nobody
mistakes an estimate for a published number.
"""
from __future__ import annotations

import re

from poprocks import energy, layout, power, scout
from poprocks.plants import KINDS, RUN_FACTOR, acres_needed, why
from poprocks.sources import SOURCES, tag

RULE = "Pop Rocks rule of thumb"


def row(label, value, detail="", source="", made=False, flag=False) -> dict:
    return {"label": label, "value": value, "detail": detail, "source": source, "made": made, "flag": flag}


def cents(c: float) -> str:
    return f"{c:.1f}¢ a kWh"


def money(d: float) -> str:
    return f"${d / 1e6:.1f} million" if d >= 1e6 else f"${d / 1000:,.0f},000"


def sub_name(s: dict) -> str:
    kv = f"{s['kv']:.0f} kV" if s["kv"] > 0 else "voltage not mapped"
    return f"{'Where mapped lines end' if s['est'] else s['name'] or 'Unnamed substation'}, {kv}"


def build(facts: dict, site: dict, kind: str, sqft: int, mw: float, own_mw: bool, sun, air, zoning: dict, flood: dict, land: dict, around: dict) -> dict:
    """`facts` comes from Atlas.facts, `site` is the row poprocks/scout.py scored."""
    grid, util = facts["grid"], facts["utility"]
    scored = scout.score(site, mw, sqft)
    answer = scored["answer"]
    supply = power.supply(grid, mw)
    way = scout.compass(facts["lon"], facts["lat"], supply["lon"], supply["lat"]) if supply else None
    plan = energy.plan(kind, sqft, sun, air, util["cents"] if util else None, mw)
    return {
        "id": site.get("id"), "lon": facts["lon"], "lat": facts["lat"], "name": facts["place"], "county": facts["county"], "state": facts["state"],
        "kind": kind, "kind_name": KINDS[kind]["name"], "sqft": sqft, "mw": mw, "own_mw": own_mw, "acres": site.get("acres"), "needs_acres": round(acres_needed(sqft)),
        "score": scored["score"], "parts": scored["parts"],
        "answer": {**answer, "label": power.LEVELS[answer["level"]], "reach_mw": power.reach(grid),
                   "source": f"{grid['spare']['source']}" if answer["basis"] == "utility" else f"{RULE}, from {tag('substations')} and {tag('lines')}"},
        "supply": supply and {**supply, "mi": round(supply["mi"], 2), "way": way, "text": sub_name(supply)},
        "groups": [
            {"title": "The grid here", "rows": grid_rows(facts, mw, supply, way)},
            {"title": "The land", "rows": land_rows(site, sqft, land, zoning, flood)},
            {"title": "Moving goods and hiring", "rows": other_rows(facts)},
        ],
        "why_mw": f"You set this one yourself. The split between systems still follows {tag('mecs')}." if own_mw else why(kind),
        "run_factor": RUN_FACTOR,
        "call": call(facts, supply, mw, answer),
        "gaps": gaps(site, zoning, flood, grid),
        "energy": plan, "layout": layout.plan(kind, sqft), "around": around,
        "sources": [SOURCES[k] for k in ("substations", "lines", "plants", "price", "mecs", "sun", "land", "height", "use", "highways", "rail", "labor")],
    }


def grid_rows(facts: dict, mw: float, supply: dict | None, way: str | None) -> list[dict]:
    g, util, out = facts["grid"], facts["utility"], []
    near = g["subs"]["any"]
    if supply:
        out.append(row("Would plug in at", f"{power.fmt_mi(supply['mi'])} {way}", sub_name(supply), tag("substations")))
    if near and (not supply or near["name"] != supply["name"] or abs(near["mi"] - supply["mi"]) > 0.05):
        out.append(row("Closest substation", power.fmt_mi(near["mi"]), sub_name(near), tag("substations")))
    spare = g["spare"]
    if spare:
        out.append(row("Spare room on local lines", power.fmt_mw(spare["mw"]), f"Published by {spare['utility']}", spare["source"]))
    else:
        out.append(row("Spare room on local lines", "Not published", "The utility here doesn't put this on a public map, so only it can say.", "", flag=True))
    hv = g["line220"]
    out.append(row("Closest big power line", power.fmt_mi(hv["mi"]) if hv else "Over 60 miles", f"{hv['kv']:.0f} kV" if hv else "220 kV and up", tag("lines")))
    out.append(row("Power plants within 25 miles", power.fmt_mw(g["gen_mw"]), f"{g['gen_n']} running" + (f", with {power.fmt_mw(facts['coming_mw'])} more planned" if facts["coming_mw"] else ""), tag("plants")))
    if util:
        out.append(row("Industrial power price", cents(util["cents"]) if util["cents"] else "Not known", f"{util['name']}'s average" if util["own_price"] else "State average", tag("price")))
    return out


def land_rows(site: dict, sqft: int, land: dict, zoning: dict, flood: dict) -> list[dict]:
    need, out = acres_needed(sqft), []
    if site.get("acres"):
        short = site["acres"] < 0.95 * need
        out.append(row("Open land in one piece", f"{'At least ' if site['acres'] >= 350 else 'About '}{site['acres']:.0f} acres",
                       f"This plant wants about {need:.0f}. It is {site['cover']} now, seen from satellite.", tag("land"), flag=short))
        out.append(row("Slope", f"{site['slope']:.1f}%", "Under 2.5% keeps earthwork cheap", tag("height")))
        mi = site["industrial_mi"]
        out.append(row("Closest industrial land", "Next door" if mi < 0.25 else "Over 5 miles" if mi > 5 else power.fmt_mi(mi), "A hint that industry is welcome here", tag("use")))
    elif land["water"]:
        out.append(row("Open land", "Water", "Most of this spot is under water.", tag("land"), flag=True))
    elif land["protected"]:
        out.append(row("Open land", "Hard to build on", "Most of the half mile around it is homes, a park, a base or protected land.", tag("use"), flag=True))
    else:
        out.append(row("Open land", f"{100 * land['open']:.0f}% open", "Within about half a mile. The rest is built up, wooded, wet or protected.", tag("land"), flag=land["open"] < 0.35))
        out.append(row("Slope", land["steep"], "Across the same half mile", tag("height"), flag=land["steep"] in ("Rolling", "Steep")))
    if zoning["known"]:
        out.append(row("Zoning for a factory", zoning["verdict"], zoning["text"], zoning["source"], flag=not zoning["good"]))
    if flood["known"]:
        out.append(row("Flood risk", flood["verdict"], flood["text"], tag("flood"), flag=not flood["good"]))
    return out


def other_rows(facts: dict) -> list[dict]:
    hw, rl, gas, city, labor = facts["highway"], facts["rail"], facts["gas"], facts["city"], facts["labor"]
    out = [row("Freeway", power.fmt_mi(hw["mi"]), hw["name"] or "Interstate or freeway", tag("highways")),
           row("Freight rail", power.fmt_mi(rl["mi"]), rl["owner"] or "", tag("rail"))]
    if gas:
        out.append(row("Gas pipeline", power.fmt_mi(gas["mi"]), gas["operator"] or "", tag("gas")))
    out.append(row("Closest big city", power.fmt_mi(city["mi"]), city["name"], tag("towns")))
    if labor["jobs"]:
        pay = f"Paying ${labor['wage']:,.0f} a week on average, against ${labor['us_wage']:,.0f} nationally" if labor["wage"] else ""
        out.append(row("Factory jobs in the county", f"{labor['jobs']:,}", pay, tag("labor")))
    return out


def call(facts: dict, supply: dict | None, mw: float, answer: dict) -> dict:
    """Who to ring next, and what to ask so the answer is useful."""
    util = facts["utility"]
    named = supply and supply["name"] and not supply["est"]
    where = f"the {re.sub(r' substation$', '', supply['name'], flags=re.I)} substation" if named else f"the {supply['kv']:.0f} kV substation {power.fmt_mi(supply['mi'])} away" if supply and supply["kv"] else "the closest substation"
    ask = [f"Does {where} have room for {power.fmt_mw(mw)} of new load, and what is the earliest date it could flow?",
           "If a battery on site covers the grid's busiest hours, could the plant connect sooner?"]
    return {"utility": util and util["name"], "sure": bool(util and util["sure"]), "others": util["others"] if util else [], "ask": ask,
            "desk": "economic development or large load desk"}


def gaps(site: dict, zoning: dict, flood: dict, grid: dict) -> list[dict]:
    out = [{"what": "Who owns it", "text": "Pop Rocks doesn't track owners or listings. The county assessor's map shows the parcel and its owner."}]
    if not zoning["known"]:
        out.append({"what": "Zoning", "text": zoning["text"]})
    if not flood["known"]:
        out.append({"what": "Flood risk", "text": flood["text"]})
    out.append({"what": "Wetlands and soil", "text": "Satellite land cover misses small wetlands and says nothing about soil. An environmental survey does."})
    return out
