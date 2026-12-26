"""Storage through SQLAlchemy, in SQLite files.

data/sites.db    the national list of sites, built by scripts/build_sites.py and read only in the app
saved.db         the sites a person saved and the amps they noted, in their own folder, so an update to the app keeps them
"""

from __future__ import annotations

import os
import sys
from contextlib import contextmanager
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
    URL,
    create_engine,
    delete,
    event,
    insert,
    inspect,
    select,
    text,
    update,
)
from sqlalchemy.exc import DatabaseError, OperationalError
from sqlalchemy.pool import StaticPool

from poprocks.records import spot
from poprocks.service import VOLTS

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
    Column("whose", String),  # "suite" or "other" when those amps may not be this building's, see `roster.whose`
    Column("suite", String),  # what a broker's list calls the space
    Column("note", String),  # whatever they want to remember, like what the owner said
)


# The amps they know a building has, off its plate, a flyer or a list. Every search starts from these
noted = Table(
    "noted",
    personal,
    Column("spot", String, primary_key=True),  # the building's middle, the way `records.spot` says it
    Column("amps", Float),
    Column("volts", Float),
    Column(
        "source", String
    ),  # "listing" or "list", when they didn't type it. Never words out of one, which name people
    Column("day", String),  # when, like 2026-12-26
)


def own_folder() -> Path:
    """Where this person's own file lives. POP_ROCKS_HOME moves it, which the tests use."""
    if home := os.environ.get("POP_ROCKS_HOME"):
        return Path(home)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Pop Rocks"
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"]) / "Pop Rocks"
    return Path.home() / ".pop-rocks"


LOG = own_folder() / "poprocks.log"


def connect(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(path)), connect_args={"check_same_thread": False})
    # Big pages pack the ground pictures much tighter. It only takes hold on a new file.
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA page_size = 32768"))
    return engine


def open_db(path: Path, tables: MetaData):
    engine = connect(path)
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


class Unsaved(Exception):
    """The saved list couldn't be changed, in words for the person who tried."""


class Saved:
    """The list a person keeps. The app opens even when their file can't be, and then `trouble` says so."""

    def __init__(self):
        path, self.trouble = own_folder() / "saved.db", ""
        try:
            self._start(path)
        except (OSError, OperationalError):
            self.engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
            personal.create_all(self.engine)
            self.trouble = (
                f"Pop Rocks can't use {path} right now. What you saved before isn't shown, and what you save now is "
                "gone when you quit."
            )
        else:
            if old := sorted(path.parent.glob("saved-unreadable-*.db")):
                self.trouble = (
                    f"Your earlier list couldn't be read, so this is a new one. The old one is still at {old[-1]}."
                )

    def _start(self, path: Path) -> None:
        """Opens the file, or puts it aside for a new one when what is in it is no list."""
        try:
            return self._open(path)
        except (OSError, OperationalError):
            raise  # nothing says the file itself is bad: it can be busy, or out of reach
        except Exception:
            pass
        self.engine.dispose()  # Windows won't rename a file that is still open
        path.rename(path.with_name(f"saved-unreadable-{datetime.now():%Y-%m-%d-%H%M%S}.db"))
        self._open(path)

    def _open(self, path: Path) -> None:
        self.engine = connect(path)
        personal.create_all(self.engine)
        # A list from before a column was added gets it now
        have = {c["name"] for c in inspect(self.engine).get_columns("saved")}
        with self.engine.begin() as conn:
            for c in saved.columns:
                if c.name not in have:
                    conn.execute(text(f'ALTER TABLE saved ADD COLUMN "{c.name}" {c.type.compile(self.engine.dialect)}'))
            if "whose" not in have:  # nobody knew the size of these
                alone = saved.c.suite.is_not(None) & saved.c.space.is_(None)
                conn.execute(update(saved).where(alone).values(whose="suite"))
        self.all(), self.noted()  # a file that was cut short only shows it when every row is read

    def all(self) -> list[dict]:
        with self.engine.connect() as conn:
            rows = conn.execute(select(saved).order_by(saved.c.id.desc())).mappings()
            return [{**r, "saved_at": r["saved_at"].isoformat()} for r in rows]

    @contextmanager
    def _change(self):
        try:
            with self.engine.begin() as conn:
                yield conn
        except DatabaseError as e:
            raise Unsaved(
                "Pop Rocks couldn't change your saved list. Check that the disk has room and that you can write to "
                f"{own_folder()}."
            ) from e

    def add(self, **row) -> int:
        with self._change() as conn:
            now = datetime.now(timezone.utc)
            return conn.execute(insert(saved).values(saved_at=now, **row)).inserted_primary_key[0]

    def remove(self, saved_id: int) -> None:
        with self._change() as conn:
            conn.execute(delete(saved).where(saved.c.id == saved_id))

    def note(self, ids: list[int], words: str) -> None:
        with self._change() as conn:
            conn.execute(update(saved).where(saved.c.id.in_(ids)).values(note=words))

    def noted(self) -> dict[str, dict]:
        """The amps they noted, by the spot of the building, the newest first."""
        with self.engine.connect() as conn:
            rows = [
                dict(r) for r in conn.execute(select(noted).order_by(noted.c.day.desc(), text("rowid DESC"))).mappings()
            ]
        return {r.pop("spot"): r for r in rows}

    def jot(self, rows: dict[str, dict]) -> None:
        """Notes the amps of some buildings, by their spot. The newest number wins, so what was typed for the whole of a
        saved building before goes, and it starts from the note like everywhere else."""
        with self._change() as conn:
            for s in self._at(conn, rows):
                new = rows[spot(s["lon"], s["lat"])]
                told = {"main": None} if s["space"] else {"amps": None, "whose": None}
                if not s["space"] or not s["amps"]:  # else the volts are those of the space's own amps
                    told["volts"] = new["volts"] if new["volts"] != VOLTS else None
                conn.execute(update(saved).where(saved.c.id == s["id"]).values(**told))
            conn.execute(delete(noted).where(noted.c.spot.in_(rows)))
            conn.execute(insert(noted), [{"spot": at, **r} for at, r in rows.items()])

    def strike(self, spots: list[str]) -> None:
        """Takes the notes of some buildings back. A saved one that only had its volts from there is a guess again."""
        was = self.noted()
        with self._change() as conn:
            for s in self._at(conn, spots):
                new = was.get(spot(s["lon"], s["lat"]))
                if new and s["volts"] == new["volts"] and not s["amps"] and not s["main"]:
                    conn.execute(update(saved).where(saved.c.id == s["id"]).values(volts=None))
            conn.execute(delete(noted).where(noted.c.spot.in_(spots)))

    @staticmethod
    def _at(conn, spots) -> list:
        """The saved buildings at some spots, without the suites of no known size, whose amps are only their own."""
        rows = conn.execute(select(saved).where(saved.c.building)).mappings().all()
        return [s for s in rows if spot(s["lon"], s["lat"]) in spots and (s["space"] or s["whose"] != "suite")]

    def power(self, ids: list[int], **said) -> None:
        with self._change() as conn:
            conn.execute(update(saved).where(saved.c.id.in_(ids)).values(**said))
