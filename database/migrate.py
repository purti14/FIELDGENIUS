"""Versioned database migration runner for FIELDGENIUS (SQLite + PostgreSQL).

Usage:
    python -m database.migrate                 # Apply all pending migrations idempotently
    python -m database.migrate --rollback 001  # Roll back a specific PostgreSQL version
"""

from __future__ import annotations

import argparse
from pathlib import Path

from config import Config
from database.db import connect_db, init_db

PG_MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations" / "pg"
PG_ADVISORY_LOCK_KEY = 742019


def run_migrations() -> list[str]:
    """Apply pending migrations safely across SQLite or PostgreSQL."""
    if not Config.is_postgres():
        init_db()
        return ["sqlite:non_destructive_ok"]

    applied_now: list[str] = []
    conn = connect_db()
    try:
        # Serialize concurrent Render deploy / worker startups safely
        conn.execute("SELECT pg_advisory_lock(?)", (PG_ADVISORY_LOCK_KEY,))
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT TO_CHAR(NOW() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
            )
            """
        )
        conn.commit()

        existing = {
            row["version"]
            for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
        }

        up_files = sorted(PG_MIGRATIONS_DIR.glob("*_up.sql"))
        for sql_file in up_files:
            version = sql_file.name.replace("_up.sql", "")
            if version in existing:
                continue
            sql_text = sql_file.read_text(encoding="utf-8")
            conn.executescript(sql_text)
            conn.execute(
                "INSERT INTO schema_migrations (version) VALUES (?)",
                (version,),
            )
            conn.commit()
            applied_now.append(version)

        conn.execute("SELECT pg_advisory_unlock(?)", (PG_ADVISORY_LOCK_KEY,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return applied_now


def rollback_migration(version_prefix: str) -> str:
    """Execute a matching PostgreSQL *_down.sql rollback script."""
    if not Config.is_postgres():
        raise RuntimeError("Versioned SQL rollback is only applicable to PostgreSQL DATABASE_URL.")

    matches = sorted(PG_MIGRATIONS_DIR.glob(f"{version_prefix}*_down.sql"))
    if not matches:
        raise FileNotFoundError(f"No rollback script matching '{version_prefix}*_down.sql'.")

    down_file = matches[-1]
    version = down_file.name.replace("_down.sql", "")
    conn = connect_db()
    try:
        conn.executescript(down_file.read_text(encoding="utf-8"))
        conn.execute("DELETE FROM schema_migrations WHERE version = ?", (version,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return version


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run FIELDGENIUS database migrations.")
    parser.add_argument("--rollback", default="", help="Optional migration prefix to roll back (PG only).")
    args = parser.parse_args()

    if args.rollback:
        rolled = rollback_migration(args.rollback)
        print(f"Rolled back PostgreSQL migration: {rolled}")
    else:
        done = run_migrations()
        if done:
            print(f"Applied migrations: {', '.join(done)}")
        else:
            print("Database schema is already up to date.")
