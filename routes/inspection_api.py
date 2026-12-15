"""Inspection analysis, persistence, media serving, and translation APIs."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename

from config import Config
from database.db import get_db
from services.defect_analyzer import analyze_component_image, compare_component_images
from services.gemini_advisor import analyze_with_gemini_vision
from services.knowledge_engine import serialize_inspection_row

inspection_bp = Blueprint("inspection_api", __name__)


def _allowed_extension(filename: str, allowed: set[str]) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed


def _safe_ext(filename: str, default_ext: str, allowed: set[str]) -> str:
    if filename and "." in filename:
        ext = filename.rsplit(".", 1)[1].lower()
        if ext in allowed:
            return ext
    return default_ext


def _validate_and_save_upload(file_storage, prefix: str, allowed: set[str], default_ext: str) -> str:
    """Validate uploaded file and write safely to instance/uploads/, returning filename."""
    original = secure_filename(file_storage.filename or "")
    ext = _safe_ext(original, default_ext, allowed)
    if original and not _allowed_extension(original, allowed):
        raise ValueError(f"Unsupported file type '{original}'. Allowed: {', '.join(sorted(allowed))}.")

    Config.ensure_directories()
    filename = f"{prefix}_{uuid.uuid4().hex[:10]}.{ext}"
    dest = Config.UPLOAD_DIR / filename
    file_storage.save(str(dest))
    if dest.stat().st_size == 0:
        dest.unlink(missing_ok=True)
        raise ValueError("Uploaded file is empty.")
    return filename


def _ensure_asset_record(db, asset_tag: str) -> int:
    """Return existing asset ID or register a newly scanned component ID cleanly."""
    normalized = asset_tag.strip().upper()
    row = db.execute(
        "SELECT id FROM assets WHERE UPPER(asset_tag) = ?", (normalized,)
    ).fetchone()
    if row:
        return int(row["id"])

    cursor = db.execute(
        """
        INSERT INTO assets (asset_tag, name, category, location, notes)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            normalized,
            f"Component {normalized}",
            "Field Component",
            "Plant Floor",
            "Auto-registered during field inspection.",
        ),
    )
    return int(cursor.lastrowid)


@inspection_bp.get("/uploads/<path:filename>")
def serve_upload(filename: str):
    """Serve stored inspection photographs, OpenCV overlays, and audio recordings."""
    Config.ensure_directories()
    return send_from_directory(str(Config.UPLOAD_DIR), filename)


