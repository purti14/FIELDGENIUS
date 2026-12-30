"""Duplicate-safe synchronization API for queued offline inspections."""

from __future__ import annotations

from datetime import datetime, timezone

from flask import Blueprint, jsonify, request

from database.db import get_db
from routes.inspection_api import save_inspection
from services.auth import workspace_filter_sql

sync_bp = Blueprint("sync_api", __name__, url_prefix="/api/sync")


@sync_bp.get("/status")
def sync_status():
    """Return server sync reachability and synced inspection count."""
    db = get_db()
    ws_sql, ws_params = workspace_filter_sql()
    total = db.execute(
        f"SELECT COUNT(*) FROM inspections WHERE {ws_sql}", ws_params
    ).fetchone()[0]
    latest = db.execute(
        f"SELECT MAX(synced_at) AS last_synced FROM inspections WHERE {ws_sql}", ws_params
    ).fetchone()["last_synced"]
    return jsonify(
        {
            "status": "ok",
            "reachable": True,
            "synced_inspections": total,
            "last_synced_at": latest,
            "server_time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    )


@sync_bp.post("/inspection")
def sync_single_inspection():
    """Idempotently synchronize one queued offline inspection by client_uuid.

    Delegates directly to the duplicate-safe persistence pipeline so repeated
    retries never create duplicate inspection rows in SQLite.
    """
    client_uuid = (request.form.get("client_uuid") or "").strip()
    if not client_uuid:
        return jsonify({"error": "client_uuid is required for duplicate-safe synchronization."}), 400

    response_tuple = save_inspection()
    if isinstance(response_tuple, tuple):
        resp, status_code = response_tuple
    else:
        resp, status_code = response_tuple, 200

    data = resp.get_json(silent=True) or {}
    if status_code in (200, 201):
        sync_state = "already_synced" if data.get("status") == "already_synced" else "synced"
        return jsonify(
            {
                "status": sync_state,
                "client_uuid": client_uuid,
                "inspection": data.get("inspection"),
            }
        ), status_code

    return resp, status_code
