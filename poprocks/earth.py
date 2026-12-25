"""A list of buildings as a KML file, which Google Earth, Google My Maps and most map programs open: every building
stands there in its own outline, colored by how much of the need its power runs. It gets passed on easily, so it has no
owners and no notes in it."""

from __future__ import annotations

from html import escape

MIME = "application/vnd.google-earth.kml+xml"
HEIGHT = 9.8  # meters, where the map has none
# The colors of the numbers on the map in the app, in the order KML wants them: how solid, blue, green, red
LOOKS = {"yes": ("d979c416", "ff456b0b"), "half": ("8079c416", "ff456b0b"), "short": ("80084a9c", "ff084a9c")}


def look(name: str, fill: str, line: str) -> str:
    return (
        f'<Style id="{name}"><IconStyle><color>{line}</color></IconStyle><LineStyle><color>{line}</color><width>2</width>'
        f"</LineStyle><PolyStyle><color>{fill}</color></PolyStyle></Style>"
    )


def placemark(n: int, spot: dict) -> str:
    """One building. `told` is what to say about it, by the name of each thing, and `outline` its corners in degrees."""
    high, corners = spot["height"] or HEIGHT, spot["outline"]
    ring = " ".join(f"{lon:.6f},{lat:.6f},{high:.1f}" for lon, lat in [*corners, corners[0]])
    say = lambda v: escape(f"{v:,}" if isinstance(v, int) else str(v))
    words = "<br>".join(f"{escape(k)}: {say(v)}" for k, v in spot["told"].items() if v not in ("", None))
    return (
        f"<Placemark><name>{n}. {escape(spot['name'])}</name><description>{escape(words)}</description>"
        f"<styleUrl>#{spot['level']}</styleUrl><MultiGeometry>"
        f"<Point><coordinates>{spot['lon']:.6f},{spot['lat']:.6f}</coordinates></Point>"
        "<Polygon><extrude>1</extrude><altitudeMode>relativeToGround</altitudeMode>"
        f"<outerBoundaryIs><LinearRing><coordinates>{ring}</coordinates></LinearRing></outerBoundaryIs></Polygon>"
        "</MultiGeometry></Placemark>"
    )


def kml(title: str, spots: list[dict]) -> str:
    made = (
        "Made with Pop Rocks from public building and grid data. Estimates, not an engineer's load study. "
        "Map data © OpenStreetMap contributors, Overture Maps Foundation, under the ODbL."
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        f"<name>{escape(title)}</name><description>{escape(made)}</description>"
        + "".join(look(name, *colors) for name, colors in LOOKS.items())
        + "\n".join(placemark(n, spot) for n, spot in enumerate(spots, 1))
        + "</Document></kml>\n"
    )
