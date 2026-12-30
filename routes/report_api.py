"""Server-side archival PDF report generation API."""

from __future__ import annotations

from io import BytesIO

from flask import Blueprint, jsonify, send_file

from database.db import get_db
from services.auth import workspace_filter_sql
from services.knowledge_engine import serialize_inspection_row
from services.pdf_generator import build_inspection_pdf

report_bp = Blueprint("report_api", __name__, url_prefix="/api/reports")


@report_bp.get("/<client_uuid>/pdf")
def download_inspection_pdf(client_uuid: str):
    """Generate and stream a structured PDF inspection report for a saved inspection."""
    db = get_db()
    ws_sql, ws_params = workspace_filter_sql()
    row = db.execute(
        f"SELECT * FROM inspections WHERE {ws_sql} AND client_uuid = ?",
        (*ws_params, client_uuid),
    ).fetchone()
    if not row:
        return jsonify({"error": "Inspection record not found in active workspace."}), 404

    inspection = serialize_inspection_row(row)

    asset = None
    if row["asset_id"]:
        asset_row = db.execute(
            "SELECT * FROM assets WHERE id = ?", (row["asset_id"],)
        ).fetchone()
        if asset_row:
            asset = dict(asset_row)

    prev_inspection = None
    if row["previous_inspection_id"]:
        prev_row = db.execute(
            "SELECT * FROM inspections WHERE id = ?", (row["previous_inspection_id"],)
        ).fetchone()
        if prev_row:
            prev_inspection = serialize_inspection_row(prev_row)

    pdf_bytes = build_inspection_pdf(
        inspection=inspection,
        asset=asset,
        previous_inspection=prev_inspection,
    )

    safe_tag = (inspection.get("asset_tag") or "COMPONENT").replace(" ", "_")
    date_part = (inspection.get("captured_at") or "report")[:10]
    filename = f"FIELDGENIUS_{safe_tag}_{date_part}.pdf"

    return send_file(
        BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )
