"""Dual-backend database layer: Local SQLite (offline-first) + Supabase PostgreSQL.

Design guarantees:
- When `DATABASE_URL` is unset, FIELDGENIUS uses local SQLite (`instance/fieldgenius.db`)
  with FTS5 and zero cloud dependencies — preserving 100% existing offline behavior.
- When `DATABASE_URL` is set (`postgresql://...`), FIELDGENIUS connects to PostgreSQL
  using `psycopg` (`prepare_threshold=None` for Supavisor transaction pooler safety),
  translates `?` placeholders cleanly outside string literals, and returns `CompatRow`
  objects supporting BOTH `row["col"]` and `row[0]` indexing identically to `sqlite3.Row`.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Optional, Sequence

from flask import g

from config import Config

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

# Non-destructive column additions for existing local SQLite databases
INSPECTION_MIGRATIONS = (
    ("ocr_language", "TEXT NOT NULL DEFAULT 'eng'"),
    ("observation_language", "TEXT NOT NULL DEFAULT 'en'"),
    ("translated_notes_json", "TEXT"),
    ("corrective_action", "TEXT DEFAULT ''"),
    ("is_sample", "INTEGER NOT NULL DEFAULT 0"),
    ("workspace_id", "INTEGER"),
    ("created_by_user_id", "INTEGER"),
)

ASSET_MIGRATIONS = (
    ("workspace_id", "INTEGER"),
)

KNOWLEDGE_MIGRATIONS = (
    ("workspace_id", "INTEGER"),
    ("created_by_user_id", "INTEGER"),
)


class CompatRow(dict):
    """Dict-based row that also supports integer indexing (row[0]) like sqlite3.Row."""

    def __init__(self, columns: Sequence[str], values: Sequence[Any]):
        super().__init__(zip(columns, values))
        self._values = tuple(values)

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


def _compat_row_factory(cursor: Any):
    """psycopg row factory producing CompatRow instances."""
    cols = [d.name for d in (cursor.description or [])]

    def make_row(values: Sequence[Any]) -> CompatRow:
        return CompatRow(cols, values)

    return make_row


def translate_qmarks_to_pg(sql: str) -> str:
    """Translate SQLite `?` placeholders into PostgreSQL `%s` outside SQL string literals."""
    out: list[str] = []
    in_single = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_single and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_single = not in_single
        elif ch == "?" and not in_single:
            out.append("%s")
        elif ch == "%" and not in_single:
            # Escape literal percent signs (e.g., LIKE or TO_CHAR) for psycopg
            out.append("%%")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class DBConnection:
    """Unified connection wrapper over sqlite3 or psycopg PostgreSQL."""

    def __init__(self, raw_conn: Any, is_postgres: bool):
        self._conn = raw_conn
        self.is_postgres = is_postgres

    def execute(self, sql: str, params: Sequence[Any] = ()) -> Any:
        if self.is_postgres:
            pg_sql = translate_qmarks_to_pg(sql)
            cur = self._conn.cursor()
            cur.execute(pg_sql, tuple(params) if params else None)
            return cur
        return self._conn.execute(sql, params)

    def executescript(self, sql_script: str) -> None:
        if self.is_postgres:
            with self._conn.cursor() as cur:
                cur.execute(sql_script)
        else:
            self._conn.executescript(sql_script)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def insert_returning_id(conn: DBConnection, sql: str, params: Sequence[Any] = ()) -> int:
    """Execute an INSERT statement and return the generated integer primary key."""
    if conn.is_postgres:
        clean_sql = sql.rstrip().rstrip(";")
        if "RETURNING" not in clean_sql.upper():
            clean_sql = f"{clean_sql} RETURNING id"
        row = conn.execute(clean_sql, params).fetchone()
        return int(row["id"])
    cursor = conn.execute(sql, params)
    return int(cursor.lastrowid)


def _normalize_pg_url(url: str) -> str:
    """Ensure postgres:// URLs use postgresql:// and enforce sslmode=require for cloud DBs."""
    normalized = url
    if normalized.startswith("postgres://"):
        normalized = "postgresql://" + normalized[len("postgres://") :]
    if "sslmode=" not in normalized and "localhost" not in normalized and "127.0.0.1" not in normalized:
        sep = "&" if "?" in normalized else "?"
        normalized = f"{normalized}{sep}sslmode=require"
    return normalized


def connect_db(db_path: Optional[Path] = None) -> DBConnection:
    """Open a SQLite or PostgreSQL connection based on Config.DATABASE_URL."""
    if Config.is_postgres() and db_path is None:
        import psycopg

        pg_url = _normalize_pg_url(Config.DATABASE_URL)
        raw = psycopg.connect(
            pg_url,
            row_factory=_compat_row_factory,
            prepare_threshold=None,  # Required for Supabase Supavisor transaction pooler
            connect_timeout=15,
        )
        return DBConnection(raw, is_postgres=True)

    target = Path(db_path) if db_path else Config.DATABASE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    raw_sqlite = sqlite3.connect(str(target))
    raw_sqlite.row_factory = sqlite3.Row
    raw_sqlite.execute("PRAGMA foreign_keys = ON;")
    return DBConnection(raw_sqlite, is_postgres=False)


def get_db() -> DBConnection:
    """Get or create a request-scoped database connection."""
    if "db" not in g:
        g.db = connect_db()
    return g.db


def close_db(_error: Optional[BaseException] = None) -> None:
    """Close request-scoped database connection at teardown."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _apply_sqlite_migrations(conn: DBConnection) -> None:
    """Add newly introduced columns and auth tables to existing SQLite DBs without data loss."""
    table_migrations = (
        ("inspections", INSPECTION_MIGRATIONS),
        ("assets", ASSET_MIGRATIONS),
        ("knowledge_entries", KNOWLEDGE_MIGRATIONS),
    )
    for table_name, cols in table_migrations:
        existing_cols = {
            row["name"]
            for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        }
        for col_name, col_def in cols:
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")

    # Auth & multi-user workspace tables (created idempotently; existing rows preserved)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS workspaces (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            invite_code TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL DEFAULT 'Field Technician',
            role TEXT NOT NULL DEFAULT 'technician',
            workspace_id INTEGER REFERENCES workspaces(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        );

        CREATE INDEX IF NOT EXISTS idx_assets_workspace ON assets(workspace_id);
        CREATE INDEX IF NOT EXISTS idx_inspections_workspace ON inspections(workspace_id);
        CREATE INDEX IF NOT EXISTS idx_knowledge_workspace ON knowledge_entries(workspace_id);
        """
    )


def init_db(db_path: Optional[Path] = None) -> Path | str:
    """Initialize SQLite schema or run versioned PostgreSQL migrations idempotently."""
    if Config.is_postgres() and db_path is None:
        from database.migrate import run_migrations

        run_migrations()
        return "postgresql"

    target = Path(db_path) if db_path else Config.DATABASE_PATH
    conn = connect_db(target)
    try:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        _apply_sqlite_migrations(conn)
        conn.commit()
    finally:
        conn.close()
    return target
