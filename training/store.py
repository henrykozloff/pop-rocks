"""Where the training table and the log of model runs live, through SQLAlchemy. SQLite by default, so it works with no setup.

Set POP_ROCKS_DB to any SQLAlchemy URL to use Postgres instead, for example
POP_ROCKS_DB=postgresql+psycopg://user:pass@localhost:5432/poprocks
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import JSON, Column, DateTime, Float, Integer, MetaData, String, Table, create_engine, insert, select

HERE = Path(__file__).resolve().parent
DEFAULT_URL = f"sqlite:///{HERE / 'data' / 'poprocks.db'}"

metadata = MetaData()
model_runs = Table(
    "model_runs",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("trained_at", DateTime(timezone=True)),
    Column("positives", Integer),
    Column("background", Integer),
    Column("auc_model", Float),
    Column("auc_rules", Float),
    Column("params", JSON),
    Column("notes", String),
)


def engine():
    url = os.environ.get("POP_ROCKS_DB", DEFAULT_URL)
    if url.startswith("sqlite:///"):
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    eng = create_engine(url)
    metadata.create_all(eng)
    return eng


def save_sites(df: pd.DataFrame) -> None:
    df.to_sql("training_sites", engine(), if_exists="replace", index=False)


def load_sites() -> pd.DataFrame:
    return pd.read_sql("select * from training_sites", engine())


def log_run(**row) -> None:
    with engine().begin() as conn:
        conn.execute(insert(model_runs).values(trained_at=datetime.now(timezone.utc), **row))


def runs() -> pd.DataFrame:
    with engine().connect() as conn:
        rows = conn.execute(select(model_runs).order_by(model_runs.c.id.desc())).mappings().all()
    df = pd.DataFrame(rows)
    if "params" in df:
        df["params"] = df["params"].map(lambda p: json.dumps(p) if not isinstance(p, str) else p)
    return df
