"""The local web API the app talks to, and the built app itself. Everything is JSON."""

from __future__ import annotations

import csv
import io
import math
import mimetypes
import re
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, model_validator
from sqlalchemy.exc import DatabaseError

from poprocks import comps, db, earth, flyers, plants, records, report, roster, rules, service, waits, word
from poprocks.atlas import APP_DATA
from poprocks.buildings import BUILDINGS_DB
from poprocks.engine import LISTING, Engine, NotCovered
from poprocks.sources import WAIT

WEB = Path(__file__).resolve().parents[1] / "web" / "dist"
# On Windows any program can change what a .js file counts as, and a page won't run one that is said to be plain text
for kind, end in (("text/javascript", ".js"), ("text/css", ".css"), ("image/svg+xml", ".svg")):
    mimetypes.add_type(kind, end)
Lon = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Lat = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
MW = Annotated[float, Field(gt=0, le=1e6, allow_inf_nan=False)]
Sqft = Annotated[int, Field(gt=0, le=10**9)]
Amps = Annotated[float, Field(gt=0, le=400_000, allow_inf_nan=False)]
Volts = Annotated[float, Field(ge=120, le=35_000, allow_inf_nan=False)]
Space = Annotated[int, Field(ge=5000, le=plants.MAX_SQFT)]  # what a tenant would take of a building
Wants = Annotated[str | float, AfterValidator(service.asked)]  # the service a client asked for, like "3,000 amps"
# The month it has to be running, like 2027-10, which goes on with the months until then
Month = Annotated[str, Field(pattern=r"^20\d\d-(0[1-9]|1[0-2])$"), AfterValidator(waits.when)]
Id = Annotated[int, Field(gt=0, lt=2**53)]  # what a browser can count to


def known(kind: str) -> str:
    if kind not in plants.KINDS:
        raise HTTPException(
            422, f"Pop Rocks doesn't know a plant called {whole(kind)}. It knows {', '.join(plants.KINDS)}."
        )
    return kind


# Checked at the door, so whatever goes wrong further in is ours to fix and never the person's typing
Kind = Annotated[str, AfterValidator(known)]
# A browser that cuts a text short can leave half an emoji at the end, which no file or database can hold
whole = lambda s: s.encode("utf-8", "replace").decode() if isinstance(s, str) else s
Text = Annotated[str, BeforeValidator(whole)]
Suite = Annotated[Text, Field(max_length=60)]  # what a broker's list calls the space


class Listing(BaseModel):
    text: Text = Field(max_length=LISTING)


class Pasted(BaseModel):
    """A broker's own list of buildings, and the automation to rank them for."""

    text: Text = Field(max_length=roster.LONGEST)
    kind: Kind = plants.DEFAULT_INDOORS
    by: Month | None = None
    need: Space | None = None
    wants: Wants | None = None

    @property
    def ask(self) -> tuple:
        return self.text, self.kind, self.by, self.need, self.wants


class Typed(BaseModel):
    """What someone knows about a building's power, and how much of the building a tenant would take."""

    amps: Amps | None = None
    volts: Volts | None = None
    space: Space | None = None
    main: Amps | None = None  # what the whole building has, when a tenant takes part of it

    @model_validator(mode="after")
    def enough(self):
        """The least is 50 amps. A higher voltage brings the same power on fewer, so there it is less."""
        least = min(50, 50 * service.VOLTS / (self.volts or service.VOLTS))
        if any(amps < least for amps in (self.amps, self.main) if amps):
            raise HTTPException(422, f"Type a number of amps from {math.ceil(least)} to 400,000.")
        return self


class Save(Typed):
    name: Text = Field(max_length=200)
    lon: Lon
    lat: Lat
    site: Id | None = None
    kind: Kind
    sqft: Sqft
    mw: MW
    own_mw: bool = False
    whose: Literal["suite", "other"] | None = None  # when the amps may not be this building's, see `roster.whose`
    score: int = Field(ge=0, le=100)
    level: str = Field(max_length=10)
    building: bool = False  # one that already stands, and not open land
    suite: Suite | None = None
    note: Text | None = Field(None, max_length=2000)


