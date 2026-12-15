"""Health, capability reporting, and offline-cache bootstrap API for FIELDGENIUS."""

from __future__ import annotations

from flask import Blueprint, jsonify

from config import Config
from database.db import get_db

health_bp = Blueprint("health_api", __name__, url_prefix="/api")


def _detect_opencv_version() -> str | None:
    try:
        import cv2  # type: ignore

        return getattr(cv2, "__version__", "installed")
    except Exception:
        return None


def _detect_reportlab() -> bool:
    try:
        import reportlab  # noqa: F401

        return True
    except Exception:
        return False


def _detect_gemini_sdk() -> bool:
    try:
        from google import genai  # noqa: F401

        return True
    except Exception:
        return False


def _detect_cached_ocr_packs() -> list[str]:
    """Inspect static/vendor/tesseract for locally cached *.traineddata.gz files."""
    tess_dir = Config.BASE_DIR / "static" / "vendor" / "tesseract"
    if not tess_dir.exists():
        return []
    packs = []
    for path in sorted(tess_dir.glob("*.traineddata.gz")):
        packs.append(path.name.replace(".traineddata.gz", ""))
    return packs


def _detect_local_asr_pack() -> bool:
    """Return True if an optional IndicConformer ONNX model pack is installed locally."""
    asr_dir = Config.MODELS_DIR / "asr"
    if not asr_dir.exists():
        return False
    return any(asr_dir.rglob("*.onnx"))


@health_bp.get("/health")
def health_status():
    """Return local server reachability, capability matrix, and DB record counts."""
    db = get_db()
    asset_count = db.execute("SELECT COUNT(*) FROM assets").fetchone()[0]
    inspection_count = db.execute("SELECT COUNT(*) FROM inspections").fetchone()[0]
    knowledge_count = db.execute("SELECT COUNT(*) FROM knowledge_entries").fetchone()[0]

    cv_version = _detect_opencv_version()
    local_model_available = Config.has_local_ai_model()
    local_asr_available = _detect_local_asr_pack()
    cached_ocr_packs = _detect_cached_ocr_packs()
    gemini_sdk = _detect_gemini_sdk()
    gemini_configured = Config.is_gemini_configured()

    return jsonify(
        {
            "status": "ok",
            "app": Config.APP_NAME,
            "version": Config.APP_VERSION,
            "server_reachable": True,
            "counts": {
                "assets": asset_count,
                "inspections": inspection_count,
                "knowledge_entries": knowledge_count,
            },
            "capabilities": {
                "on_device_offline": {
                    "camera_capture": True,
                    "offline_audio_recording": True,
                    "indexeddb_storage": True,
                    "cached_ocr": len(cached_ocr_packs) > 0,
                    "cached_ocr_packs": cached_ocr_packs,
                    "offline_pdf": (
                        Config.BASE_DIR / "static" / "vendor" / "jspdf" / "jspdf.umd.min.js"
                    ).exists(),
                },
                "local_flask_server": {
                    "sqlite_storage": True,
                    "opencv_baseline": {
                        "available": cv_version is not None,
                        "version": cv_version,
                        "note": "Baseline visual indicators only (not confirmed ML defect detection).",
                    },
                    "local_ml_model": {
                        "available": local_model_available,
                        "note": (
                            "Local ONNX model detected."
                            if local_model_available
                            else "No local ML model installed in models/."
                        ),
                    },
                    "local_asr_model": {
                        "available": local_asr_available,
                        "note": (
                            "Local ASR ONNX pack detected."
                            if local_asr_available
                            else "Optional IndicConformer local ASR pack not installed; offline audio recording and manual editing active."
                        ),
                    },
                    "server_pdf": _detect_reportlab(),
                },
                "online_optional": {
                    "gemini_vision": {
                        "sdk_installed": gemini_sdk,
                        "api_key_configured": gemini_configured,
                        "available": gemini_sdk and gemini_configured,
                        "required": False,
                        "model": Config.GEMINI_MODEL if gemini_configured else None,
                    }
                },
            },
        }
    )


@health_bp.get("/bootstrap")
def offline_bootstrap():
    """Return seeded assets, knowledge playbooks, and synced inspections for IndexedDB caching."""
    db = get_db()
    assets = [
        dict(row)
        for row in db.execute(
            "SELECT id, asset_tag, name, category, location, manufacturer, model_number, notes FROM assets ORDER BY asset_tag ASC"
        ).fetchall()
    ]
    knowledge = [
        dict(row)
        for row in db.execute(
            """
            SELECT id, title, asset_category, asset_tag, symptom_keywords,
                   probable_cause, recommended_action, safety_precautions, source, created_at
            FROM knowledge_entries
            ORDER BY id DESC
            """
        ).fetchall()
    ]
    inspections = [
        dict(row)
        for row in db.execute(
            """
            SELECT id, client_uuid, asset_tag, inspector_name, captured_at, synced_at,
                   sync_status, created_offline, ocr_text, ocr_language, observation_language,
                   voice_transcript, manual_notes, translated_notes_json,
                   local_cv_indicators_json, local_model_predictions_json,
                   gemini_observations_json, inspector_assessment, corrective_action
            FROM inspections
            ORDER BY captured_at DESC
            LIMIT 100
            """
        ).fetchall()
    ]
    return jsonify(
        {
            "assets": assets,
            "knowledge_entries": knowledge,
            "inspections": inspections,
            "cached_ocr_packs": _detect_cached_ocr_packs(),
        }
    )
