"""Builds data/app/substations.json from OpenStreetMap, with names, operators and voltages.

Input: data/raw/osm/substations/<state>.json, from `python3 scripts/data/fetch.py osm_substations`.

Kept: utility substations (OSM substation=transmission, distribution, subtransmission, switching,
or untagged). Left out: substations inside factories (industrial), plant switchyards (generation),
railway (traction), street cabinets and minor distribution boxes, since a new site can't connect
to those. The ones whose own name says they are gone or not there yet are left out too, at the very end,
so no line-end estimate takes their place.

Where OpenStreetMap has no substation within a mile of a place where several transmission lines
end at 69 kV or more, the old estimate from line ends is kept and marked est = 1, so rural gaps
in the map stay covered. Those estimates live in data/clean/substations_estimated.csv (written
once from the v1.1 substations.json, which was all estimates).

Also writes data/clean/substations_osm.csv (kept in git).

Usage (from the repo root):  python3 scripts/build_substations.py
"""

import csv, json, math, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "osm" / "substations"
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "data" / "app"
KEEP = {"transmission", "distribution", "subtransmission", "switching", ""}
CELL = 0.01  # lookup grid, about 1 km
# "Retired Newburg Substation", "Halifax Yard (Abandoned)", "Future Oak Tree Substation"
GONE = re.compile(r"\b(retired|abandoned|former|future)\b", re.I)


def kvs(tag):
    out = []
    for part in re.split(r"[;,/]", tag or ""):
        part = part.strip().lower().replace("kv", "000").replace(" ", "")
        try:
            v = float(part) / 1000
        except ValueError:
            continue
        if 1 <= v <= 765:  # the strongest in the US. One mapped at 1,100 is a retired test yard in Oregon
            out.append(round(v, 1))
    return out


def estimates():
    """The old line-end estimates, saved once as a CSV."""
    path = CLEAN / "substations_estimated.csv"
    if not path.exists():
        old = json.loads((OUT / "substations.json").read_text())
        if old.get("name"):
            raise SystemExit("substations.json is already built from OSM and the estimate CSV is missing.")
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["lon", "lat", "kv", "min_kv", "line_ends", "state"])
            for i, kv in enumerate(old["kv"]):
                w.writerow(
                    [
                        old["xy"][2 * i] / 1e4,
                        old["xy"][2 * i + 1] / 1e4,
                        kv,
                        old["minKv"][i],
                        old["n"][i],
                        old["states"][old["st"][i]],
                    ]
                )
        print(f"saved {path.relative_to(ROOT)} from the v1.1 estimates")
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def main():
    est = estimates()
    files = sorted(RAW.glob("*.json"))
    if not files:
        raise SystemExit("No OSM files. Run: python3 scripts/data/fetch.py osm_substations")
    subs, seen = [], {}
    skipped = 0
    for path in files:
        st = path.stem
        for e in json.loads(path.read_text()).get("elements", []):
            t = e.get("tags", {})
            kind = (t.get("substation") or "").strip().lower()
            if (
                kind not in KEEP
                or t.get("man_made") == "street_cabinet"
                or t.get("location") in ("underground", "kiosk")
            ):
                skipped += 1
                continue
            lon, lat = (
                (e["lon"], e["lat"]) if "lon" in e else (e.get("center", {}).get("lon"), e.get("center", {}).get("lat"))
            )
            if lon is None:
                continue
            v = kvs(t.get("voltage"))
            name = " ".join((t.get("name") or "").split())
            # The same substation is sometimes mapped twice (a point and an outline).
            key = (round(lon / 0.002), round(lat / 0.002), name.lower())
            if key in seen:
                prev = subs[seen[key]]
                if v and max(v) > prev["kv"]:
                    prev["kv"], prev["min_kv"] = max(v), min(v)
                continue
            seen[key] = len(subs)
            subs.append(
                {
                    "lon": round(lon, 5),
                    "lat": round(lat, 5),
                    "kv": max(v) if v else -1,
                    "min_kv": min(v) if v else -1,
                    "type": kind or "unknown",
                    "name": name,
                    "operator": (t.get("operator") or "").strip(),
                    "state": st,
                    "osm": f"{e['type'][0]}{e['id']}",
                    "est": 0,
                }
            )

    # Fill rural gaps with the old estimates that sit far from any mapped substation.
    grid = {}
    for i, s in enumerate(subs):
        grid.setdefault((math.floor(s["lon"] / CELL), math.floor(s["lat"] / CELL)), []).append(i)

    def near_osm(lon, lat, miles):
        kx = math.cos(math.radians(lat))
        gx, gy = math.floor(lon / CELL), math.floor(lat / CELL)
        r = math.ceil(miles / 69 / CELL) + 1
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                for i in grid.get((gx + dx, gy + dy), ()):
                    s = subs[i]
                    if math.hypot((s["lon"] - lon) * kx, s["lat"] - lat) * 69 <= miles:
                        return True
        return False

    states = {p.stem for p in files}
    added = 0
    for e in est:
        lon, lat, kv, n = float(e["lon"]), float(e["lat"]), float(e["kv"]), int(e["line_ends"])
        # States with no OSM file yet keep all their estimates, so a partial download never
        # leaves a state empty.
        if e["state"] in states and (n < 2 or kv < 69 or near_osm(lon, lat, 1.0)):
            continue
        subs.append(
            {
                "lon": lon,
                "lat": lat,
                "kv": kv,
                "min_kv": float(e["min_kv"]),
                "type": "estimated",
                "name": "",
                "operator": "",
                "state": e["state"],
                "osm": "",
                "est": 1,
            }
        )
        added += 1

    subs = [s for s in subs if not GONE.search(s["name"])]
    with open(CLEAN / "substations_osm.csv", "w", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=["lon", "lat", "kv", "min_kv", "type", "name", "operator", "state", "osm", "est"]
        )
        w.writeheader()
        w.writerows(subs)

    states_list = sorted({s["state"] for s in subs})
    compact = {
        "states": states_list,
        "xy": [],
        "kv": [],
        "minKv": [],
        "n": [],
        "st": [],
        "name": [],
        "op": [],
        "est": [],
    }
    for s in subs:
        compact["xy"] += [round(s["lon"] * 1e4), round(s["lat"] * 1e4)]
        compact["kv"].append(s["kv"])
        compact["minKv"].append(s["min_kv"])
        compact["n"].append(0)
        compact["st"].append(states_list.index(s["state"]))
        compact["name"].append(s["name"])
        compact["op"].append(s["operator"])
        compact["est"].append(s["est"])
    (OUT / "substations.json").write_text(json.dumps(compact, separators=(",", ":"), ensure_ascii=False))
    known = sum(1 for s in subs if s["kv"] > 0)
    named = sum(1 for s in subs if s["name"])
    missing = sorted({e["state"] for e in est} - states)
    if missing:
        print(f"no OSM file yet for {', '.join(missing)}: kept the line-end estimates there")
    print(
        f"substations.json: {len(subs)} substations, OSM for {len(states)} states ({len(subs) - added} from OSM, {added} estimated), "
        f"{known} with voltage, {named} named, skipped {skipped}, {(OUT / 'substations.json').stat().st_size / 1e6:.1f} MB"
    )


if __name__ == "__main__":
    main()