class Note(BaseModel):
    """What someone wrote down about a building they saved, under every number it was saved as."""

    ids: list[Id] = Field(min_length=1, max_length=100)
    note: Text = Field(max_length=2000)


class Plate(Typed):
    """The amps someone read off a plate in a building they saved, or nothing to go back to what we make of it."""

    ids: list[Id] = Field(min_length=1, max_length=100)


class Known(BaseModel):
    """What a whole building has, which somebody read off its plate, a flyer or a list."""

    lon: Lon
    lat: Lat
    amps: Amps
    volts: Volts | None = None
    source: Literal["", "listing", "list"] = ""


class Jotted(BaseModel):
    rows: list[Known] = Field(min_length=1, max_length=roster.MOST)


class Plan(BaseModel):
    """What to build. Every question the app asks carries one."""

    kind: Kind | None = None
    sqft: Sqft | None = None
    mw: MW | None = None


@dataclass
class Client:  # not a model, which would check the month a second time once it is no longer text
    """What a client wants to run, the month it has to be running and the service they asked for, when they said."""

    kind: Kind = plants.DEFAULT_INDOORS
    by: Month | None = None
    wants: Wants | None = None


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


PlanQ, TypedQ, WhereQ, ClientQ = (Annotated[model, Depends()] for model in (Plan, Typed, Where, Client))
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
    "Does its power cover it": "told",
    "Amps they'd likely get, at 480 volts": "amps",
    "Where its amps come from": "from",
    "Square feet it likely runs on an even share of its power": "runs",
    "Can the grid bring more (estimated)": "label",
    "Why": "why",
    "Spare room the utility publishes (MW)": "spare",
    "Supply voltage (kV)": "supply_kv",
    "Miles to supply": "supply_mi",
}

OWNED = {
    "Owner": "name",
    "Landlord behind it": "known",
    "Where its tax bill goes": "mail",
    "Parcel": "parcel",
    "Parcel's county": "county",
}
WORDS = "Your client asks for"
ASKS = "In amps at the volts it has"  # so they can be read against the amps right beside them
ASKS_480 = "In amps at 480 volts"
wanted = lambda answer: service.asked(answer["wants"])
FROM = {
    "typed": "Your list",
    "noted": "A note{}",
    "share": "Even share of the amps in your list",
    "permit": "A city permit{}",
    "part": "A city permit{}, maybe for a part of it",
    "listing": "Its own listing{}",
    "contract": "Its power contract{}",
    "least": "Its power deal{}, the least it has",
    "meter": "What its meter points to",
    "size": "Guessed from its size",
}

# The same for a tenant, who gets a part of what the whole building has
PART = {
    "noted": "the amps in a note{}",
    "permit": "the amps on a city permit{}",
    "part": "the amps on a city permit{}",
    "listing": "the amps on its listing{}",
    "contract": "the amps its power contract{} takes",
    "least": "the amps its power deal{} takes",
    "meter": "the amps its meter points to",
}

SAYS = {
    "runs": "Likely",
    "just": "Only just",
    "lease": "If the lease promises more than an even share",
    "some": "Not all of it",
}

LEVEL = {"runs": "yes", "just": "half", "lease": "half", "some": "short"}  # its color on a map


HOW = {
    "address": "On the map",
    "street": "Closest match, so check it",
    "town": "Not on the map",
    "lost": "No answer",
}


async def sent(request: Request, most: int, instead: str) -> bytes:
    """A file someone opened, and what they can do instead when it is too big."""
    file = bytearray()
    async for piece in request.stream():
        file += piece
        if len(file) > most:
            raise HTTPException(413, f"That file is too big. {instead}")
    return bytes(file)


def to_csv(rows: list[list]) -> str:
    out = io.StringIO()
    csv.writer(out).writerows([as_text(c) for c in row] for row in rows)
    return out.getvalue()


def as_text(cell):
    """A spreadsheet runs a cell that starts like a formula, unless a quote is in front. Plain numbers and dashes are
    left as they came, and so is what `exact` makes."""
    live = isinstance(cell, str) and re.match(r"\s*[=+@-]", cell) and not re.fullmatch(r'="[\d. /E-]*"', cell)
    return f"'{cell}" if live and not re.fullmatch(r"-+|[+-][\d.,]+%?", cell) else cell


