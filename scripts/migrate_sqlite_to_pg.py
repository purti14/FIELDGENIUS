r"""Non-destructive one-time migrator: local SQLite -> Supabase PostgreSQL.

Reads local `instance/fieldgenius.db` in strictly READ-ONLY mode and idempotently
copies workspaces, assets, inspections, and knowledge_entries into `DATABASE_URL`
while preserving IDs, client_uuids, previous_inspection_id links, translations,
and resetting PostgreSQL identity sequences safely.

Usage:
    # Ensure DATABASE_URL is set in .env or environment
    .\.venv\Scripts\python.exe scripts/migrate_sqlite_to_pg.py --workspace-id 1
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import Config
from database.db import connect_db
from database.migrate import run_migrations


def migrate_sqlite_to_postgres(
    sqlite_path: Path,
    target_workspace_id: int | None = None,
) -> dict[str, int]:
    """Copy all records from local SQLite into configured PostgreSQL DATABASE_URL."""
    if not Config.is_postgres():
        raise RuntimeError("DATABASE_URL must point to PostgreSQL before running this migrator.")
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {sqlite_path}")

    run_migrations()

    src = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    dst = connect_db()

    copied = {"assets": 0, "inspections": 0, "knowledge_entries": 0}
    try:
        # 1. Assets
        for row in src.execute("SELECT * FROM assets ORDER BY id ASC").fetchall():
            r = dict(row)
            ws_id = target_workspace_id if target_workspace_id is not None else r.get("workspace_id")
            exists = dst.execute("SELECT id FROM assets WHERE id = ?", (r["id"],)).fetchone()
            if exists:
                continue
            dst.execute(
                """
                INSERT INTO assets
                    (id, workspace_id, asset_tag, name, category, location, manufacturer, model_number, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    r["id"],
                    ws_id,
                    r["asset_tag"],
                    r["name"],
                    r["category"],
                    r.get("location", ""),
                    r.get("manufacturer", ""),
                    r.get("model_number", ""),
                    r.get("notes", ""),
                    r["created_at"],
                ),
            )
            copied["assets"] += 1

        # 2. Inspections (ordered by id ASC so previous_inspection_id FKs resolve cleanly)
        for row in src.execute("SELECT * FROM inspections ORDER BY id ASC").fetchall():
            r = dict(row)
            ws_id = target_workspace_id if target_workspace_id is not None else r.get("workspace_id")
            exists = dst.execute(
                "SELECT id FROM inspections WHERE client_uuid = ?", (r["client_uuid"],)
            ).fetchone()
            if exists:
                continue
            dst.execute(
                """
                INSERT INTO inspections (
                    id, workspace_id, created_by_user_id, client_uuid, asset_id, asset_tag,
                    inspector_name, captured_at, synced_at, sync_status, created_offline,
                    image_path, annotated_image_path, comparison_diff_path, previous_inspection_id,
                    audio_path, audio_mime_type, ocr_text, ocr_language, observation_language,
                    voice_transcript, manual_notes, translated_notes_json,
                    local_cv_indicators_json, local_model_predictions_json, gemini_observations_json,
                    inspector_assessment, corrective_action, is_sample, created_at
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?
                )
                """,
                (
                    r["id"],
                    ws_id,
                    r.get("created_by_user_id"),
                    r["client_uuid"],
                    r.get("asset_id"),
                    r.get("asset_tag", ""),
                    r.get("inspector_name", "Field Technician"),
                    r["captured_at"],
                    r.get("synced_at"),
                    r.get("sync_status", "synced"),
                    int(r.get("created_offline", 0)),
                    r.get("image_path", ""),
                    r.get("annotated_image_path", ""),
                    r.get("comparison_diff_path", ""),
                    r.get("previous_inspection_id"),
                    r.get("audio_path", ""),
                    r.get("audio_mime_type", ""),
                    r.get("ocr_text", ""),
                    r.get("ocr_language", "eng"),
                    r.get("observation_language", "en"),
                    r.get("voice_transcript", ""),
                    r.get("manual_notes", ""),
                    r.get("translated_notes_json"),
                    r.get("local_cv_indicators_json"),
                    r.get("local_model_predictions_json"),
                    r.get("gemini_observations_json"),
                    r.get("inspector_assessment", "monitor"),
                    r.get("corrective_action", ""),
                    int(r.get("is_sample", 0)),
                    r["created_at"],
                ),
            )
            copied["inspections"] += 1

        # 3. Knowledge Playbooks (PostgreSQL search_tsv is generated automatically)
        for row in src.execute("SELECT * FROM knowledge_entries ORDER BY id ASC").fetchall():
            r = dict(row)
            ws_id = target_workspace_id if target_workspace_id is not None else r.get("workspace_id")
            exists = dst.execute("SELECT id FROM knowledge_entries WHERE id = ?", (r["id"],)).fetchone()
            if exists:
                continue
            dst.execute(
                """
                INSERT INTO knowledge_entries (
                    id, workspace_id, created_by_user_id, title, asset_category, asset_tag,
                    symptom_keywords, probable_cause, recommended_action, safety_precautions,
                    source, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    r["id"],
                    ws_id,
                    r.get("created_by_user_id"),
                    r["title"],
                    r.get("asset_category", ""),
                    r.get("asset_tag", ""),
                    r["symptom_keywords"],
                    r["probable_cause"],
                    r["recommended_action"],
                    r.get("safety_precautions", ""),
                    r.get("source", "field_playbook"),
                    r["created_at"],
                ),
            )
            copied["knowledge_entries"] += 1

        # 4. Advance PostgreSQL identity sequences cleanly above max(id)
        for tbl in ("workspaces", "users", "assets", "inspections", "knowledge_entries"):
            dst.execute(
                f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), COALESCE((SELECT MAX(id) FROM {tbl}), 1), true)"
            )

        dst.commit()
        return copied
    except Exception:
        dst.rollback()
        raise
    finally:
        src.close()
        dst.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate local SQLite records to Supabase PostgreSQL.")
    parser.add_argument("--sqlite", default=str(Config.DATABASE_PATH), help="Path to source SQLite DB.")
    parser.add_argument("--workspace-id", type=int, default=None, help="Optional target workspace ID.")
    args = parser.parse_args()
    result = migrate_sqlite_to_postgres(Path(args.sqlite), args.workspace_id)
    print("SQLite -> PostgreSQL migration complete:", result)
