"""Storage through SQLAlchemy, in SQLite files.

data/sites.db    the national list of sites, built by scripts/build_sites.py and read only in the app
saved.db         the sites a person saved, in their own folder, so an update to the app keeps them
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    create_engine,
    delete,
    event,
    insert,
    inspect,
    select,
    text,
)

ROOT = Path(__file__).resolve().parents[1]
SITES_DB = ROOT / "data" / "sites.db"

national = MetaData()
sites = Table(
    "sites",
    national,
    Column("id", Integer, primary_key=True),  # made from the coordinates, so it survives a rebuild
    Column("name", String),
    Column("state", String, index=True),
    Column("county", String),
    Column("lon", Float),
    Column("lat", Float),
    Column("acres", Float),  # the clear square of open land found there
    Column("slope", Float),  # percent
    Column("cover", String),  # what grew there in 2021
    Column("industrial_mi", Float),  # to land already used for industry
    Column("cents", Float),  # industrial power price
    Column("highway_mi", Float),
    Column("rail_mi", Float),
    Column("people", Integer),  # factory jobs in the counties within a drive
    Column("flood", String),
    Column("zoning", String),  # set only where a map says it's a problem
    Column("record", Integer),  # share of nearby land it beats in the site model
    Column("grid", JSON),  # what poprocks/power.py reads
    Column("ground", LargeBinary),  # land cover and height around it, for the blueprint
)

personal = MetaData()
saved = Table(
    "saved",
    personal,
    Column("id", Integer, primary_key=True),
    Column("saved_at", DateTime(timezone=True)),
    Column("name", String),
    Column("lon", Float),
    Column("lat", Float),
    Column("site", Integer),
    Column("kind", String),
    Column("sqft", Integer),
    Column("mw", Float),
    Column("own_mw", Boolean),
    Column("score", Integer),
    Column("level", String),
    Column("building", Boolean),
    Column("amps", Float),
    Column("volts", Float),
    Column("space", Integer),  # the square feet a tenant would take, when it isn't the whole building
    Column("main", Float),  # the amps of the whole building, when someone who takes part of it knows them
)


def own_folder() -> Path:
    """Where this person's own file lives. POP_ROCKS_HOME moves it, which the tests use."""
    if home := os.environ.get("POP_ROCKS_HOME"):
        return Path(home)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Pop Rocks"
    return Path.home() / ".pop-rocks"


def open_db(path: Path, tables: MetaData):
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    # Big pages pack the ground pictures much tighter. It only takes hold on a new file.
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA page_size = 32768"))
    tables.create_all(engine)
    return engine


def site_id(lon: float, lat: float) -> int:
    return round(lat * 1000) * 1_000_000 + round(-lon * 1000)


def load_sites(path: Path = SITES_DB) -> list[dict]:
    """Every site without its ground picture, which is only read when one is opened."""
    if not path.exists():
        return []
    cols = [c for c in sites.c if c.name != "ground"]
    with open_db(path, national).connect() as conn:
        return [dict(r) for r in conn.execute(select(*cols)).mappings()]


def load_ground(site_id: int, path: Path = SITES_DB) -> bytes | None:
    with open_db(path, national).connect() as conn:
        return conn.execute(select(sites.c.ground).where(sites.c.id == site_id)).scalar()


class Saved:
    def __init__(self):
        self.engine = open_db(own_folder() / "saved.db", personal)
        # A list from before a column was added gets it now
        have = {c["name"] for c in inspect(self.engine).get_columns("saved")}
        with self.engine.begin() as conn:
            for c in saved.columns:
                if c.name not in have:
                    conn.execute(text(f'ALTER TABLE saved ADD COLUMN "{c.name}" {c.type.compile(self.engine.dialect)}'))

    def all(self) -> list[dict]:
        with self.engine.connect() as conn:
            rows = conn.execute(select(saved).order_by(saved.c.id.desc())).mappings()
            return [{**r, "saved_at": r["saved_at"].isoformat()} for r in rows]

    def add(self, **row) -> int:
        with self.engine.begin() as conn:
            return conn.execute(insert(saved).values(saved_at=datetime.now(timezone.utc), **row)).inserted_primary_key[
                0
            ]

    def remove(self, saved_id: int) -> None:
        with self.engine.begin() as conn:
            conn.execute(delete(saved).where(saved.c.id == saved_id))
