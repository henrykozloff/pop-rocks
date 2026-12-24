"""Builds the files the three.js map draws, in data/app/map, from the grid data in data/app.

  map.json    state outlines, town names and how to read the files below
  dots.bin    a dot every 8 km across the lower 48, with the grid's strength there from 0 to 100
  lines.bin   every transmission line in service, by voltage
  points.bin  every substation and every power plant running today

Positions are whole numbers of 100 meters on the flat map (poprocks/albers.py), two bytes each.

Usage (from the repo root):  python scripts/build_map.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks.albers import project, unproject  # noqa: E402
from poprocks.atlas import APP_DATA, GEN_MI, Atlas, rule_score  # noqa: E402

OUT = APP_DATA / "map"
CELL_KM = 8
KM = 1.609344
LINE_STEPS = (0, 100, 220, 345, 500)  # where each voltage class starts
UNITS = 10  # to a kilometer


def units(x, y) -> np.ndarray:
    return np.column_stack([np.round(np.asarray(x) * UNITS), np.round(np.asarray(y) * UNITS)]).astype("<i2")


def strength(atlas: Atlas, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """The rule score at many spots at once, measured on the flat map."""
    here = np.column_stack([x, y])
    subs = np.column_stack(project(atlas.sub_xy[:, 0], atlas.sub_xy[:, 1]))
    tree = cKDTree(subs)
    sub_mi = tree.query(here)[0] / KM
    near = tree.query_ball_point(here, 5 * KM)
    kv5 = np.array([atlas.sub_kv[n].max() if len(n) else 0 for n in near])
    n5 = np.array([len(n) for n in near])
    # Big lines as points no more than half a kilometer apart
    pts = []
    for part in atlas._big[220][0].parts:
        px, py = project(part[:, 0], part[:, 1])
        d = np.r_[0, np.cumsum(np.hypot(np.diff(px), np.diff(py)))]
        at = np.linspace(0, d[-1], max(2, int(d[-1] / 0.5)))
        pts.append(np.column_stack([np.interp(at, d, px), np.interp(at, d, py)]))
    hv_mi = cKDTree(np.concatenate(pts)).query(here)[0] / KM
    plants = cKDTree(np.column_stack(project(atlas.plant_xy[:, 0], atlas.plant_xy[:, 1])))
    gen = np.array([atlas.plant_mw[n].sum() for n in plants.query_ball_point(here, GEN_MI * KM)])
    return np.array(
        [
            rule_score({"sub_mi": a, "sub_kv5": b, "sub_n5": c, "hv220_mi": d, "gen_mw25": math.log1p(e)})
            for a, b, c, d, e in zip(sub_mi, kv5, n5, hv_mi, gen)
        ]
    )


def dots(atlas: Atlas, country) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    xs, ys = np.arange(-2400, 2400, CELL_KM), np.arange(-1400, 1700, CELL_KM)
    gx, gy = np.meshgrid(xs, ys)
    # How far out each dot shows up: 4 from the whole country, 2 from a region, 1 only close in
    col, r = np.meshgrid(np.arange(len(xs)), np.arange(len(ys)))
    level = np.where((col % 4 == 0) & (r % 4 == 0), 4, np.where((col % 2 == 0) & (r % 2 == 0), 2, 1))
    inside = shapely.contains_xy(country, gx.ravel(), gy.ravel())
    x, y, level = gx.ravel()[inside], gy.ravel()[inside], level.ravel()[inside]
    return units(x, y), strength(atlas, x, y), level


def main():
    OUT.mkdir(exist_ok=True)
    atlas = Atlas()
    flat = lambda geom: shapely.transform(geom, lambda p: np.column_stack(project(p[:, 0], p[:, 1])))
    states = [
        (f["properties"]["abbr"], f["properties"]["name"], flat(shape(f["geometry"]).buffer(0)))
        for f in json.loads((APP_DATA / "states.json").read_text())["features"]
    ]
    country = shapely.union_all([s[2] for s in states])
    shapely.prepare(country)

    xy, score, level = dots(atlas, country)
    (OUT / "dots.bin").write_bytes(xy.tobytes() + np.round(score).astype("u1").tobytes() + level.astype("u1").tobytes())

    # Lines, weakest class first. Each class is a run of points and the length of every line in it
    kv, on, lines, points, sizes = atlas.line_kv, atlas.line_on, [], [], []
    for k, low in enumerate(LINE_STEPS):
        high = LINE_STEPS[k + 1] if k + 1 < len(LINE_STEPS) else math.inf
        ids = [i for i in np.nonzero(on & (np.maximum(kv, 0) >= low) & (np.maximum(kv, 0) < high))[0]]
        n = 0
        for i in ids:
            p = atlas.lines.parts[i]
            line = shapely.simplify(shapely.LineString(np.column_stack(project(p[:, 0], p[:, 1]))), 0.12)
            c = shapely.get_coordinates(line)
            points.append(units(c[:, 0], c[:, 1]))
            sizes.append(len(c))
            n += len(c)
        lines.append({"kv": low, "lines": len(ids), "points": n})
    allpts = np.concatenate(points)
    (OUT / "lines.bin").write_bytes(allpts.tobytes() + np.asarray(sizes, "<u2").tobytes())

    subs = units(*project(atlas.sub_xy[:, 0], atlas.sub_xy[:, 1]))
    plants = units(*project(atlas.plant_xy[:, 0], atlas.plant_xy[:, 1]))
    (OUT / "points.bin").write_bytes(
        subs.tobytes()
        + np.maximum(atlas.sub_kv, 0).astype("<u2").tobytes()
        + plants.tobytes()
        + np.round(atlas.plant_mw).astype("<u2").tobytes()
    )

    outline = lambda g: [
        np.round(np.asarray(p.exterior.coords), 1).ravel().tolist() for p in getattr(g, "geoms", [g]) if p.area > 60
    ]
    towns = sorted(
        zip(atlas.towns["name"], atlas.towns["state"], atlas.towns["xy"].tolist(), atlas.towns["pop"].tolist()),
        key=lambda t: -t[3],
    )
    names = []
    for name, state, (lon, lat), pop in towns:
        if name in ("Brooklyn", "Queens", "Manhattan", "The Bronx", "Bronx", "Staten Island") or pop < 20_000:
            continue
        x, y = project(lon, lat)
        names.append(
            [
                name.replace(" City", "") if name == "New York City" else name,
                state,
                round(float(x), 1),
                round(float(y), 1),
                pop,
            ]
        )
    # The bit of a state its name sits on, so a label lands on land
    middle = lambda g: [
        round(v, 1) for v in max(getattr(g, "geoms", [g]), key=lambda p: p.area).representative_point().coords[0]
    ]
    (OUT / "map.json").write_text(
        json.dumps(
            {
                "units": UNITS,
                "cell_km": CELL_KM,
                "dots": len(xy),
                "lines": lines,
                "subs": len(subs),
                "plants": len(plants),
                "states": [
                    {"id": a, "name": n, "at": middle(g), "rings": outline(shapely.simplify(g, 1.5))}
                    for a, n, g in states
                ],
                "towns": names,
            },
            separators=(",", ":"),
        )
    )

    lon, lat = unproject(*project(-97.1, 32.9))
    assert abs(lon + 97.1) < 1e-6 and abs(lat - 32.9) < 1e-6
    for f in sorted(OUT.iterdir()):
        print(f"{f.name:12} {f.stat().st_size / 1e6:.1f} MB")
    print(
        f"{len(xy)} dots, {len(allpts)} line points, {len(names)} towns. Median strength {np.median(score):.0f}, 90th percentile {np.percentile(score, 90):.0f}"
    )


if __name__ == "__main__":
    main()
