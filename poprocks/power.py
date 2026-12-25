"""The one question everything hangs on: can the grid here feed a factory this size?

Where the utility publishes spare capacity, its own number decides. Everywhere else the answer is an
estimate from the voltage and distance of the substations and lines nearby, and it says so. Nobody
outside the utility knows how much of that wire is already spoken for.
The map, the ranking and the site report all ask `answer`, so they can't disagree.
"""

from __future__ import annotations

import math

LEVELS = {"yes": "Likely yes", "maybe": "Possibly", "no": "Unlikely"}
RANK = {"yes": 2, "maybe": 1, "no": 0}

# Loads up to this size usually hang off the local lines utilities publish capacity for. Bigger
# ones get their own feed from a substation, so local line capacity doesn't decide them.
LOCAL_MW = 10
# Up to here a plant plugs into the 60 to 161 kV grid. Straight off 230 kV or more it would need its own transformer.
MID_MW = 50
BIG_MW = 300
# What the grid outside may have to build first
LINES, SUBSTATION = "lines", "substation"
TAP = "but it would need a new substation to tap it."


def step_for(mw: float) -> str:
    """The substation voltage a load this size usually plugs into. Set at 60, 100, 220 and 345 kV
    because California runs 66 and 220 and the Carolinas run 100 where others run 69, 115 and 230."""
    return "any" if mw <= 5 else "60" if mw <= LOCAL_MW else "100" if mw <= MID_MW else "220" if mw <= BIG_MW else "345"


def plug(grid: dict, mw: float) -> str:
    """The step of voltage that fits here. For 50 to 300 MW, two miles of 138 kV beats a long run to 230 kV."""
    step, best = step_for(mw), grid["subs"].get(step_for(mw))
    return "100" if step == "220" and not (best and best["mi"] <= 5) and mid_fits(grid, mw) else step


def mid_fits(grid: dict, mw: float) -> bool:
    """Some utilities feed up to 300 MW at 100 to 161 kV. Past 100 MW that takes a second substation."""
    mid, second = grid["subs"].get("100"), (grid.get("second") or {}).get("100")
    return bool(mid and mid["mi"] <= 2 and (mw <= 100 or second))


def plants_for(mw: float) -> float:
    """MW of power plants that should stand within 25 miles before a big load counts as a likely yes."""
    return max(1000, 10 * mw)


def strong(grid: dict, mw: float) -> bool:
    """A 220 kV substation next door with plenty made around it. Past 100 MW it takes a second one as well."""
    big, second = grid["subs"].get("220"), (grid.get("second") or {}).get("220")
    return bool(big and big["mi"] <= 2 and grid["gen_mw"] >= plants_for(mw) and (mw <= 100 or second))


def supply(grid: dict, mw: float) -> dict | None:
    """The closest substation that suits the load, not the strongest one around."""
    return grid["subs"].get(plug(grid, mw))


def hookup(grid: dict, mw: float) -> str | None:
    """Which substation the plant would use: the one that suits it, or else the one the answer leans on."""
    step, subs = plug(grid, mw), grid["subs"]
    suits, near, big = subs.get(step), subs.get("any"), subs.get("220")
    ehv = grid["line345"]
    if suits and mw > BIG_MW and ehv and ehv["mi"] < suits["mi"]:
        return None  # the line passing by is closer
    if mw <= MID_MW and strong(grid, mw) and not (suits and suits["mi"] <= (4 if mw <= 5 else 3)):
        return "220"
    if suits and suits["mi"] <= 8:
        return step
    if unmapped(near, mw):
        return "any"
    if mw <= MID_MW and big and big["mi"] <= 3:
        return "220"
    return step if suits else None


def unmapped(near: dict | None, mw: float) -> bool:
    """A substation next door that might be strong enough, but nobody has mapped its voltage."""
    return bool(near and mw <= LOCAL_MW and near["mi"] <= 2 and near["kv"] == 0)