def download(text: str, name: str) -> Response:
    """The mark that utf-8-sig puts in front is how Excel knows an ñ from two odd letters."""
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    return Response(text.encode("utf-8-sig"), media_type="text/csv", headers=headers)


def mapped(title: str, rows: list[dict], buildings, name: str) -> Response:
    """Those buildings for Google Earth. Each row has its spot, `called`, `level` and what to say about it, `told`."""
    spots = []
    for r in rows:
        at = buildings.at(r["lon"], r["lat"])
        spots.append({**r, "name": r["called"], "height": at["height"], "outline": buildings.corners(at).tolist()})
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    return Response(earth.kml(title, spots), media_type=earth.MIME, headers=headers)


def answered(rows: list[dict], kind: str) -> list[dict]:
    """The rows of a list with an answer for every building, for a map file. It says what the spreadsheet says, but not
    the owner, the notes or anything else somebody typed. `shown` is the name without that, where the list has one."""
    level = lambda share: "yes" if share >= service.ALL else "half" if share >= 0.5 else "short"
    says = lambda r: {"Town": r["place"], **{k: v for k, v in numbers(r, kind).items() if k != "Map"}}
    return [
        {
            "lon": r["lon"],
            "lat": r["lat"],
            "called": r.get("shown") or r["name"],
            "level": level(r["service"]["share"]),
            "told": says(r),
        }
        for r in rows
    ]


def posted(letters: list[str]) -> Response:
    """The letters as a Word file."""
    if not letters:
        raise HTTPException(404, "None of these buildings has a company on file to write to.")
    headers = {"Content-Disposition": 'attachment; filename="pop-rocks-letters.docx"'}
    return Response(word.document(letters, date.today()), media_type=word.MIME, headers=headers)


def roster_csv(found: dict) -> str:
    """The list with its own columns the way they came and the answers on the right, the easiest building first. Rows
    without an answer are at the end, and say why."""
    name = plants.KINDS[found["kind"]]["name"].lower()
    ours = {
        "Rank": lambda r, s: r["rank"],
        **({"Square feet they'd take": lambda r, s: r["space"] or r["building"]["sqft"]} if found["need"] else {}),
        f"Share of the floor its power can run ({name})": lambda r, s: f"{100 * s['share']:.0f}%",
        "With roof solar and a battery": lambda r, s: f"{100 * s['helped']:.0f}%",
        "Amps it has": lambda r, s: round(s["amps"]),
        "Volts": lambda r, s: round(s["volts"]),
        "Where those amps come from": lambda r, s: whose(r, s),
        **(
            {WORDS: lambda r, s: wanted(found).full, ASKS: lambda r, s: s["need_amps"]}
            if found["wants"]
            else {"Amps the whole floor takes": lambda r, s: s["need_amps"]}
        ),
        "Can the grid outside bring more (estimated)": lambda r, s: (
            r["outside"]["label"] if r["outside"] else "Not checked"
        ),
        "How long that usually takes": lambda r, s: r["outside"]["wait"] if r["outside"] else "",
        "Why": lambda r, s: r["outside"]["why"] if r["outside"] else "",
        **({f"By {waits.spell(found['by'])}": lambda r, s: by_then(r["day"])} if found["by"] else {}),
        "Found": lambda r, s: HOW[r["how"]],
        "Building on the map": lambda r, s: f"{r['name']}, {r['place']}" if r["how"] != "town" else "",
        **{column: lambda r, s, column=column: owned(r["owner"])[column] for column in OWNED},
        "Square feet of roof": lambda r, s: r["building"]["sqft"] if r["how"] != "town" else "",
        "Map": lambda r, s: aerial(r) if r["how"] != "town" else "",
        "Notes": lambda r, s: " ".join(r["notes"]),
    }
    out, wide = [[*found["head"], *ours]], len(found["head"])
    rest = {k: "" for k in ours}
    for i, r in enumerate(found["rows"], 1):
        theirs = [*r["cells"], *[""] * wide][:wide]
        if r["how"] == "lost":
            says = {**rest, "Found": HOW["lost"], "Notes": " ".join(r["notes"])}.values()
        else:
            says = [say({**r, "rank": i}, r["service"]) for say in ours.values()]
        out.append([*theirs, *says])
    left_out = {**rest, "Notes": "Left out, because it has no address."}.values()
    out += [[*[*cells, *[""] * wide][:wide], *left_out] for cells in found["aside"]]
    return to_csv(out)


