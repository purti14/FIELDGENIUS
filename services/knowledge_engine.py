"""Industrial Knowledge Memory retrieval & full-text search service (SQLite FTS5 + PostgreSQL GIN).

Connects Component IDs, chronological inspection records (photographs, original-language
observations, audio recordings, OpenCV indicators, technician decisions, corrective
actions), previous-vs-current comparisons, and maintenance playbooks — strictly scoped
by workspace when multi-user authentication is active.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from database.db import DBConnection, insert_returning_id


def _safe_json_loads(raw: str | None, default: Any = None) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _media_url(relative_path: str | None) -> str:
    if not relative_path:
        return ""
    clean = str(relative_path).replace("\\", "/").lstrip("/")
    return f"/uploads/{clean}"


def serialize_inspection_row(row: Any) -> dict[str, Any]:
    """Convert an inspections DB row into a structured API dictionary."""
    data = dict(row)
    translated = _safe_json_loads(data.get("translated_notes_json"), {})
    local_cv = _safe_json_loads(data.get("local_cv_indicators_json"), None)
    local_model = _safe_json_loads(data.get("local_model_predictions_json"), None)
    gemini_obs = _safe_json_loads(data.get("gemini_observations_json"), None)

    has_audio = bool(data.get("audio_path"))
    has_manual = bool((data.get("manual_notes") or "").strip())
    has_transcript = bool((data.get("voice_transcript") or "").strip())
    has_translations = bool(isinstance(translated, dict) and len(translated) > 0)

    return {
        "id": data["id"],
        "workspace_id": data.get("workspace_id"),
        "client_uuid": data["client_uuid"],
        "asset_id": data.get("asset_id"),
        "asset_tag": data.get("asset_tag", ""),
        "inspector_name": data.get("inspector_name", "Field Technician"),
        "captured_at": data["captured_at"],
        "synced_at": data.get("synced_at"),
        "sync_status": data.get("sync_status", "synced"),
        "created_offline": bool(data.get("created_offline", 0)),
        "previous_inspection_id": data.get("previous_inspection_id"),
        "image_url": _media_url(data.get("image_path")),
        "annotated_image_url": _media_url(data.get("annotated_image_path")),
        "comparison_diff_url": _media_url(data.get("comparison_diff_path")),
        "audio_url": _media_url(data.get("audio_path")),
        "audio_mime_type": data.get("audio_mime_type", ""),
        "ocr_text": data.get("ocr_text", ""),
        "ocr_language": data.get("ocr_language", "eng"),
        "observation_language": data.get("observation_language", "en"),
        "voice_transcript": data.get("voice_transcript", ""),
        "manual_notes": data.get("manual_notes", ""),
        "translated_notes": translated if isinstance(translated, dict) else {},
        "observation_provenance": {
            "audio_recorded": has_audio,
            "transcribed": has_transcript and has_audio,
            "manual_text": has_manual,
            "translated": has_translations,
        },
        "local_cv_indicators": local_cv,
        "local_model_predictions": local_model,
        "gemini_observations": gemini_obs,
        "inspector_assessment": data.get("inspector_assessment", "pending_review"),
        "corrective_action": data.get("corrective_action", ""),
        "is_sample": bool(data.get("is_sample", 0)),
        "created_at": data.get("created_at"),
    }


def _tokenize_search_query(raw_query: str) -> list[str]:
    tokens = re.findall(r"[A-Za-z0-9\u0900-\u097F_-]{2,}", raw_query or "")
    return list(dict.fromkeys(tokens))[:8]


def _sanitize_fts_query(raw_query: str) -> str:
    """Turn free-text input into a safe SQLite FTS5 OR prefix query."""
    unique = _tokenize_search_query(raw_query)
    if not unique:
        return ""
    return " OR ".join(f'"{tok}"*' for tok in unique)


def _sanitize_pg_tsquery(raw_query: str) -> str:
    """Turn free-text input into a safe PostgreSQL simple OR prefix tsquery."""
    unique = [re.sub(r"[^A-Za-z0-9\u0900-\u097F]+", "", t) for t in _tokenize_search_query(raw_query)]
    clean = [t for t in unique if len(t) >= 2]
    if not clean:
        return ""
    return " | ".join(f"{tok}:*" for tok in clean)


def _ws_clause(workspace_id: int | None, alias: str = "") -> tuple[str, tuple[Any, ...]]:
    prefix = f"{alias}." if alias else ""
    if workspace_id is not None:
        return f"{prefix}workspace_id = ?", (workspace_id,)
    return f"{prefix}workspace_id IS NULL", ()


def search_playbooks(
    conn: DBConnection,
    query: str = "",
    asset_tag: str = "",
    limit: int = 10,
    workspace_id: int | None = None,
) -> list[dict[str, Any]]:
    """Query Industrial Knowledge Memory playbooks via SQLite FTS5 or PostgreSQL GIN tsvector."""
    results: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    ws_sql, ws_params = _ws_clause(workspace_id)
    ws_k_sql, ws_k_params = _ws_clause(workspace_id, alias="k")

    normalized_tag = (asset_tag or "").strip().upper()
    if normalized_tag:
        rows = conn.execute(
            f"""
            SELECT id, title, asset_category, asset_tag, symptom_keywords,
                   probable_cause, recommended_action, safety_precautions, source, created_at
            FROM knowledge_entries
            WHERE {ws_sql} AND UPPER(asset_tag) = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (*ws_params, normalized_tag, limit),
        ).fetchall()
        for row in rows:
            if row["id"] not in seen_ids:
                seen_ids.add(row["id"])
                item = dict(row)
                item["match_reason"] = "exact_asset_tag"
                results.append(item)

    if getattr(conn, "is_postgres", False):
        pg_tsq = _sanitize_pg_tsquery(query)
        if pg_tsq:
            try:
                rows = conn.execute(
                    f"""
                    SELECT id, title, asset_category, asset_tag, symptom_keywords,
                           probable_cause, recommended_action, safety_precautions, source, created_at
                    FROM knowledge_entries
                    WHERE {ws_sql} AND search_tsv @@ to_tsquery('simple', ?)
                    ORDER BY ts_rank(search_tsv, to_tsquery('simple', ?)) DESC, id DESC
                    LIMIT ?
                    """,
                    (*ws_params, pg_tsq, pg_tsq, limit),
                ).fetchall()
                for row in rows:
                    if row["id"] not in seen_ids:
                        seen_ids.add(row["id"])
                        item = dict(row)
                        item["match_reason"] = "pg_fulltext_match"
                        results.append(item)
            except Exception:
                pass
    else:
        fts_expr = _sanitize_fts_query(query)
        if fts_expr:
            try:
                rows = conn.execute(
                    f"""
                    SELECT k.id, k.title, k.asset_category, k.asset_tag, k.symptom_keywords,
                           k.probable_cause, k.recommended_action, k.safety_precautions,
                           k.source, k.created_at
                    FROM knowledge_fts f
                    JOIN knowledge_entries k ON k.id = f.rowid
                    WHERE {ws_k_sql} AND knowledge_fts MATCH ?
                    ORDER BY bm25(knowledge_fts)
                    LIMIT ?
                    """,
                    (*ws_k_params, fts_expr, limit),
                ).fetchall()
                for row in rows:
                    if row["id"] not in seen_ids:
                        seen_ids.add(row["id"])
                        item = dict(row)
                        item["match_reason"] = "fts5_keyword_match"
                        results.append(item)
            except sqlite3.OperationalError:
                pass

    if not results and not query and not normalized_tag:
        rows = conn.execute(
            f"""
            SELECT id, title, asset_category, asset_tag, symptom_keywords,
                   probable_cause, recommended_action, safety_precautions, source, created_at
            FROM knowledge_entries
            WHERE {ws_sql}
            ORDER BY id DESC
            LIMIT ?
            """,
            (*ws_params, limit),
        ).fetchall()
        results = [dict(r) for r in rows]

    return results[:limit]