def backup(grid: dict, mw: float) -> dict | None:
    """A second substation of the same kind, well apart from the first."""
    return (grid.get("second") or {}).get(hookup(grid, mw))


def source(grid: dict, mw: float) -> dict | None:
    """Where the power would come from: a substation, or a new one built on a big line passing by (`tap`). Where
    nothing is good enough, it is the strongest substation within five miles."""
    subs = grid["subs"]
    if step := hookup(grid, mw):
        return subs[step]
    lines = [line for line in (grid["line220"] if mw <= MID_MW else None, grid["line345"]) if line and line["mi"] <= 6]
    if lines and mw > LOCAL_MW:
        return {**min(lines, key=lambda line: line["mi"]), "tap": True}
    return next((subs[step] for step in ("220", "100", "60") if subs.get(step)), None)


def fmt_mi(mi: float) -> str:
    return "under 0.1 miles" if mi < 0.1 else f"{mi:.1f} miles" if mi < 10 else f"{mi:.0f} miles"


def _small(v: float) -> str:
    """Thousandths the way people say them: 640, 87 or "under 1". web/src/format.ts has the same steps."""
    n = round(v * 1000)
    return f"{round(n, -1):.0f}" if n >= 100 else str(n) if n or not v else "under 1"


def fmt_mw(mw: float) -> str:
    if mw >= 1000:
        return f"{mw / 1000:.1f} GW"
    if mw < 0.995:
        return f"{_small(mw)} kW"
    return f"{mw:.1f} MW".replace(".0 ", " ") if mw < 20 else f"{mw:.0f} MW"


def fmt_mwh(mwh: float) -> str:
    if mwh < 0.995:
        return f"{_small(mwh)} kWh"
    return f"{mwh:.1f} MWh".replace(".0 ", " ") if mwh < 10 else f"{mwh:.0f} MWh"


def by_rule(grid: dict, mw: float) -> tuple[str, str]:
    """The estimate for a load this size. Ground that can feed a bigger one can feed this one too."""
    tries = [rule_at(grid, size) for size in (mw, *(s + 0.1 for s in (5, LOCAL_MW, MID_MW) if s >= mw))]
    return max(tries, key=lambda t: RANK[t[0]])  # the first of the best


