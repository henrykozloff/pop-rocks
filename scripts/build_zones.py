"""Builds data/app/zones.json: the time zone each county keeps, so the hours in the app are clock hours.

Source: the timezonefinder package, which carries OpenStreetMap's time zone borders. Each county takes
the zone of a point in its middle. A handful of counties are split between two, and get one of them.

Usage (from the repo root):  pip install timezonefinder && python scripts/build_zones.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from poprocks.atlas import APP_DATA, Atlas  # noqa: E402

if __name__ == "__main__":
    from timezonefinder import TimezoneFinder

    atlas, finder = Atlas(), TimezoneFinder()
    middle = [g.representative_point() for g in atlas.county_tree.geometries]
    found = {key: finder.timezone_at(lng=p.x, lat=p.y) for key, p in zip(atlas.county_keys, middle)}
    zones = sorted(set(found.values()))
    out = APP_DATA / "zones.json"
    out.write_text(
        json.dumps(
            {
                "source": "OpenStreetMap time zone borders, through timezonefinder",
                "zones": zones,
                "counties": {k: zones.index(z) for k, z in sorted(found.items())},
            },
            separators=(",", ":"),
        )
    )
    print(f"{out.name}: {len(found)} counties in {len(zones)} zones, {out.stat().st_size / 1e3:.0f} KB")
