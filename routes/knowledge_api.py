"""Industrial Knowledge Memory & FTS5 search APIs."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from database.db import get_db
from services.auth import current_user_id, current_workspace_id
from services.knowledge_engine import add_playbook, get_component_memory, search_playbooks

knowledge_bp = Blueprint("knowledge_api", __name__, url_prefix="/api/knowledge")


@knowledge_bp.get("/component/<asset_tag>")
def component_memory(asset_tag: str):
    """Return full Industrial Knowledge Memory timeline, comparison, and playbooks."""
    db = get_db()
    memory = get_component_memory(db, asset_tag, workspace_id=current_workspace_id())
    return jsonify(memory)


@knowledge_bp.get("/search")
def knowledge_search():
    """Search Industrial Knowledge Memory playbooks via SQLite FTS5 or PostgreSQL GIN."""
    db = get_db()
    query = (request.args.get("q") or "").strip()
    asset_tag = (request.args.get("asset_tag") or "").strip().upper()
    results = search_playbooks(
        db,
        query=query,
        asset_tag=asset_tag,
        limit=15,
        workspace_id=current_workspace_id(),
    )
    return jsonify({"query": query, "asset_tag": asset_tag, "entries": results})


@knowledge_bp.post("/entries")
def create_playbook():
    """Contribute a new engineering playbook to Industrial Knowledge Memory."""
    payload = request.get_json(silent=True) or {}
    db = get_db()
    try:
        entry = add_playbook(
            db,
            payload,
            workspace_id=current_workspace_id(),
            user_id=current_user_id(),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"status": "created", "entry": entry}), 201
