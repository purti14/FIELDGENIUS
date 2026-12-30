"""Mobile-first and desktop-responsive HTML page routes and Service Worker delivery."""

from __future__ import annotations

from flask import Blueprint, make_response, render_template, send_from_directory

from config import Config
from database.db import get_db
from services.auth import workspace_filter_sql

pages_bp = Blueprint("pages", __name__)


@pages_bp.get("/")
def dashboard():
    """Render the responsive FIELDGENIUS dashboard."""
    db = get_db()
    ws_sql, ws_params = workspace_filter_sql()
    assets = db.execute(
        f"SELECT asset_tag, name, category, location FROM assets WHERE {ws_sql} ORDER BY asset_tag ASC",
        ws_params,
    ).fetchall()
    counts = {
        "assets": len(assets),
        "inspections": db.execute(
            f"SELECT COUNT(*) FROM inspections WHERE {ws_sql}", ws_params
        ).fetchone()[0],
        "knowledge": db.execute(
            f"SELECT COUNT(*) FROM knowledge_entries WHERE {ws_sql}", ws_params
        ).fetchone()[0],
    }
    return render_template(
        "dashboard.html",
        active_tab="dashboard",
        assets=assets,
        counts=counts,
        gemini_configured=Config.is_gemini_configured(),
        local_model_available=Config.has_local_ai_model(),
    )


@pages_bp.get("/inspect")
def inspect_page():
    """Render the 7-step industrial inspection workstation."""
    db = get_db()
    ws_sql, ws_params = workspace_filter_sql()
    assets = db.execute(
        f"SELECT asset_tag, name, category FROM assets WHERE {ws_sql} ORDER BY asset_tag ASC",
        ws_params,
    ).fetchall()
    return render_template("inspect.html", active_tab="inspect", assets=assets)


@pages_bp.get("/history")
def history_page():
    """Render the industrial maintenance logbook and sync queue."""
    return render_template("history.html", active_tab="history")


@pages_bp.get("/knowledge")
def knowledge_page():
    """Render the timeline-based Industrial Knowledge Memory view."""
    db = get_db()
    ws_sql, ws_params = workspace_filter_sql()
    assets = db.execute(
        f"SELECT asset_tag, name, category, location FROM assets WHERE {ws_sql} ORDER BY asset_tag ASC",
        ws_params,
    ).fetchall()
    entries = db.execute(
        f"""
        SELECT id, title, asset_category, asset_tag, symptom_keywords,
               probable_cause, recommended_action, safety_precautions, source
        FROM knowledge_entries
        WHERE {ws_sql}
        ORDER BY id DESC
        """,
        ws_params,
    ).fetchall()
    return render_template(
        "knowledge.html",
        active_tab="knowledge",
        assets=assets,
        entries=entries,
    )


@pages_bp.get("/favicon.ico")
def favicon():
    """Serve the FIELDGENIUS favicon cleanly without 404 noise."""
    brand_dir = Config.BASE_DIR / "static" / "brand"
    ico_path = brand_dir / "favicon.ico"
    if ico_path.exists():
        return send_from_directory(str(brand_dir), "favicon.ico", mimetype="image/x-icon")
    return send_from_directory(str(Config.BASE_DIR / "static"), "icon.svg", mimetype="image/svg+xml")


@pages_bp.get("/sw.js")
def service_worker():
    """Serve the Service Worker from root scope so all routes are cached offline."""
    response = make_response(
        send_from_directory(str(Config.BASE_DIR / "static"), "sw.js")
    )
    response.headers["Content-Type"] = "application/javascript; charset=utf-8"
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Service-Worker-Allowed"] = "/"
    return response
