"""Thread-safe SQLite WAL connection management and auto-seeding."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from autodeal_agent.config import get_settings

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    """Resolve the SQLite database path from argument or active Settings."""
    raw = db_path if db_path is not None else get_settings().autodeal_db_path
    path = Path(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def get_db_connection(db_path: str | Path | None = None) -> Generator[sqlite3.Connection]:
    """Yield a SQLite connection configured with WAL mode and Row factory."""
    path = resolve_db_path(db_path)
    conn = sqlite3.connect(str(path), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> Path:
    """Initialize schema tables and indexes if they do not exist."""
    path = resolve_db_path(db_path)
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_db_connection(path) as conn:
        conn.executescript(schema_sql)
    return path


def ensure_seeded_db(db_path: str | Path | None = None) -> Path:
    """Ensure the SQLite database exists and contains synthetic seed data."""
    path = init_db(db_path)
    with get_db_connection(path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM vehicles").fetchone()
        count = int(row["cnt"]) if row else 0
    if count == 0:
        from autodeal_agent.db.seeder import seed_synthetic_inventory

        seed_synthetic_inventory(db_path=path)
    return path
