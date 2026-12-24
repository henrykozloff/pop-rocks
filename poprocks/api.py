"""The local web API the app talks to, and the built app itself. Everything is JSON."""

from __future__ import annotations

import csv
import io
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from poprocks import comps, db, plants, roster, rules
from poprocks.atlas import APP_DATA
from poprocks.engine import Engine, NotCovered
from poprocks.sources import WAIT

WEB = Path(__file__).resolve().parents[1] / "web" / "dist"
Lon = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Lat = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
MW = Annotated[float, Field(gt=0, le=1e6, allow_inf_nan=False)]
Sqft = Annotated[int, Field(gt=0, le=10**9)]
Amps = Annotated[float, Field(ge=50, le=400_000, allow_inf_nan=False)]
Volts = Annotated[float, Field(ge=120, le=35_000, allow_inf_nan=False)]
Space = Annotated[int, Field(ge=5000, le=plants.MAX_SQFT)]  # what a tenant would take of a building
Id = Annotated[int, Field(gt=0, lt=2**53)]  # what a browser can count to


class Listing(BaseModel):
    text: str = Field(max_length=40_000)


class Pasted(BaseModel):
    """A broker's own list of buildings, and the automation to rank them for."""

    text: str = Field(max_length=400_000)
    kind: str = Field(plants.DEFAULT_INDOORS, max_length=40)


class Save(BaseModel):
    name: str = Field(max_length=200)
    lon: Lon
    lat: Lat
    site: Id | None = None
    kind: str = Field(max_length=40)
    sqft: Sqft
    mw: MW
    own_mw: bool = False
    score: int = Field(ge=0, le=100)
    level: str = Field(max_length=10)
    building: bool = False  # one that already stands, and not open land
    amps: Amps | None = None  # its service, when someone typed it in
    volts: Volts | None = None
    space: Space | None = None
    main: Amps | None = None  # what the whole building has, when a tenant takes part of it


class Plan(BaseModel):
    """What to build. Every question the app asks carries one."""

    kind: str | None = None
    sqft: Sqft | None = None
    mw: MW | None = None


class Where(BaseModel):
    """Some states ("OH,IN"), a circle around a spot, or neither for the whole country."""

    states: str | None = Field(None, max_length=200)
    lon: Lon | None = None
    lat: Lat | None = None

    @property
    def ask(self) -> dict:
        return {
            "states": tuple(self.states.upper().split(",")) if self.states else None,
            "near": (self.lon, self.lat) if self.lon is not None and self.lat is not None else None,
        }


PlanQ, WhereQ = Annotated[Plan, Depends()], Annotated[Where, Depends()]
CSV = {
    "Rank": "rank",
    "Place": "name",
    "County": "county",
    "Latitude": "lat",
    "Longitude": "lon",
    "Score": "score",
    "Can the grid feed it (estimated)": "label",
    "Why": "why",
    "Supply voltage (kV)": "supply_kv",
    "Miles to supply": "supply_mi",
    "Power price (cents per kWh)": "cents",
    "Open acres": "acres",
    "Factory jobs within a drive": "people",
    "Freeway miles": "highway_mi",
    "Rail miles": "rail_mi",
    "Flood": "flood",
    "Zoning": "zoning",
}

FOUND_CSV = {
    "Rank": "rank",
    "Building": "name",
    "Name on the map": "known_as",
    "Town": "place",
    "Map": "map",
    "Latitude": "lat",
    "Longitude": "lon",
    "Square feet": "sqft",
    "Feet to the roof": "feet",
    "Marked as": "marked",
    "Does its power cover it (guessed from its size)": "told",
    "Square feet it likely runs on an even share of its power": "runs",
    "Can the grid bring more (estimated)": "label",
    "Why": "why",
    "Spare room the utility publishes (MW)": "spare",
    "Supply voltage (kV)": "supply_kv",
    "Miles to supply": "supply_mi",
}

