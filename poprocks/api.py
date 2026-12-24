"""The local web API the app talks to, and the built app itself. Everything is JSON."""
from __future__ import annotations

import csv
import io
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from poprocks import db, plants
from poprocks.atlas import APP_DATA
from poprocks.engine import Engine, NotCovered
from poprocks.sources import WAIT

WEB = Path(__file__).resolve().parents[1] / "web" / "dist"


class Save(BaseModel):
    name: str
    lon: float
    lat: float
    site: int | None = None
    kind: str
    sqft: int
    mw: float
    score: int
    level: str


def create(web: Path = WEB) -> FastAPI:
    engine, saved = Engine(), db.Saved()

    @asynccontextmanager
    async def life(_app):
        threading.Thread(target=engine.warm, daemon=True).start()
        yield

    app = FastAPI(title="Pop Rocks", lifespan=life)
    app.add_middleware(GZipMiddleware, minimum_size=2000)

    @app.get("/api/start")
    def start():
        """What the first screen needs: the problem, the kinds of plant, the states."""
        return {"wait": WAIT, "plants": plants.catalog(), "default": plants.DEFAULT, "min_sqft": plants.MIN_SQFT, "max_sqft": plants.MAX_SQFT,
                "systems": plants.SYSTEMS, "sites": len(engine.sites), "states": [{"id": s["id"], "name": s["name"]} for s in sorted(engine.places.states, key=lambda s: s["name"])]}

    @app.get("/api/scout")
    def scout(kind: str | None = None, sqft: int | None = None, mw: float | None = None, state: str | None = None, lon: float | None = None, lat: float | None = None):
        return engine.scout(kind, sqft, mw, state, (lon, lat) if lon is not None and lat is not None else None)

    @app.get("/api/scout.csv")
    def scout_csv(kind: str | None = None, sqft: int | None = None, mw: float | None = None, state: str | None = None, lon: float | None = None, lat: float | None = None):
        found = scout(kind, sqft, mw, state, lon, lat)
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Rank", "Place", "County", "Latitude", "Longitude", "Score", "Can the grid feed it", "Why", "Power asked for (MW)", "Open acres", "Power price (cents per kWh)", "Miles to supply", "Supply voltage (kV)"])
        for i, p in enumerate(found["picks"], 1):
            w.writerow([i, p["name"], p["county"], p["lat"], p["lon"], p["score"], p["label"], p["why"], found["mw"], p["acres"], p["cents"], p["supply_mi"], p["supply_kv"]])
        return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="pop-rocks-sites.csv"'})

    @app.get("/api/site")
    def site(id: int | None = None, lon: float | None = None, lat: float | None = None, kind: str | None = None, sqft: int | None = None, mw: float | None = None):
        if id is None and (lon is None or lat is None):
            raise HTTPException(422, "Give a site id, or a longitude and latitude.")
        try:
            return engine.site(kind, sqft, mw, id, lon, lat)
        except KeyError:
            raise HTTPException(404, "That site isn't on the list any more. Run the search again.")
        except NotCovered as e:
            raise HTTPException(404, str(e))

    @app.get("/api/search")
    def search(q: str = Query("", max_length=120)):
        return engine.places.search(q)

    @app.get("/api/saved")
    def list_saved():
        return saved.all()

    @app.post("/api/saved")
    def save(row: Save):
        saved.add(**row.model_dump())
        return saved.all()

    @app.delete("/api/saved/{saved_id}")
    def forget(saved_id: int):
        saved.remove(saved_id)
        return saved.all()

    app.mount("/map", StaticFiles(directory=APP_DATA / "map"), name="map")
    if web.exists():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app
