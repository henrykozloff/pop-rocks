"""The one question everything hangs on: can the grid here feed a factory this size?

Where the utility publishes spare capacity, its own number decides. Everywhere else the answer is a
rule of thumb from the voltage and distance of the substations and lines nearby, and it says so.
The site list, the ranking and the site report all ask `answer`, so they can't disagree.
"""
from __future__ import annotations

import math

LEVELS = {"yes": "Likely yes", "maybe": "Possibly", "no": "Unlikely"}
RANK = {"yes": 2, "maybe": 1, "no": 0}

# Loads up to this size usually hang off the local lines utilities publish capacity for. Bigger
# ones get their own feed from a substation, so local line capacity doesn't decide them.
LOCAL_MW = 10


def step_for(mw: float) -> str:
    """The substation voltage a load this size usually plugs into. Set at 60, 100, 220 and 345 kV
    because California runs 66 and 220 and the Carolinas run 100 where others run 69, 115 and 230."""
    return "any" if mw <= 5 else "60" if mw <= 10 else "100" if mw <= 50 else "220" if mw <= 300 else "345"


def supply(grid: dict, mw: float) -> dict | None:
    """The closest substation strong enough for the load, not the strongest one around."""
    return grid["subs"].get(step_for(mw))


def fmt_mi(mi: float) -> str:
    return "under 0.1 miles" if mi < 0.1 else f"{mi:.1f} miles" if mi < 10 else f"{mi:.0f} miles"


def fmt_mw(mw: float) -> str:
    if mw >= 1000:
        return f"{mw / 1000:.1f} GW"
    return f"{mw:.1f} MW".replace(".0 ", " ") if mw < 10 else f"{mw:.0f} MW"


def by_rule(grid: dict, mw: float) -> tuple[str, str]:
    sub, hv, ehv = supply(grid, mw), grid["line220"], grid["line345"]
    mi = sub["mi"] if sub else math.inf
    sub_text = f"A {sub['kv']:.0f} kV substation is {fmt_mi(mi)} away" if sub else ""
    line_text = lambda l: f"A {l['kv']:.0f} kV line is {fmt_mi(l['mi'])} away"

    if mw <= 5:
        if mi <= 4:
            return "yes", f"A substation is {fmt_mi(mi)} away, close enough for a load this size."
        if mi <= 8:
            return "maybe", f"The nearest substation is {fmt_mi(mi)} away, so it may need a longer line."
        return "no", "There is no substation within 8 miles."
    if mw <= 50:
        if mi <= 3:
            return "yes", f"{sub_text}, the usual supply for a load this size."
        if mi <= 5:
            return "maybe", f"{sub_text}, a little far for a load this size."
        near = grid["subs"].get("any")
        if mw <= 10 and near and near["mi"] <= 2 and near["kv"] == 0:
            return "maybe", f"A substation is {fmt_mi(near['mi'])} away, but its voltage isn't on the public map."
        if mw > 10 and hv and hv["mi"] <= 5:
            return "maybe", f"{line_text(hv)}, but it would need a new substation to tap it."
        return "no", f"There is no {60 if mw <= 10 else 100} kV or stronger substation within 5 miles."
    if mw <= 300:
        line = ehv if ehv and ehv["mi"] <= 2 and ehv["mi"] < mi else None
        if mi <= 2 or line:
            what = line_text(line) if line else sub_text
            if grid["gen_mw"] >= 1000:
                return "yes", f"{what}, with {fmt_mw(grid['gen_mw'])} of power plants within 25 miles."
            return "maybe", f"{what}, but little power is made nearby."
        if mi <= 5:
            return "maybe", f"{sub_text}, but a load this big wants it closer."
        if ehv and ehv["mi"] <= 6:
            return "maybe", f"{line_text(ehv)}, but a load this big wants it closer."
        mid = grid["subs"].get("100")
        if mw <= 100 and mid and mid["mi"] <= 2:
            return "maybe", (f"The strongest substation close by is {mid['kv']:.0f} kV, {fmt_mi(mid['mi'])} away. "
                             "Some utilities serve up to about 100 MW at that voltage.")
        return "no", "There is no 220 kV substation or 345 kV line close enough for a load this big."
    # Past 300 MW nothing is a likely yes: even next to the biggest lines it takes new transmission
    if mi <= 5 or (ehv and ehv["mi"] <= 5):
        what = line_text(ehv) if ehv and ehv["mi"] < mi else sub_text
        return "maybe", f"{what}, but a load this big almost always needs new transmission built for it."
    return "no", "There is no 345 kV substation or line within 5 miles, and a load this big needs one."


def answer(grid: dict, mw: float) -> dict:
    """level, the reason, and what decided it: "utility" for its own published number, "rule" for the rule of thumb."""
    level, why = by_rule(grid, mw)
    spare = grid.get("spare")
    if spare and spare["mw"] >= mw:
        return {"level": "yes", "basis": "utility",
                "why": f"{spare['utility']} publishes {fmt_mw(spare['mw'])} of spare room on a line within half a mile, enough for {fmt_mw(mw)}."}
    if spare and mw <= LOCAL_MW:
        return {"level": "maybe" if level == "yes" else level, "basis": "utility",
                "why": f"{spare['utility']} publishes only {fmt_mw(spare['mw'])} of spare room on lines within half a mile, short of {fmt_mw(mw)}, so it would take upgrades."}
    return {"level": level, "basis": "rule", "why": why}


def reach(grid: dict) -> int:
    """The biggest load, in MW, that still gets a likely yes here."""
    best = 0
    for mw in (1, 2, 5, 10, 20, 50, 100, 200, 300):
        if answer(grid, mw)["level"] == "yes":
            best = mw
    return best