SAYS = {
    "runs": "Likely",
    "just": "Only just",
    "lease": "If the lease promises more than an even share",
    "some": "Not all of it",
}


HOW = {
    "address": "By its address",
    "street": "By its street and size",
    "town": "Not on the map",
    "lost": "No answer",
}


def roster_csv(found: dict) -> str:
    """The list with its own columns the way they came and the answers on the right, the easiest building first. Rows
    without an answer are at the end, and say why."""
    out = io.StringIO()
    w = csv.writer(out)
    name = plants.KINDS[found["kind"]]["name"].lower()
    ours = {
        "Rank": lambda r, s: r["rank"],
        f"Share of the floor its power can run ({name})": lambda r, s: f"{100 * s['share']:.0f}%",
        "With roof solar and a battery": lambda r, s: f"{100 * s['helped']:.0f}%",
        "Amps it has": lambda r, s: round(s["amps"]),
        "Volts": lambda r, s: round(s["volts"]),
        "Where those amps come from": lambda r, s: whose(r, s),
        "Amps the whole floor takes": lambda r, s: s["need_amps"],
        "Can the grid outside bring more (estimated)": lambda r, s: (
            r["outside"]["label"] if r["outside"] else "Not checked"
        ),
        "How long that usually takes": lambda r, s: r["outside"]["wait"] if r["outside"] else "",
        "Why": lambda r, s: r["outside"]["why"] if r["outside"] else "",
        "Found": lambda r, s: HOW[r["how"]],
        "Building on the map": lambda r, s: f"{r['name']}, {r['place']}" if r["how"] != "town" else "",
        "Square feet of roof": lambda r, s: r["building"]["sqft"] if r["how"] != "town" else "",
        "Map": lambda r, s: aerial(r) if r["how"] != "town" else "",
        "Notes": lambda r, s: " ".join(r["notes"]),
    }
    w.writerow([*found["head"], *ours])
    wide = len(found["head"])
    rest = {k: "" for k in ours}
    for i, r in enumerate(found["rows"], 1):
        theirs = [*r["cells"], *[""] * wide][:wide]
        if r["how"] == "lost":
            says = {**rest, "Found": HOW["lost"], "Notes": " ".join(r["notes"])}.values()
        else:
            says = [say({**r, "rank": i}, r["service"]) for say in ours.values()]
        w.writerow([*theirs, *says])
    for cells in found["aside"]:
        w.writerow(
            [*cells, *[""] * wide][:wide] + [*{**rest, "Notes": "Left out, because it has no address."}.values()]
        )
    return out.getvalue()


def whose(r: dict, s: dict) -> str:
    """Who says how many amps there are."""
    if whole := r["share_of"] or (s["main"] and s["main"]["known"] and s["main"]["amps"]):
        return f"Even share of the {whole:,.0f} amps in your list"
    return "Your list" if s["known"] else "Guessed from its size"


def aerial(at: dict) -> str:
    return f"https://www.google.com/maps/@{at['lat']},{at['lon']},900m/data=!3m1!1e3"


def on_map(told: dict) -> str:
    return told["verdict"] if told["known"] else "Not checked"  # a blank would read as all clear


def as_csv(found: dict) -> str:
    out = io.StringIO()
    w = csv.writer(out)
    parts = [p["name"] for p in found["picks"][0]["parts"]] if found["picks"] else []
    w.writerow([*CSV, *(f"{p} (0 to 100)" for p in parts), "Plant", "Square feet", "MW asked for"])
    for i, p in enumerate(found["picks"], 1):
        shown = {
            **p,
            "rank": i,
            "acres": f"{p['acres']:.0f}{' or more' if p['acres'] >= 350 else ''}",
            "supply_kv": "None close" if p["supply_kv"] is None else p["supply_kv"] or "Not mapped",
            "flood": on_map(rules.flood(p["lon"], p["lat"])),
            "zoning": on_map(rules.zoning(p["lon"], p["lat"], p["state"])),
        }
        w.writerow(
            [
                *(shown[k] for k in CSV.values()),
                *(q["value"] for q in p["parts"]),
                plants.KINDS[found["kind"]]["name"],
                found["sqft"],
                found["mw"],
            ]
        )
    return out.getvalue()


