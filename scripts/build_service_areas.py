"""Builds data/app/service_areas.npz: who serves where, by the states that publish their own map of it.

The national outlines (utilities.json) draw the big utilities over the co-ops around them, and named the wrong one for one
in five big buildings in Indiana. A state's own commission knows better, so where it has a map, that map decides.

    python3 scripts/data/fetch.py service_areas eia861
    python3 scripts/build_service_areas.py          writes the file
    python3 scripts/build_service_areas.py --names  also prints which utility each name on a map was taken for

scripts/service_areas.json says where each map is and which of its columns has the name. The names are matched with the
utilities EIA lists in that state, by their words and by the counties they serve. `as` holds the ones where that is
wrong or fails, and null there means the map itself doesn't know. `owner` is for Nebraska, which writes who runs a
town's wires in brackets behind its name."""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import shape
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[1]
RAW, APP = ROOT / "data" / "raw", ROOT / "data" / "app"
SMOOTH = 0.0004  # degrees, about 40 meters
SCALE = 10_000  # steps to a degree, about 10 meters each
TINY = 1e-7  # square degrees, about a quarter of an acre: a sliver between two outlines
# Words that say what a utility is and not which one
KIND = set(
    "city of village town borough the electric electrical cooperative coop co op association assn inc incorporated company"
    " corporation corp utilities utility municipal municipality public light lighting power and county rural emc remc rec"
    " epa membership member members system department dept board commission comm water energy plant works services service"
    " division elec ut util utils pud pub ppd rppd recc no 1 district dist authority lgt pwr wks gas sewer llc assoc"
    " p e a c d m r".split()
)
TYPES = {
    "Investor Owned": "Investor owned",
    "Municipal": "City owned",
    "Cooperative": "Co-op",
    "Political Subdivision": "Public power district",
    "State": "State owned",
}


def words(name: str) -> set[str]:
    name = re.sub(r"\(.*?\)", " ", name.lower().replace("'", "").replace("saint ", "st "))
    return {w.removesuffix("s") for w in re.sub(r"[^a-z0-9]", " ", name).split()} - KIND


def plain(county: str) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r"\bsaint\b", "st", county.lower()))


class Listed:
    """The utilities EIA lists in each state, and the counties each one serves there."""

    def __init__(self):
        read = lambda name, **k: pd.read_excel(max((RAW / "eia861").glob(f"*/{name}_2*.xlsx")), dtype=str, **k)
        self.counties, self.names, self.types = defaultdict(set), {}, {}
        for _, uid, name, _, state, county in read("Service_Territory", sheet_name=0).itertuples(index=False):
            self.counties[state, int(uid)].add(plain(str(county)))
            self.names[int(uid)] = re.sub(r"\s*-\s*\([A-Z]{2}\)$", "", name).strip()
        for sheet, head in (("Utility_Data", 1), ("Short_Form", 0)):
            df = read(sheet, sheet_name=0, header=head).dropna(subset=["Utility Number"])
            kind = "Ownership Type" if "Ownership Type" in df else "Ownership"
            for uid, k in zip(df["Utility Number"], df[kind]):
                self.types[int(uid)] = TYPES.get(k, "")
        found = json.loads((APP / "counties.json").read_text())["features"]
        self.shapes = [shape(f["geometry"]).buffer(0) for f in found]
        self.where = [(f["properties"]["state"], plain(f["properties"]["name"])) for f in found]
        self.tree = STRtree(self.shapes)

    def match(self, state: str, name: str, area) -> int | None:
        """The utility a name on a state's map stands for: the same words, in the same counties."""
        its = [(self.where[i], self.shapes[i].intersection(area).area) for i in self.tree.query(area)]
        its = {county: size for (st, county), size in its if st == state and size > 0.02 * area.area}
        mine, best = words(name), (0, None)
        for (st, uid), counties in self.counties.items():
            other = words(self.names[uid])
            if st == state and mine and other and (mine <= other or other <= mine):
                share = sum(size for county, size in its.items() if county in counties) / (sum(its.values()) or 1)
                best = max(best, (2 * (mine == other) + share if share > 0.5 else 0, uid), key=lambda b: b[0])
        return best[1]