def exact(number: str) -> str:
    """A parcel number the way it is. Excel would drop its first zero, or write a long one as 4.84E+11."""
    return f'="{number}"' if re.fullmatch(r"[\d. /-]+|\d+E\d+", number) else number


def owned(owner: dict | None) -> dict:
    """Who has it and where to write to them, where a public parcel map says so."""
    told = {column: owner[k] if owner else "" for column, k in OWNED.items()}
    return {**told, "Parcel": exact(told["Parcel"])}


def by_then(day: dict) -> str:
    """What would run by the client's date, and when the utility has to hear about it."""
    return f"{day['says']} {day['ask']}".strip()


def whose(r: dict, s: dict) -> str:
    """Who says how many amps there are."""
    if whole := r["share_of"] or (s["main"] and s["main"]["known"] and s["main"]["amps"]):
        return f"Even share of the {whole:,.0f} amps in your list"
    if s["main"] and s["by"] in PART:
        return f"Even share of {PART[s['by']].format(s['paper'])}"
    return FROM["typed" if s["known"] else s["by"]].format(s["paper"])


def aerial(at: dict) -> str:
    return f"https://www.google.com/maps/@{at['lat']},{at['lon']},900m/data=!3m1!1e3"


def on_map(told: dict) -> str:
    return told["verdict"] if told["known"] else "Not checked"  # a blank would read as all clear


def as_csv(found: dict) -> str:
    parts = [p["name"] for p in found["picks"][0]["parts"]] if found["picks"] else []
    out = [[*CSV, *(f"{p} (0 to 100)" for p in parts), "Plant", "Square feet", "MW asked for"]]
    for i, p in enumerate(found["picks"], 1):
        shown = {
            **p,
            "rank": i,
            "acres": f"{p['acres']:.0f}{' or more' if p['acres'] >= 350 else ''}",
            "supply_kv": "None close" if p["supply_kv"] is None else p["supply_kv"] or "Not mapped",
            "flood": on_map(rules.flood(p["lon"], p["lat"])),
            "zoning": on_map(rules.zoning(p["lon"], p["lat"], p["state"])),
        }
        out.append(
            [
                *(shown[k] for k in CSV.values()),
                *(q["value"] for q in p["parts"]),
                plants.KINDS[found["kind"]]["name"],
                found["sqft"],
                plants.tidy(found["mw"]),
            ]
        )
    return to_csv(out)


def gets(p: dict) -> str:
    """Where the amps come from that a client would get in one building of a search."""
    if p["space"] and p["by"] in PART:
        return f"Even share of {PART[p['by']].format(p['paper'])}"
    return FROM[p["by"]].format(p["paper"])


