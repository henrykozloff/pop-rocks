"""Builds data/app/queue.json: how much new generation is waiting to connect in each county.

Source: Berkeley Lab "Queued Up", every project in every US interconnection queue through 2025
(data/clean/lbnl_queue_thru2025.csv, made by `python3 scripts/data/fetch.py lbnl`).

Only active projects count (not withdrawn, suspended or already running). A county with many
GW waiting usually has a crowded local grid: new connections there wait longer for studies and
upgrades. It is generation and storage only; the queues do not list new factories or other loads.

Usage (from the repo root):  python3 scripts/build_queue.py
"""

import csv, json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "clean" / "lbnl_queue_thru2025.csv"
OUT = ROOT / "data" / "app" / "queue.json"
CLEAN = ROOT / "data" / "clean" / "queue_by_county.csv"

# type_clean values grouped the way the site report shows them
GROUPS = {"Solar": "solar", "Battery": "storage", "Wind": "wind", "Offshore Wind": "wind", "Gas": "gas"}


def group(kind):
    # Hybrids like "Solar+Battery" count under their first part.
    return GROUPS.get((kind or "").split("+")[0].strip(), "other")


def norm(name):
    """Lowercase county name without suffixes, accents or periods, for matching."""
    import unicodedata

    n = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower().strip()
    n = n.replace("√±", "n").replace(".", "").replace("'", "")
    if n.startswith("city of "):
        n = n[8:]
    for suffix in (" county", " parish", " borough", " census area", " city", " cty", " co"):
        if n.endswith(suffix):
            n = n[: -len(suffix)]
    return " ".join(n.replace("saint ", "st ").split())


def county_names():
    """The county names the app uses (data/app/counties.json), keyed by their normalized form."""
    feats = json.loads((ROOT / "data" / "app" / "counties.json").read_text())["features"]
    return {
        f"{norm(f['properties']['name'])}|{f['properties']['state']}": f"{f['properties']['name']}|{f['properties']['state']}"
        for f in feats
    }


def main():
    if not SRC.exists():
        raise SystemExit(f"Missing {SRC.relative_to(ROOT)}. Run: python3 scripts/data/fetch.py lbnl")
    names = county_names()
    sums = defaultdict(lambda: defaultdict(float))
    unmatched = defaultdict(float)
    with open(SRC, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["q_status"] != "active":
                continue
            try:
                mw = float(r["mw_1"])
            except (TypeError, ValueError):
                continue
            if mw <= 0:
                continue
            # A few projects span counties ("Kern/Kings"); the first one is where it connects.
            name = (r["county"] or "").replace(";", "/").replace(",", "/").split("/")[0]
            if not name.strip():
                continue
            key = names.get(f"{norm(name)}|{(r['state'] or '').strip().upper()}")
            if not key:
                unmatched[f"{name}, {r['state']}"] += mw
                continue
            s = sums[key]
            s["mw"] += mw
            s["n"] += 1
            s[group(r["type_clean"])] += mw
            if r["IA_phase_clean"] == "IA Executed":
                s["ia"] += mw

    fields = ["mw", "n", "solar", "storage", "wind", "gas", "other", "ia"]
    counties = {k: [round(v[f]) for f in fields] for k, v in sorted(sums.items())}
    out = {
        "source": "Berkeley Lab, Queued Up: interconnection queue data through 2025",
        "asOf": "end of 2025",
        "fields": fields,
        "counties": counties,
    }
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    with open(CLEAN, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["county"] + [f"{x}_mw" if x not in ("n",) else "projects" for x in fields])
        for k, v in counties.items():
            w.writerow([k] + v)
    total = sum(v[0] for v in counties.values()) / 1000
    print(
        f"not matched to a county (Mexico, typos): {sum(unmatched.values()) / 1000:.1f} GW, "
        f"{', '.join(sorted(unmatched, key=lambda k: -unmatched[k])[:8])}"
    )
    print(f"queue.json: {len(counties)} counties, {total:,.0f} GW active, {OUT.stat().st_size / 1e3:.0f} KB")
    for k, v in sorted(counties.items(), key=lambda kv: -kv[1][0])[:5]:
        print(f"  {k}: {v[0] / 1000:.1f} GW in {v[1]} projects")


if __name__ == "__main__":
    main()