def layers(state: str, how: dict) -> list[dict]:
    """Every outline on a state's map with its name. Where a map has two layers, the first one wins."""
    out, above = [], None
    for n in range(len(how["layers"])):
        column = how["name"] if isinstance(how["name"], str) else how["name"][n]
        found = []
        for f in json.loads((RAW / "service_areas" / f"{state}-{n}.geojson").read_text())["features"]:
            p = f["properties"]
            if f.get("geometry") and not any(p.get(k) == v for k, v in how.get("without", {}).items()):
                name = str(p.get(column) or "").strip("\u200b ")
                town = str(p.get(how.get("town")) or "").strip()
                g = shapely.make_valid(shape(f["geometry"]))
                found.append((f"{name} {town}".strip(), g if above is None else g.difference(above)))
        out += found
        above = shapely.unary_union([g for _, g in found])
    whole = defaultdict(list)
    for name, g in out:
        whole[name].append(g)
    return [(name, shapely.unary_union(g)) for name, g in sorted(whole.items())]


def main():
    listed, areas, missing = Listed(), [], []
    props = [f["properties"] for f in json.loads((APP / "utilities.json").read_text())["features"]]
    index = {}
    for i, p in enumerate(props):
        index.setdefault(p["id"], i)
    more, states = [], {}
    for state, how in json.loads((ROOT / "scripts" / "service_areas.json").read_text()).items():
        drawn = layers(state, how)
        given = {name: uid for name, _ in drawn for k, uid in how.get("owner", {}).items() if name.endswith(f"({k})")}
        given |= how.get("as", {})
        for name, g in drawn:
            ids = given[name] if name in given else listed.match(state, name, g)
            if "--names" in sys.argv:
                ours = ids if isinstance(ids, list) else [ids]
                print(
                    state, name, "=", ", ".join(f"{u} {listed.names.get(u)}" for u in ours), f"{g.area:.4f}", sep=" | "
                )
            if ids is None and name not in given:
                missing.append((state, name, round(g.area, 4)))
            for uid in ids if isinstance(ids, list) else [ids] if ids else []:
                if uid not in index:
                    index[uid] = len(props) + len(more)
                    more.append(
                        {"id": uid, "name": listed.names[uid], "type": listed.types.get(uid, ""), "state": state}
                    )
                parts = shapely.get_parts(shapely.make_valid(g.simplify(SMOOTH)))
                parts = [p for p in parts if p.geom_type == "Polygon" and p.area > TINY]
                areas += [(index[uid], state, p) for p in parts]
        states[state] = {k: how[k] for k in ("by", "as_of", "page")}
        print(f"{state}: {len(drawn)} utilities")
    _, xy, (rings, polygons) = shapely.to_ragged_array([p for *_, p in areas])
    xy = np.round(xy * SCALE).astype(np.int32)
    np.savez_compressed(
        APP / "service_areas.npz",
        u=np.array([u for u, *_ in areas], np.int32),
        state=np.array([s for _, s, _ in areas]),
        step=np.diff(xy, axis=0, prepend=0),  # from one corner to the next, which packs smaller
        rings=rings.astype(np.int32),
        polygons=polygons.astype(np.int32),
        about=json.dumps({"scale": SCALE, "more": more, "states": states}),
    )
    size = (APP / "service_areas.npz").stat().st_size / 1e6
    print(f"service_areas.npz: {len(areas):,} outlines, {len(xy):,} corners, {size:.1f} MB, {len(more)} new utilities")
    print(*(f"not matched: {m}" for m in sorted(missing, key=lambda m: -m[2])), sep="\n")


if __name__ == "__main__":
    main()