def picked(found: dict) -> list[dict]:
    """What to say about each building for a client's need, the best first, by the name of its column."""
    out = []
    for i, p in enumerate(found["picks"], 1):
        all_of_it = p["says"] in ("runs", "just")
        shown = {
            **p,
            "rank": i,
            # All of it is all of it, and a part is never rounded up to more than there is
            "runs": min(found["need"], p["sqft"]) if all_of_it else int(p["runs"] // 1000 * 1000),
            "map": aerial(p),
            "feet": round(p["height"] * 3.281) if p["height"] else "Not mapped",
            "marked": p["use"] or "Not marked",
            "told": SAYS[p["says"]],
            "from": gets(p),
            "spare": "Not in our data" if p["spare"] is None else p["spare"],
            "supply_kv": "None close" if p["supply_mi"] is None else p["supply_kv"] or "Not mapped",
        }
        out.append({column: shown[k] for column, k in FOUND_CSV.items()})
    return out


def found_csv(found: dict) -> str:
    then = [f"By {waits.spell(found['by'])}"] if found["by"] else []
    want = {WORDS: wanted(found).full, ASKS_480: round(wanted(found).amps)} if found["wants"] else {}
    out = [[*FOUND_CSV, *OWNED, *then, "Automation", "Square feet to automate", "MW that takes", *want]]
    asked = plants.KINDS[found["kind"]]["name"], found["need"], plants.tidy(found["mw"]), *want.values()
    for p, told in zip(found["picks"], picked(found)):
        day = [by_then(p["day"])] if p["day"] else []
        out.append([*told.values(), *owned(p["owner"]).values(), *day, *asked])
    return to_csv(out)


def saved_csv(rows: list[dict], others: list[dict], kind: str) -> str:
    """The saved buildings side by side with what someone wrote down about each, the easiest to power first. The
    `others` have no numbers here, and still have their name and their note."""
    told = [
        {
            "Rank": i,
            "Building": ", ".join(p for p in (r["name"], r["suite"]) if p),
            "Town": r["place"],
            "Note": r["note"],
            **owned(r["owner"]),
            **numbers(r, kind),
        }
        for i, r in enumerate(rows, 1)
    ]
    told += [{"Building": r["name"], "Note": r["note"], "Map": aerial(r), SHARE: r["why"]} for r in others]
    names = list(told[0]) if told else ["Nothing saved yet"]
    return to_csv([names, *([row.get(k, "") for k in names] for row in told)])


SHARE = "Floor its power could run"


def numbers(r: dict, kind: str) -> dict:
    """The columns about one building and its power, the same in every spreadsheet of buildings."""
    s, b, supply, more = r["service"], r["building"], r["supply"], r["service"]["short_amps"] > 0
    return {
        "Map": aerial(r),
        "Square feet": b["sqft"],
        "Square feet they'd take": b["space"] or b["sqft"],
        "Roof height in feet": round(b["height"] * 3.281) if b["height"] else "Not mapped",
        "Marked on the map as": b["use"] or "Not marked",
        SHARE: s["says"],
        "With roof solar and a battery": f"{100 * s['helped']:.0f}%",
        "Amps it has": round(s["amps"]),
        "Volts": round(s["volts"]),
        "Where those amps come from": "You typed them" if s["known"] else shared(s) or FROM[s["by"]].format(s["paper"]),
        **({WORDS: wanted(r).full, ASKS: s["need_amps"]} if r["wants"] else {"Amps it takes": s["need_amps"]}),
        "Can the grid bring more (estimated)": r["outside"]["label"] if more else "It has enough",
        "How long that usually takes": r["outside"]["wait"] if more else "",
        **({f"By {waits.spell(r['day']['by'])}": by_then(r["day"])} if r["day"] else {}),
        "Closest substation or line": supply["text"] if supply else "None close",
        "Miles to it": round(supply["mi"], 1) if supply else "",
        "Utility": r["utility"] or "Not mapped",
        "Automation": plants.KINDS[kind]["name"],
    }


def shared(s: dict) -> str:
    """Whose amps a tenant gets an even share of, or nothing when they have the whole building."""
    if not s["main"]:
        return ""
    whole = PART.get(s["by"], "a guess from its size").format(s["paper"])
    return f"Even share of {'the amps you typed' if s['main']['known'] else whole}"


def noted_csv(rows: list[dict]) -> str:
    """The buildings somebody noted amps for. A colleague can open this as a list, and keep them too."""
    told = {
        "Address": lambda r: r["name"],
        "City": lambda r: r["city"],
        "State": lambda r: r["state"],
        "Square feet": lambda r: r["sqft"],
        "Amps it has": lambda r: round(r["amps"]),
        "Volts": lambda r: round(r["volts"]),
        "Where those amps come from": lambda r: "A note",
        "Noted on": lambda r: r["day"],
        "Read from": lambda r: report.NOTED[r["source"]],
        "Map": aerial,
    }
    return to_csv([[*told], *([say(r) for say in told.values()] for r in rows)])


def held_csv(held: dict) -> str:
    """An owner's buildings, the easiest to power first."""
    told = [
        {
            "Rank": i,
            "Building": r["name"],
            "Town": r["place"],
            **owned(r["owner"]),
            **numbers(r, held["kind"]),
        }
        for i, r in enumerate(held["rows"], 1)
    ]
    return to_csv([[*told[0]], *([*row.values()] for row in told)] if told else [["No building of theirs is that big"]])


def open_engine() -> Engine:
    """Nothing here works without the buildings, so a copy that has lost them says so and stops."""
    try:
        if not BUILDINGS_DB.exists():
            raise FileNotFoundError(BUILDINGS_DB)
        return Engine()
    except (OSError, DatabaseError) as e:
        raise SystemExit(
            f"Pop Rocks can't read its own map data in {BUILDINGS_DB.parent}. A file there, like {BUILDINGS_DB.name}, is "
            "missing or broken. Download Pop Rocks again to get it back."
        ) from e


OUT_OF_RANGE = "One of those numbers is out of range. Try another."
BROKE = (
    "Something went wrong inside Pop Rocks. Try again, and if it keeps happening, quit the app and open it again. What "
    f"happened is written down in {db.LOG}."
)


def create(web: Path = WEB) -> FastAPI:
    engine, saved = open_engine(), db.Saved()
    engine.learn(saved.noted())

    @asynccontextmanager
    async def life(_app):
        threading.Thread(target=engine.warm, daemon=True).start()
        yield

    app = FastAPI(title="Pop Rocks", lifespan=life)
    # Only this computer may ask, so a web page can't reach in under another name
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def at_the_door(request: Request, go_on):
        """Another web page may link to the app, but not send it anything or show it inside itself. And what is sent
        back is checked again the next time, so an update never runs with the old version's pages."""
        head = request.headers
        if head.get("sec-fetch-site") == "cross-site" and head.get("sec-fetch-dest") != "document":
            return JSONResponse({"detail": "Only Pop Rocks itself may ask."}, 403)
        answer = await go_on(request)
        answer.headers.setdefault("Cache-Control", "no-cache")
        return answer

    # These three were written for the person. Anything else goes to the log, and they get one plain sentence
    say = lambda code: lambda _request, e: JSONResponse({"detail": str(e)}, code)
    for kind_of, code in ((NotCovered, 404), (roster.Unread, 422), (db.Unsaved, 503)):
        app.add_exception_handler(kind_of, say(code))

    @app.exception_handler(Exception)
    def broke(_request: Request, _e: Exception):
        return JSONResponse({"detail": BROKE}, 500)

    @app.exception_handler(RequestValidationError)
    def not_understood(_request: Request, e: RequestValidationError):
        long = any(x["type"] == "string_too_long" and x["loc"][-1] == "text" for x in e.errors())
        return JSONResponse({"detail": roster.TOO_LONG if long else OUT_OF_RANGE}, 422)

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
            "trouble": saved.trouble,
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
        places = re.sub(r"[^a-z]+", "-", f"-{where.states or ''}".lower()).rstrip("-")
        return download(as_csv(found), f"pop-rocks-{found['kind']}-{found['mw']:g}-mw{places}.csv")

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
        typed: TypedQ,
        wants: Wants | None = None,
        by: Month | None = None,
        suite: Suite | None = None,
    ):
        """The building at a spot, and how much automation its power can run."""
        return engine.building(lon, lat, plan.kind, plan.mw, **typed.model_dump(), wants=wants, by=by, suite=suite)

    @app.get("/api/find")
    def find(where: WhereQ, client: ClientQ, need: Sqft, filed: bool = False):
        """Buildings for a client who wants to automate `need` square feet in some states or around a town, or only
        the ones with a record of their power."""
        return engine.find(client.kind, need, **where.ask, by=client.by, wants=client.wants, filed=filed)

    @app.get("/api/find.csv")
    def find_csv(where: WhereQ, client: ClientQ, need: Sqft, filed: bool = False):
        return download(found_csv(find(where, client, need, filed)), f"pop-rocks-buildings-{client.kind}-{need}.csv")

    @app.get("/api/find.kml")
    def find_kml(where: WhereQ, client: ClientQ, need: Sqft, filed: bool = False):
        found = find(where, client, need, filed)
        skip = {"Rank", "Building", "Map", "Latitude", "Longitude"}
        rows = [
            {**p, "called": p["name"], "level": LEVEL[p["says"]], "told": {k: v for k, v in t.items() if k not in skip}}
            for p, t in zip(found["picks"], picked(found))
        ]
        name = f"pop-rocks-buildings-{client.kind}-{need}.kml"
        return mapped(f"Buildings for {need:,} square feet", rows, engine.buildings, name)

    @app.get("/api/find/letters.docx")
    def find_letters(where: WhereQ, client: ClientQ, need: Sqft, filed: bool = False):
        """A letter to the landlord of every building on that list. The amps in it are Pop Rocks' own, so it asks."""
        rows = [{k: p[k] for k in ("lon", "lat", "space", "owner")} for p in find(where, client, need, filed)["picks"]]
        return posted(engine.letters(rows, client.kind, client.by, need, client.wants))

    @app.get("/api/owner/{owner}")
    def owner(owner: Id, client: ClientQ, need: Space | None = None):
        """Everything one owner has on the map, and how much automation each building could power."""
        return engine.holds(owner, client.kind, client.by, need, client.wants)

    @app.get("/api/owner/{owner}/list.csv")
    def owner_csv(owner: Id, client: ClientQ, need: Space | None = None):
        held = engine.holds(owner, client.kind, client.by, need, client.wants, None)
        return download(held_csv(held), f"pop-rocks-owner-{owner}-{client.kind}.csv")

    @app.get("/api/owner/{owner}/list.kml")
    def owner_kml(owner: Id, client: ClientQ, need: Space | None = None):
        held = engine.holds(owner, client.kind, client.by, need, client.wants, None)
        rows, name = answered(held["rows"], client.kind), f"pop-rocks-owner-{owner}-{client.kind}.kml"
        return mapped(held["name"], rows, engine.buildings, name)

    @app.get("/api/owner/{owner}/letter.docx")
    def owner_letter(owner: Id, client: ClientQ, need: Space | None = None, also: Id | None = None):
        """One letter about the buildings of theirs that are the easiest to power, and the one someone came from."""
        return posted(engine.letter_to(owner, client.kind, client.by, need, client.wants, also))

    @app.get("/api/easier")
    def easier(lon: Lon, lat: Lat, plan: PlanQ, typed: TypedQ, wants: Wants | None = None):
        """Buildings nearby of about that size where the grid has more to give."""
        return engine.easier(round(lon, 5), round(lat, 5), plan.kind, plan.mw, **typed.model_dump(), wants=wants)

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
    def skyline(kind: Kind = plants.DEFAULT_INDOORS):
        """The country's industrial floor, and how much of it could run one kind of automation as it stands."""
        return engine.skyline(kind)

    @app.get("/api/buildings.bin")
    def dots():
        return Response(engine.dots(), media_type="application/octet-stream")

    @app.get("/api/lit.bin")
    def lit(kind: Kind = plants.DEFAULT_INDOORS):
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
        return engine.roster(*pasted.ask)

    @app.post("/api/list.csv")
    def ranked_csv(pasted: Pasted):
        found = engine.roster(*pasted.ask)
        return download(roster_csv(found), f"pop-rocks-ranked-{pasted.kind}.csv")

    @app.post("/api/list.kml")
    def ranked_kml(pasted: Pasted):
        """Only the ones that are surely on the map."""
        rows = [r for r in engine.roster(*pasted.ask)["rows"] if r["how"] == "address"]
        name = f"pop-rocks-ranked-{pasted.kind}.kml"
        return mapped("A list of buildings", answered(rows, pasted.kind), engine.buildings, name)

    @app.post("/api/list/letters.docx")
    def ranked_letters(pasted: Pasted):
        rows = engine.roster(*pasted.ask)["rows"]
        # A letter about a building that only might be the right one could go to somebody else's landlord
        rows = [r for r in rows if r["how"] == "address" and not r["small"]]
        return posted(engine.letters(rows, *pasted.ask[1:]))

    @app.get("/api/list/example")
    def example():
        return {"text": comps.example()}

    @app.post("/api/sheet")
    async def sheet(request: Request):
        """An Excel workbook in, its rows out as text."""
        file = await sent(request, 20_000_000, "Copy the rows you need and paste them instead.")
        return await run_in_threadpool(roster.from_sheet, file)

    @app.post("/api/flyer")
    async def flyer(request: Request, name: str = ""):
        """A broker's PDF in, and out what it says about its building and its power. It is kept nowhere."""
        file = await sent(request, flyers.LARGEST, "Copy its text and paste that instead.")
        return await run_in_threadpool(engine.flyer, file, name[:200])

    @app.get("/api/saved")
    def list_saved():
        return saved.all()

    @app.get("/api/compare")
    def compare(client: ClientQ):
        """The saved buildings side by side, all running the same thing."""
        return engine.compare(saved.all(), client.kind, client.by, client.wants)

    @app.get("/api/tour")
    def tour(client: ClientQ):
        """The same buildings in the order to drive past them, and what the plates on site would mean."""
        return engine.tour(saved.all(), client.kind, client.by, client.wants)

    @app.get("/api/compare.csv")
    def compare_csv(client: ClientQ):
        rows, kind = compare(client), client.kind
        lost = {i for r in rows if "gone" in r for i in r["ids"]}
        others = [
            {**s, "why": "No longer on the map" if s["building"] else "Open land"}
            for s in sorted(saved.all(), key=lambda s: not s["building"])
            if s["id"] in lost or not s["building"]
        ]
        return download(saved_csv([r for r in rows if "gone" not in r], others, kind), f"pop-rocks-saved-{kind}.csv")

    @app.get("/api/compare.kml")
    def compare_kml(client: ClientQ):
        rows, name = [r for r in compare(client) if "gone" not in r], f"pop-rocks-saved-{client.kind}.kml"
        return mapped("Saved buildings", answered(rows, client.kind), engine.buildings, name)

    @app.get("/api/compare/letters.docx")
    def compare_letters(client: ClientQ):
        rows = [r for r in compare(client) if "gone" not in r]
        return posted(engine.letters(rows, client.kind, client.by, wants=client.wants))

    @app.get("/api/noted")
    def noted():
        """The buildings whose amps somebody noted by hand, the newest first."""
        rows = engine.known_here(saved.noted())
        return [
            {k: r[k] for k in ("lon", "lat", "name", "city", "state", "sqft", "amps", "volts", "day")} for r in rows
        ]

    @app.get("/api/noted.csv")
    def noted_list():
        return download(noted_csv(engine.known_here(saved.noted())), "pop-rocks-noted-amps.csv")

    noting = threading.Lock()  # two notes at once would each forget the other's

    def write_down(rows: list[Known]) -> bool:
        """Goes by these amps from now on, wherever one of these buildings comes up. False when none is on the map."""
        rows = [r for r in rows if (round(r.lon, 5), round(r.lat, 5)) in engine.buildings.middles]
        day = date.today().isoformat()
        keep = lambda r: {"amps": r.amps, "volts": r.volts or service.VOLTS, "source": r.source, "day": day}
        if rows:
            with noting:
                saved.jot({records.spot(r.lon, r.lat): keep(r) for r in rows})
                engine.learn(saved.noted())
        return bool(rows)

    @app.post("/api/noted")
    def jot(told: Jotted):
        if not write_down(told.rows):
            raise HTTPException(404, "That building isn't on the map any more.")
        return noted()

    @app.delete("/api/noted")
    def strike(lon: Lon, lat: Lat):
        with noting:
            saved.strike([records.spot(lon, lat)])
            engine.learn(saved.noted())
        return noted()

    @app.post("/api/saved/note")
    def note(told: Note):
        saved.note(told.ids, told.note.strip())
        return saved.all()

    @app.post("/api/saved/power")
    def power(told: Plate):
        """Off a plate, so every search goes by it as well. Going back takes the row's own number away, and only when it
        has none, the one that is noted for every search."""
        before, notes = saved.all(), saved.noted()
        saved.power(told.ids, amps=told.amps, volts=told.volts, main=told.main)
        for s in (s for s in before if s["id"] in told.ids and s["building"]):
            if s["whose"] == "suite" and not s["space"]:
                continue  # what a suite has of its own says nothing about the building
            saved.power([s["id"]], whose=None)
            its, note = "main" if s["space"] else "amps", notes.get(records.spot(s["lon"], s["lat"]))
            if amps := getattr(told, its):
                write_down([Known(lon=s["lon"], lat=s["lat"], amps=amps, volts=told.volts)])
            elif not s[its]:
                strike(s["lon"], s["lat"])
            elif note and note["volts"] != service.VOLTS:
                saved.power([s["id"]], volts=note["volts"])  # it goes by the note again
        return saved.all()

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
