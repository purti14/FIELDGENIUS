"""SQLite connection, initialization, and non-destructive migration utilities."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional

from flask import g

from config import Config

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

# Non-destructive column additions for existing databases (preserves all records & FTS5)
INSPECTION_MIGRATIONS = (
    ("ocr_language", "TEXT NOT NULL DEFAULT 'eng'"),
    ("observation_language", "TEXT NOT NULL DEFAULT 'en'"),
    ("translated_notes_json", "TEXT"),
    ("corrective_action", "TEXT DEFAULT ''"),
    ("is_sample", "INTEGER NOT NULL DEFAULT 0"),
)


def connect_db(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Open a SQLite connection with row factory and foreign keys enabled."""
    target = Path(db_path) if db_path else Config.DATABASE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_db() -> sqlite3.Connection:
    """Get or create a request-scoped SQLite connection."""
    if "db" not in g:
        g.db = connect_db()
    return g.db


def close_db(_error: Optional[BaseException] = None) -> None:
    """Close request-scoped SQLite connection at teardown."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _apply_non_destructive_migrations(conn: sqlite3.Connection) -> None:
    """Add any newly introduced columns to existing tables without data loss."""
    existing_cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(inspections)").fetchall()
    }
    for col_name, col_def in INSPECTION_MIGRATIONS:
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE inspections ADD COLUMN {col_name} {col_def}")


def init_db(db_path: Optional[Path] = None) -> Path:
    """Initialize SQLite schema and apply non-destructive migrations idempotently."""
    target = Path(db_path) if db_path else Config.DATABASE_PATH
    conn = connect_db(target)
    try:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        _apply_non_destructive_migrations(conn)
        conn.commit()
    finally:
        conn.close()
    return target