@inspection_bp.post("/api/inspections/analyze")
def analyze_inspection_photo():
    """Run OpenCV baseline visual analysis and optional previous-photo comparison."""
    image_file = request.files.get("image")
    if image_file is None:
        return jsonify({"error": "No image file provided under form field 'image'."}), 400

    asset_tag = (request.form.get("asset_tag") or "").strip().upper()

    try:
        raw_filename = _validate_and_save_upload(
            image_file, "preview", Config.ALLOWED_IMAGE_EXTENSIONS, "jpg"
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    raw_path = Config.UPLOAD_DIR / raw_filename
    annotated_filename = f"{raw_path.stem}_annotated.jpg"
    annotated_path = Config.UPLOAD_DIR / annotated_filename

    try:
        analysis = analyze_component_image(raw_path, annotated_path)
    except ValueError as exc:
        raw_path.unlink(missing_ok=True)
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        raw_path.unlink(missing_ok=True)
        return jsonify({"error": f"Image analysis failed: {exc}"}), 500

    comparison_result = None
    diff_url = ""
    previous_record = None

    if asset_tag:
        db = get_db()
        prev_row = db.execute(
            """
            SELECT * FROM inspections
            WHERE UPPER(asset_tag) = ? AND image_path != ''
            ORDER BY captured_at DESC, id DESC
            LIMIT 1
            """,
            (asset_tag,),
        ).fetchone()
        if prev_row:
            prev_path = Config.UPLOAD_DIR / prev_row["image_path"]
            if prev_path.exists():
                diff_filename = f"{raw_path.stem}_diff.jpg"
                diff_path = Config.UPLOAD_DIR / diff_filename
                try:
                    comparison_result = compare_component_images(prev_path, raw_path, diff_path)
                    diff_url = f"/uploads/{diff_filename}"
                    previous_record = serialize_inspection_row(prev_row)
                except Exception:
                    comparison_result = None

    return jsonify(
        {
            "status": "ok",
            "temp_image_filename": raw_filename,
            "image_url": f"/uploads/{raw_filename}",
            "annotated_image_filename": annotated_filename,
            "annotated_image_url": f"/uploads/{annotated_filename}",
            "local_cv_indicators": analysis["local_cv_indicators"],
            "local_model_predictions": analysis["local_model_predictions"],
            "gemini_observations": None,
            "comparison": (
                {
                    "previous_inspection": previous_record,
                    "diff_image_url": diff_url,
                    "opencv_comparison": comparison_result,
                }
                if comparison_result
                else None
            ),
        }
    )


@inspection_bp.post("/api/inspections")
def save_inspection():
    """Save or idempotently upsert a field inspection into SQLite.

    Preserves original technician observations, observation_language, audio, and
    transcription untouched. Automatically links the previous inspection for the same
    component and runs OpenCV baseline visual indicators + visual change comparison.
    """
    db = get_db()
    form = request.form

    asset_tag = (form.get("asset_tag") or "").strip().upper()
    if not asset_tag:
        return jsonify({"error": "Component ID (asset_tag) is required."}), 400

    client_uuid = (form.get("client_uuid") or "").strip() or str(uuid.uuid4())
    inspector_name = (form.get("inspector_name") or "Field Technician").strip()
    captured_at = (form.get("captured_at") or "").strip() or datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    synced_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    created_offline = 1 if str(form.get("created_offline", "false")).lower() in ("1", "true", "yes") else 0

    ocr_text = (form.get("ocr_text") or "").strip()
    ocr_language = (form.get("ocr_language") or "eng").strip()
    observation_language = (form.get("observation_language") or "en").strip()
    voice_transcript = (form.get("voice_transcript") or "").strip()
    manual_notes = (form.get("manual_notes") or "").strip()
    inspector_assessment = (form.get("inspector_assessment") or "monitor").strip()
    corrective_action = (form.get("corrective_action") or "").strip()

    # Check if client_uuid already exists (duplicate-safe idempotent sync)
    existing = db.execute(
        "SELECT * FROM inspections WHERE client_uuid = ?", (client_uuid,)
    ).fetchone()
    if existing:
        return jsonify(
            {
                "status": "already_synced",
                "inspection": serialize_inspection_row(existing),
            }
        ), 200

    asset_id = _ensure_asset_record(db, asset_tag)

    # Locate the most recent previous inspection for this component
    prev_row = db.execute(
        """
        SELECT id, image_path FROM inspections
        WHERE UPPER(asset_tag) = ?
        ORDER BY captured_at DESC, id DESC
        LIMIT 1
        """,
        (asset_tag,),
    ).fetchone()
    previous_inspection_id = int(prev_row["id"]) if prev_row else None

    image_filename = ""
    annotated_filename = ""
    diff_filename = ""
    audio_filename = ""
    audio_mime_type = (form.get("audio_mime_type") or "").strip()

    local_cv_indicators = None
    local_model_predictions = None

    image_file = request.files.get("image")
    if image_file and image_file.filename:
        try:
            image_filename = _validate_and_save_upload(
                image_file, f"img_{asset_tag.lower()}", Config.ALLOWED_IMAGE_EXTENSIONS, "jpg"
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        raw_path = Config.UPLOAD_DIR / image_filename
        annotated_filename = f"{raw_path.stem}_annotated.jpg"
        annotated_path = Config.UPLOAD_DIR / annotated_filename
        try:
            analysis = analyze_component_image(raw_path, annotated_path)
            local_cv_indicators = analysis["local_cv_indicators"]
            local_model_predictions = analysis["local_model_predictions"]
        except ValueError as exc:
            raw_path.unlink(missing_ok=True)
            return jsonify({"error": str(exc)}), 400

        # Run OpenCV previous-vs-current comparison when a previous photo exists
        if prev_row and prev_row["image_path"]:
            prev_img_path = Config.UPLOAD_DIR / prev_row["image_path"]
            if prev_img_path.exists():
                diff_filename = f"{raw_path.stem}_diff.jpg"
                diff_path = Config.UPLOAD_DIR / diff_filename
                try:
                    comp = compare_component_images(prev_img_path, raw_path, diff_path)
                    if isinstance(local_cv_indicators, dict):
                        local_cv_indicators["comparison_vs_previous"] = comp
                except Exception:
                    diff_filename = ""

    audio_file = request.files.get("audio")
    if audio_file and audio_file.filename:
        try:
            audio_filename = _validate_and_save_upload(
                audio_file, f"aud_{asset_tag.lower()}", Config.ALLOWED_AUDIO_EXTENSIONS, "webm"
            )
            if not audio_mime_type:
                audio_mime_type = audio_file.mimetype or "audio/webm"
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    # Parse optional separate translations JSON (never alters original notes)
    translated_notes_raw = form.get("translated_notes_json")
    translated_notes_json = None
    if translated_notes_raw:
        try:
            parsed = json.loads(translated_notes_raw)
            if isinstance(parsed, dict) and parsed:
                translated_notes_json = json.dumps(parsed, ensure_ascii=False)
        except Exception:
            translated_notes_json = None

    gemini_raw = form.get("gemini_observations_json")
    gemini_observations_json = None
    if gemini_raw:
        try:
            parsed_gem = json.loads(gemini_raw)
            if isinstance(parsed_gem, dict) and parsed_gem:
                gemini_observations_json = json.dumps(parsed_gem, ensure_ascii=False)
        except Exception:
            gemini_observations_json = None

    is_sample = 1 if str(form.get("is_sample", "0")).lower() in ("1", "true", "yes") else 0

    db.execute(
        """
        INSERT INTO inspections (
            client_uuid, asset_id, asset_tag, inspector_name, captured_at, synced_at,
            sync_status, created_offline, image_path, annotated_image_path,
            comparison_diff_path, previous_inspection_id, audio_path, audio_mime_type,
            ocr_text, ocr_language, observation_language, voice_transcript, manual_notes,
            translated_notes_json, local_cv_indicators_json, local_model_predictions_json,
            gemini_observations_json, inspector_assessment, corrective_action, is_sample
        )
        VALUES (?, ?, ?, ?, ?, ?, 'synced', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            client_uuid,
            asset_id,
            asset_tag,
            inspector_name,
            captured_at,
            synced_at,
            created_offline,
            image_filename,
            annotated_filename,
            diff_filename,
            previous_inspection_id,
            audio_filename,
            audio_mime_type,
            ocr_text,
            ocr_language,
            observation_language,
            voice_transcript,
            manual_notes,
            translated_notes_json,
            json.dumps(local_cv_indicators, ensure_ascii=False) if local_cv_indicators else None,
            json.dumps(local_model_predictions, ensure_ascii=False) if local_model_predictions else None,
            gemini_observations_json,
            inspector_assessment,
            corrective_action,
            is_sample,
        ),
    )
    db.commit()

    saved = db.execute(
        "SELECT * FROM inspections WHERE client_uuid = ?", (client_uuid,)
    ).fetchone()
    return jsonify(
        {
            "status": "created",
            "inspection": serialize_inspection_row(saved),
        }
    ), 201


@inspection_bp.get("/api/inspections")
def list_inspections():
    """Return inspections ordered newest-first, optionally filtered by asset_tag."""
    db = get_db()
    asset_tag = (request.args.get("asset_tag") or "").strip().upper()
    if asset_tag:
        rows = db.execute(
            """
            SELECT * FROM inspections
            WHERE UPPER(asset_tag) = ?
            ORDER BY captured_at DESC, id DESC
            """,
            (asset_tag,),
        ).fetchall()
    else:
        rows = db.execute(
            "SELECT * FROM inspections ORDER BY captured_at DESC, id DESC LIMIT 200"
        ).fetchall()
    return jsonify({"inspections": [serialize_inspection_row(r) for r in rows]})


@inspection_bp.get("/api/inspections/<client_uuid>")
def get_inspection(client_uuid: str):
    """Return a single inspection by client_uuid."""
    db = get_db()
    row = db.execute(
        "SELECT * FROM inspections WHERE client_uuid = ?", (client_uuid,)
    ).fetchone()
    if not row:
        return jsonify({"error": "Inspection not found."}), 404
    return jsonify({"inspection": serialize_inspection_row(row)})


@inspection_bp.post("/api/inspections/<client_uuid>/translations")
def add_separate_translation(client_uuid: str):
    """Store an optional translation note separately WITHOUT overwriting original observation."""
    db = get_db()
    row = db.execute(
        "SELECT id, translated_notes_json FROM inspections WHERE client_uuid = ?",
        (client_uuid,),
    ).fetchone()
    if not row:
        return jsonify({"error": "Inspection not found."}), 404

    payload = request.get_json(silent=True) or {}
    target_lang = (payload.get("lang") or "").strip().lower()
    translated_text = (payload.get("text") or "").strip()
    source = (payload.get("source") or "technician_translation").strip()

    if not target_lang or not translated_text:
        return jsonify({"error": "Both 'lang' and 'text' are required."}), 400

    existing = {}
    if row["translated_notes_json"]:
        try:
            existing = json.loads(row["translated_notes_json"])
        except Exception:
            existing = {}

    existing[target_lang] = {
        "text": translated_text,
        "source": source,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    db.execute(
        "UPDATE inspections SET translated_notes_json = ? WHERE id = ?",
        (json.dumps(existing, ensure_ascii=False), row["id"]),
    )
    db.commit()

    updated = db.execute("SELECT * FROM inspections WHERE id = ?", (row["id"],)).fetchone()
    return jsonify({"status": "ok", "inspection": serialize_inspection_row(updated)})


@inspection_bp.delete("/api/inspections/<client_uuid>/translations/<lang>")
def remove_separate_translation(client_uuid: str, lang: str):
    """Remove an optional translation entry while keeping original observation intact."""
    db = get_db()
    row = db.execute(
        "SELECT id, translated_notes_json FROM inspections WHERE client_uuid = ?",
        (client_uuid,),
    ).fetchone()
    if not row:
        return jsonify({"error": "Inspection not found."}), 404

    clean_lang = (lang or "").strip().lower()
    existing = {}
    if row["translated_notes_json"]:
        try:
            existing = json.loads(row["translated_notes_json"])
        except Exception:
            existing = {}

    if clean_lang in existing:
        del existing[clean_lang]

    new_json = json.dumps(existing, ensure_ascii=False) if existing else None
    db.execute(
        "UPDATE inspections SET translated_notes_json = ? WHERE id = ?",
        (new_json, row["id"]),
    )
    db.commit()

    updated = db.execute("SELECT * FROM inspections WHERE id = ?", (row["id"],)).fetchone()
    return jsonify({"status": "ok", "inspection": serialize_inspection_row(updated)})


@inspection_bp.post("/api/inspections/gemini-analyze")
def gemini_vision_analyze():
    """Optional online Gemini Vision visual observation enhancement (never required)."""
    image_file = request.files.get("image")
    if image_file is None:
        return jsonify({"error": "Image file is required under field 'image'."}), 400

    image_bytes = image_file.read()
    if not image_bytes:
        return jsonify({"error": "Uploaded image is empty."}), 400

    mime_type = image_file.mimetype or "image/jpeg"
    asset_tag = (request.form.get("asset_tag") or "").strip().upper()
    ocr_text = (request.form.get("ocr_text") or "").strip()
    notes = (request.form.get("manual_notes") or "").strip()
    client_uuid = (request.form.get("client_uuid") or "").strip()

    result = analyze_with_gemini_vision(
        image_bytes=image_bytes,
        mime_type=mime_type,
        asset_tag=asset_tag,
        ocr_text=ocr_text,
        technician_notes=notes,
    )

    if result.get("available") and result.get("observations") and client_uuid:
        db = get_db()
        db.execute(
            "UPDATE inspections SET gemini_observations_json = ? WHERE client_uuid = ?",
            (json.dumps(result["observations"], ensure_ascii=False), client_uuid),
        )
        db.commit()

    return jsonify(result)