def get_component_memory(
    conn: DBConnection,
    asset_tag: str,
    workspace_id: int | None = None,
) -> dict[str, Any]:
    """Retrieve complete Industrial Knowledge Memory for a specific component."""
    normalized = (asset_tag or "").strip().upper()
    ws_sql, ws_params = _ws_clause(workspace_id)

    asset_row = conn.execute(
        f"""
        SELECT id, asset_tag, name, category, location, manufacturer, model_number, notes, created_at
        FROM assets
        WHERE {ws_sql} AND UPPER(asset_tag) = ?
        """,
        (*ws_params, normalized),
    ).fetchone()

    inspection_rows = conn.execute(
        f"""
        SELECT *
        FROM inspections
        WHERE {ws_sql} AND UPPER(asset_tag) = ?
        ORDER BY captured_at DESC, id DESC
        """,
        (*ws_params, normalized),
    ).fetchall()

    inspections = [serialize_inspection_row(row) for row in inspection_rows]

    comparison = None
    if len(inspections) >= 2:
        current = inspections[0]
        previous = inspections[1]
        cv_comp = None
        if isinstance(current.get("local_cv_indicators"), dict):
            cv_comp = current["local_cv_indicators"].get("comparison_vs_previous")
        comparison = {
            "previous": previous,
            "current": current,
            "diff_image_url": current.get("comparison_diff_url", ""),
            "opencv_comparison": cv_comp,
        }

    query_parts = [normalized]
    if asset_row:
        query_parts.append(asset_row["category"] or "")
    if inspections:
        query_parts.append(inspections[0].get("manual_notes", ""))
        query_parts.append(inspections[0].get("ocr_text", ""))

    playbooks = search_playbooks(
        conn,
        query=" ".join(query_parts),
        asset_tag=normalized,
        limit=6,
        workspace_id=workspace_id,
    )

    return {
        "asset_tag": normalized,
        "asset": dict(asset_row) if asset_row else None,
        "inspection_count": len(inspections),
        "first_inspection": inspections[-1] if inspections else None,
        "previous_inspection": inspections[1] if len(inspections) >= 2 else None,
        "current_inspection": inspections[0] if inspections else None,
        "timeline": inspections,
        "comparison": comparison,
        "playbooks": playbooks,
    }