def rule_at(grid: dict, mw: float) -> tuple[str, str]:
    subs, hv, ehv = grid["subs"], grid["line220"], grid["line345"]
    sub = subs.get(step_for(mw))
    mi = sub["mi"] if sub else math.inf
    kv_text = lambda s: f"A {s['kv']:.0f} kV substation is {fmt_mi(s['mi'])} away"
    line_text = lambda l: f"A {l['kv']:.0f} kV line is {fmt_mi(l['mi'])} away"
    big = subs.get("220")
    step_down = big and (
        f"The closest substation strong enough runs at {big['kv']:.0f} kV, so the plant would need "
        "its own transformer to step that down."
    )

    if mw <= 5:
        if mi <= 4:
            return "yes", f"A substation is {fmt_mi(mi)} away, close enough for a load this size."
        if mi <= 8:
            return "maybe", f"The closest substation is {fmt_mi(mi)} away, so it may need a longer line."
        if big and big["mi"] <= 3:
            return "maybe", step_down
        return "no", "No substation this plant could use is within 8 miles."
    if mw <= MID_MW:
        if mi <= 3:
            return "yes", f"{kv_text(sub)}, the usual way to feed a load this size."
        if mi <= 5 and not strong(grid, mw):
            return "maybe", f"{kv_text(sub)}, a little far for a load this size."
        if strong(grid, mw):
            return (
                "yes",
                f"{kv_text(big)}, strong enough for far more. The plant may need its own transformer to step it down.",
            )
        near = subs.get("any")
        if unmapped(near, mw):
            return "maybe", f"A substation is {fmt_mi(near['mi'])} away, but its voltage isn't on the public map."
        if big and big["mi"] <= 3:
            return "maybe", step_down
        if mw > LOCAL_MW and hv and hv["mi"] <= 5:
            return "maybe", f"{line_text(hv)}, {TAP}"
        return "no", f"No {60 if mw <= LOCAL_MW else 100} kV or stronger substation is within 5 miles."
    if mw <= BIG_MW:
        if strong(grid, mw):
            return "yes", f"{kv_text(sub)}, with {fmt_mw(grid['gen_mw'])} of power plants within 25 miles."
        if mi <= 2 and grid["gen_mw"] < plants_for(mw):
            return "maybe", f"{kv_text(sub)}, but not enough power is made nearby to be sure of {fmt_mw(mw)}."
        if mi <= 2:
            return (
                "maybe",
                f"{kv_text(sub)}, but a load this big wants a second one to lean on, and none is mapped close by.",
            )
        if ehv and ehv["mi"] <= 2:
            return "maybe", f"{line_text(ehv)}, {TAP}"
        if mi <= 5:
            return "maybe", f"{kv_text(sub)}, but a load this big wants it closer."
        if mid_fits(grid, mw):
            return "maybe", (
                f"{kv_text(subs['100'])} and nothing stronger is close. Some utilities feed a load this big "
                "at that voltage, over more than one line."
            )
        if ehv and ehv["mi"] <= 6:
            return "maybe", f"{line_text(ehv)}, but a load this big wants it closer."
        return "no", "No 220 kV substation or 345 kV line is close enough for a load this big."
    # Past 300 MW nothing is a likely yes: even next to the biggest lines it takes new transmission
    if mi <= 5 or (ehv and ehv["mi"] <= 5):
        what = line_text(ehv) if ehv and ehv["mi"] < mi else kv_text(sub)
        return "maybe", f"{what}, but a load this big almost always needs new transmission built for it."
    return "no", "No 345 kV substation or line is within 5 miles, and a load this big needs one."


def answer(grid: dict, mw: float, short: float | None = None) -> dict:
    """level, the reason, what decided it ("utility" for its own published number, "rule" for the estimate), and what
    would have to be built first. `short` is how much of the load a building's own service can't bring. Only that much
    is new to the lines, so that is what spare room has to cover."""
    level, why = by_rule(grid, mw)
    spare, new = grid.get("spare"), min(short or mw, mw)
    what = fmt_mw(mw) if new == mw else f"the {fmt_mw(new)} it is short"
    enough = lambda mw: spare["mw"] >= mw or fmt_mw(spare["mw"]) == fmt_mw(mw)
    if spare and mw <= LOCAL_MW and enough(new):
        why = f"{spare['utility']} publishes {fmt_mw(spare['mw'])} of spare room on a line within half a mile, enough for {what}."
        return {"level": "yes", "basis": "utility", "why": why, "builds": ""}
    if spare and mw <= LOCAL_MW:
        room = f"only {fmt_mw(spare['mw'])} of" if spare["mw"] >= 0.005 else "no"
        lacks = f"short of {what}" if new == mw else f"and the building is {fmt_mw(new)} short"
        why = f"{spare['utility']} publishes {room} spare room on lines within half a mile, {lacks}, so it would take upgrades."
        if by_rule(grid, LOCAL_MW + 0.1)[0] == "yes":
            why = f"{why[:-1]}, or a line of its own from a substation."
        level = "maybe" if level == "yes" else level
        return {"level": level, "basis": "utility", "why": why, "builds": SUBSTATION if level == "no" else LINES}
    return {"level": level, "basis": "rule", "why": why, "builds": SUBSTATION if level == "no" or TAP in why else ""}


def reach(grid: dict, mw: float = 0) -> float:
    """How far the load could grow from here and still get a likely yes. 0 where it doesn't get one now."""
    best = mw if mw and answer(grid, mw)["level"] == "yes" else 0
    for bigger in (1, 2, 5, 10, 20, 50, 100, 200, 300):
        if bigger <= mw:
            continue
        if (mw and not best) or answer(grid, bigger)["level"] != "yes":
            break
        best = bigger
    return best