def create(web: Path = WEB) -> FastAPI:
    engine, saved = Engine(), db.Saved()

    @asynccontextmanager
    async def life(_app):
        threading.Thread(target=engine.warm, daemon=True).start()
        yield

    app = FastAPI(title="Pop Rocks", lifespan=life)
    app.add_middleware(GZipMiddleware, minimum_size=2000)
    # Only this computer may ask, so a web page can't reach in under another name
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.exception_handler(ValueError)
    def not_understood(_request: Request, e: ValueError):
        return JSONResponse({"detail": str(e)}, 404 if isinstance(e, NotCovered) else 422)

    @app.get("/api/start")
    def start():
        """What the first screen needs: the problem and the kinds of plant."""
        return {
            "wait": WAIT,
            "plants": plants.catalog(),
            "default": plants.DEFAULT,
            "indoors": plants.DEFAULT_INDOORS,
            "buildings": len(engine.buildings),
            "min_sqft": plants.MIN_SQFT,
            "max_sqft": plants.MAX_SQFT,
            "sites": len(engine.sites),
        }

    @app.get("/api/sites")
    def sites():
        return engine.spots()

    @app.get("/api/check")
    def check(plan: PlanQ, where: WhereQ):
        return engine.check(plan.kind, plan.sqft, plan.mw, **where.ask)

    @app.get("/api/scout")
    def scout(plan: PlanQ, where: WhereQ):
        return engine.scout(plan.kind, plan.sqft, plan.mw, **where.ask)

    @app.get("/api/scout.csv")
    def scout_csv(plan: PlanQ, where: WhereQ):
        found = scout(plan, where)
        name = f"pop-rocks-{found['kind']}-{found['mw']:g}-mw{'-' + where.states.lower().replace(',', '-') if where.states else ''}.csv"
        return Response(
            as_csv(found), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'}
        )

    @app.get("/api/site")
    def site(plan: PlanQ, id: Id | None = None, lon: Lon | None = None, lat: Lat | None = None):
        if id is None and (lon is None or lat is None):
            raise HTTPException(422, "Give a site id, or a longitude and latitude.")
        try:
            return engine.site(plan.kind, plan.sqft, plan.mw, id, lon, lat)
        except KeyError:
            raise HTTPException(404, "That site isn't on the list any more. Run the search again.")

    @app.get("/api/building")
    def building(
        lon: Lon,
        lat: Lat,
        plan: PlanQ,
        amps: Amps | None = None,
        volts: Volts | None = None,
        space: Space | None = None,
        main: Amps | None = None,
    ):
        """The building at a spot, and how much automation its power can run."""
        return engine.building(lon, lat, plan.kind, plan.mw, amps, volts, space, main)

    @app.get("/api/find")
    def find(where: WhereQ, need: Sqft, kind: str = plants.DEFAULT_INDOORS):
        """Buildings for a client who wants to automate `need` square feet in some states or around a town."""
        return engine.find(kind, need, **where.ask)

    @app.get("/api/find.csv")
    def find_csv(where: WhereQ, need: Sqft, kind: str = plants.DEFAULT_INDOORS):
        found = find(where, need, kind)
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow([*FOUND_CSV, "Automation", "Square feet to automate", "MW that takes"])
        for i, p in enumerate(found["picks"], 1):
            shown = {
                **p,
                "rank": i,
                "runs": round(p["runs"], -3),
                "map": aerial(p),
                "feet": round(p["height"] * 3.281) if p["height"] else "Not mapped",
                "marked": p["use"] or "Not marked",
                "told": SAYS[p["says"]],
                "spare": "Not published" if p["spare"] is None else p["spare"],
                "supply_kv": "None close" if p["supply_mi"] is None else p["supply_kv"] or "Not mapped",
            }
            told = [plants.KINDS[kind]["name"], need, found["mw"]]
            w.writerow([*(shown[k] for k in FOUND_CSV.values()), *told])
        return Response(
            out.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="pop-rocks-buildings-{kind}-{need}.csv"'},
        )

    @app.get("/api/easier")
    def easier(lon: Lon, lat: Lat, plan: PlanQ):
        """Buildings nearby of about that size where the grid has more to give."""
        return engine.easier(round(lon, 5), round(lat, 5), plan.kind or plants.DEFAULT_INDOORS, plan.mw)

    @app.get("/api/buildings")
    def buildings(west: Lon, south: Lat, east: Lon, north: Lat):
        """The outlines in view, once the map is close enough to see one."""
        return engine.buildings.in_view(west, south, east, north)

    @app.get("/api/streets")
    def streets(west: Lon, south: Lat, east: Lon, north: Lat):
        """The named streets in view, once the map is close enough to read one."""
        return [
            {**s, "path": s["path"].round(5).tolist()}
            for s in engine.streets.within(west, south, east, north, "small" if east - west < 0.14 else "street")
        ]

    @app.get("/api/skyline")
    def skyline(kind: str = plants.DEFAULT_INDOORS):
        """The country's industrial floor, and how much of it could run one kind of automation as it stands."""
        return engine.skyline(kind)

    @app.get("/api/buildings.bin")
    def dots():
        return Response(engine.dots(), media_type="application/octet-stream")

    @app.get("/api/lit.bin")
    def lit(kind: str = plants.DEFAULT_INDOORS):
        return Response(engine.lit(kind), media_type="application/octet-stream")

    @app.get("/api/place")
    def place(lon: Lon, lat: Lat):
        """What to call a spot someone clicked, in the same words the report will use."""
        county = engine.atlas.county(lon, lat)
        return {"name": engine.atlas.place(lon, lat, county[-2:]) if county else None}

    @app.get("/api/search")
    def search(q: str = Query("", max_length=120)):
        return engine.search(q)

    @app.post("/api/read")
    def read(pasted: Listing):
        """What a pasted listing says about its building and its power. The text is read here and kept nowhere."""
        return engine.read(pasted.text)

    @app.post("/api/list")
    def ranked(pasted: Pasted):
        """Every building in a pasted list, found on the map where it can be and ranked. Nothing is kept here either."""
        return engine.roster(pasted.text, pasted.kind)

    @app.post("/api/list.csv")
    def ranked_csv(pasted: Pasted):
        return Response(roster_csv(engine.roster(pasted.text, pasted.kind)), media_type="text/csv")

    @app.get("/api/list/example")
    def example():
        return {"text": comps.example()}

    @app.post("/api/sheet")
    async def sheet(request: Request):
        """An Excel workbook in, its rows out as text."""
        file = bytearray()
        async for piece in request.stream():
            file += piece
            if len(file) > 20_000_000:
                raise HTTPException(413, "That file is too big. Copy the rows you need and paste them instead.")
        got = roster.from_sheet(bytes(file))
        return {**got, "text": got["text"][:400_000]}

    @app.get("/api/saved")
    def list_saved():
        return saved.all()

    @app.get("/api/compare")
    def compare(kind: str = plants.DEFAULT_INDOORS):
        """The saved buildings side by side, all running the same thing."""
        return engine.compare(saved.all(), kind)

    @app.post("/api/saved")
    def save(row: Save):
        saved.add(**row.model_dump())
        return saved.all()

    @app.delete("/api/saved/{saved_id}")
    def forget(saved_id: Id):
        saved.remove(saved_id)
        return saved.all()

    app.mount("/map", StaticFiles(directory=APP_DATA / "map"), name="map")
    if web.exists():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app