def add_playbook(
    conn: DBConnection,
    payload: dict[str, Any],
    workspace_id: int | None = None,
    user_id: int | None = None,
) -> dict[str, Any]:
    """Insert a new engineering playbook (auto-indexed by FTS5 or PostgreSQL GIN tsvector)."""
    title = (payload.get("title") or "").strip()
    probable_cause = (payload.get("probable_cause") or "").strip()
    recommended_action = (payload.get("recommended_action") or "").strip()
    if not title or not probable_cause or not recommended_action:
        raise ValueError("title, probable_cause, and recommended_action are required.")

    asset_category = (payload.get("asset_category") or "").strip()
    asset_tag = (payload.get("asset_tag") or "").strip().upper()
    symptom_keywords = (payload.get("symptom_keywords") or title).strip()
    safety_precautions = (payload.get("safety_precautions") or "").strip()
    source = (payload.get("source") or "technician_field_entry").strip()

    new_id = insert_returning_id(
        conn,
        """
        INSERT INTO knowledge_entries
            (workspace_id, created_by_user_id, title, asset_category, asset_tag, symptom_keywords,
             probable_cause, recommended_action, safety_precautions, source)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            workspace_id,
            user_id,
            title,
            asset_category,
            asset_tag,
            symptom_keywords,
            probable_cause,
            recommended_action,
            safety_precautions,
            source,
        ),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM knowledge_entries WHERE id = ?", (new_id,)
    ).fetchone()
    return dict(row)
