"""Inspection analysis, persistence, media serving, and translation APIs.

Cloud-ready:
- Media objects route through `services.media_storage` (local `instance/uploads/` or Cloudflare R2/S3).
- Preview analysis (`POST /api/inspections/analyze`) runs in a temporary directory and returns inline
  base64 data URIs so zero orphan `preview_*` files leak onto local disk or R2.
- All queries and `/uploads/*` media reads are strictly scoped by `current_workspace_id()`.
"""

from __future__ import annotations

import base64
import json
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, jsonify, request
from werkzeug.utils import secure_filename

from config import Config
from database.db import get_db, insert_returning_id
from services import media_storage
from services.auth import (
    check_rate_limit,
    current_user_id,
    current_workspace_id,
    workspace_filter_sql,
)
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


def _read_and_validate_upload(
    file_storage, allowed: set[str], default_ext: str
) -> tuple[bytes, str]:
    """Validate uploaded file extension and return (raw_bytes, safe_ext)."""
    original = secure_filename(file_storage.filename or "")
    ext = _safe_ext(original, default_ext, allowed)
    if original and not _allowed_extension(original, allowed):
        raise ValueError(
            f"Unsupported file type '{original}'. Allowed: {', '.join(sorted(allowed))}."
        )

    data = file_storage.read()
    if not data:
        raise ValueError("Uploaded file is empty.")
    return data, ext


def _to_jpeg_data_uri(path: Path) -> str:
    if not path.exists():
        return ""
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def _ensure_asset_record(db, asset_tag: str, workspace_id: int | None) -> int:
    """Return existing asset ID in the active workspace or register a new component ID."""
    normalized = asset_tag.strip().upper()
    ws_sql, ws_params = workspace_filter_sql()
    row = db.execute(
        f"SELECT id FROM assets WHERE {ws_sql} AND UPPER(asset_tag) = ?",
        (*ws_params, normalized),
    ).fetchone()
    if row:
        return int(row["id"])

    return insert_returning_id(
        db,
        """
        INSERT INTO assets (workspace_id, asset_tag, name, category, location, notes)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            workspace_id,
            normalized,
            f"Component {normalized}",
            "Field Component",
            "Plant Floor",
            "Auto-registered during field inspection.",
        ),
    )


@inspection_bp.get("/uploads/<path:filename>")
def serve_upload(filename: str):
    """Serve stored inspection photographs, OpenCV overlays, and audio recordings.

    Enforces workspace ownership whenever multi-user auth is enabled or signed in.
    In Cloudflare R2/S3 mode, redirects to a short-lived presigned download URL.
    """
    try:
        clean_key = media_storage.normalize_key(filename)
    except ValueError:
        return jsonify({"error": "Invalid media path."}), 400

    ws_id = current_workspace_id()
    if ws_id is not None or Config.AUTH_REQUIRED:
        ws_sql, ws_params = workspace_filter_sql()
        db = get_db()
        owned = db.execute(
            f"""
            SELECT id FROM inspections
            WHERE {ws_sql}
              AND (
                image_path = ?
                OR annotated_image_path = ?
                OR comparison_diff_path = ?
                OR audio_path = ?
              )
            LIMIT 1
            """,
            (*ws_params, clean_key, clean_key, clean_key, clean_key),
        ).fetchone()
        if not owned:
            return jsonify({"error": "Media file not found in active workspace."}), 404
    elif clean_key.startswith("ws_"):
        # Unauthenticated local single-user mode cannot access workspace-prefixed files
        return jsonify({"error": "Authentication required for workspace media."}), 403

    return media_storage.serve_media_response(clean_key)


@inspection_bp.post("/api/inspections/analyze")
def analyze_inspection_photo():
    """Run OpenCV baseline visual analysis and optional previous-photo comparison.

    Uses an ephemeral temp directory and returns annotated/diff previews as inline
    data URIs so no orphan `preview_*` files accumulate on disk or Cloudflare R2.
    """
    image_file = request.files.get("image")
    if image_file is None:
        return jsonify({"error": "No image file provided under form field 'image'."}), 400

    asset_tag = (request.form.get("asset_tag") or "").strip().upper()

    try:
        raw_bytes, ext = _read_and_validate_upload(
            image_file, Config.ALLOWED_IMAGE_EXTENSIONS, "jpg"
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    with tempfile.TemporaryDirectory(prefix="fg_analyze_") as tmp:
        tmp_dir = Path(tmp)
        raw_path = tmp_dir / f"preview.{ext}"
        raw_path.write_bytes(raw_bytes)
        annotated_path = tmp_dir / "preview_annotated.jpg"

        try:
            analysis = analyze_component_image(raw_path, annotated_path)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            return jsonify({"error": f"Image analysis failed: {exc}"}), 500

        annotated_data_uri = _to_jpeg_data_uri(annotated_path)
        raw_b64 = base64.b64encode(raw_bytes).decode("ascii")
        raw_mime = image_file.mimetype or "image/jpeg"
        raw_data_uri = f"data:{raw_mime};base64,{raw_b64}"

        comparison_result = None
        diff_url = ""
        previous_record = None

        if asset_tag:
            db = get_db()
            ws_sql, ws_params = workspace_filter_sql()
            prev_row = db.execute(
                f"""
                SELECT * FROM inspections
                WHERE {ws_sql} AND UPPER(asset_tag) = ? AND image_path != ''
                ORDER BY captured_at DESC, id DESC
                LIMIT 1
                """,
                (*ws_params, asset_tag),
            ).fetchone()
            if prev_row:
                prev_path = media_storage.download_to_temp(prev_row["image_path"], tmp_dir)
                if prev_path and prev_path.exists():
                    diff_path = tmp_dir / "preview_diff.jpg"
                    try:
                        comparison_result = compare_component_images(prev_path, raw_path, diff_path)
                        diff_url = _to_jpeg_data_uri(diff_path)
                        previous_record = serialize_inspection_row(prev_row)
                    except Exception:
                        comparison_result = None

    return jsonify(
        {
            "status": "ok",
            "temp_image_filename": "",
            "image_url": raw_data_uri,
            "annotated_image_filename": "",
            "annotated_image_url": annotated_data_uri,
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
    """Save or idempotently upsert a field inspection into SQLite or PostgreSQL.

    Preserves original technician observations, observation_language, audio, and
    transcription untouched. Automatically links the previous inspection for the same
    component within the active workspace and persists media to local disk or R2/S3.
    """
    db = get_db()
    form = request.form
    ws_id = current_workspace_id()
    user_id = current_user_id()
    ws_sql, ws_params = workspace_filter_sql()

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

    # Duplicate-safe idempotency check (strictly verifying workspace ownership)
    existing = db.execute(
        "SELECT * FROM inspections WHERE client_uuid = ?", (client_uuid,)
    ).fetchone()
    if existing:
        if existing["workspace_id"] != ws_id:
            return jsonify({"error": "Inspection UUID conflicts with another workspace."}), 409
        return jsonify(
            {
                "status": "already_synced",
                "inspection": serialize_inspection_row(existing),
            }
        ), 200

    asset_id = _ensure_asset_record(db, asset_tag, workspace_id=ws_id)

    # Locate the most recent previous inspection for this component in this workspace
    prev_row = db.execute(
        f"""
        SELECT id, image_path FROM inspections
        WHERE {ws_sql} AND UPPER(asset_tag) = ?
        ORDER BY captured_at DESC, id DESC
        LIMIT 1
        """,
        (*ws_params, asset_tag),
    ).fetchone()
    previous_inspection_id = int(prev_row["id"]) if prev_row else None

    image_key = ""
    annotated_key = ""
    diff_key = ""
    audio_key = ""
    audio_mime_type = (form.get("audio_mime_type") or "").strip()

    local_cv_indicators = None
    local_model_predictions = None

    image_file = request.files.get("image")
    if image_file and image_file.filename:
        try:
            raw_bytes, ext = _read_and_validate_upload(
                image_file, Config.ALLOWED_IMAGE_EXTENSIONS, "jpg"
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        base_stem = f"img_{asset_tag.lower()}_{uuid.uuid4().hex[:10]}"
        with tempfile.TemporaryDirectory(prefix="fg_save_") as tmp:
            tmp_dir = Path(tmp)
            raw_path = tmp_dir / f"{base_stem}.{ext}"
            raw_path.write_bytes(raw_bytes)
            annotated_path = tmp_dir / f"{base_stem}_annotated.jpg"

            try:
                analysis = analyze_component_image(raw_path, annotated_path)
                local_cv_indicators = analysis["local_cv_indicators"]
                local_model_predictions = analysis["local_model_predictions"]
            except ValueError as exc:
                return jsonify({"error": str(exc)}), 400

            image_key = media_storage.build_object_key(
                "img", ext, workspace_id=ws_id, stem_override=base_stem
            )
            media_storage.save_bytes(
                image_key, raw_bytes, content_type=image_file.mimetype or "image/jpeg"
            )

            if annotated_path.exists():
                annotated_key = media_storage.build_object_key(
                    "ann", "jpg", workspace_id=ws_id, stem_override=f"{base_stem}_annotated"
                )
                media_storage.save_file(annotated_key, annotated_path, content_type="image/jpeg")

            # Run OpenCV previous-vs-current comparison when a previous photo exists
            if prev_row and prev_row["image_path"]:
                prev_img_path = media_storage.download_to_temp(prev_row["image_path"], tmp_dir)
                if prev_img_path and prev_img_path.exists():
                    diff_path = tmp_dir / f"{base_stem}_diff.jpg"
                    try:
                        comp = compare_component_images(prev_img_path, raw_path, diff_path)
                        if isinstance(local_cv_indicators, dict):
                            local_cv_indicators["comparison_vs_previous"] = comp
                        if diff_path.exists():
                            diff_key = media_storage.build_object_key(
                                "diff", "jpg", workspace_id=ws_id, stem_override=f"{base_stem}_diff"
                            )
                            media_storage.save_file(diff_key, diff_path, content_type="image/jpeg")
                    except Exception:
                        diff_key = ""

    audio_file = request.files.get("audio")
    if audio_file and audio_file.filename:
        try:
            audio_bytes, audio_ext = _read_and_validate_upload(
                audio_file, Config.ALLOWED_AUDIO_EXTENSIONS, "webm"
            )
            if not audio_mime_type:
                audio_mime_type = audio_file.mimetype or "audio/webm"
            audio_key = media_storage.build_object_key(
                f"aud_{asset_tag.lower()}", audio_ext, workspace_id=ws_id
            )
            media_storage.save_bytes(audio_key, audio_bytes, content_type=audio_mime_type)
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

    insert_returning_id(
        db,
        """
        INSERT INTO inspections (
            workspace_id, created_by_user_id, client_uuid, asset_id, asset_tag, inspector_name,
            captured_at, synced_at, sync_status, created_offline, image_path,
            annotated_image_path, comparison_diff_path, previous_inspection_id, audio_path,
            audio_mime_type, ocr_text, ocr_language, observation_language, voice_transcript,
            manual_notes, translated_notes_json, local_cv_indicators_json,
            local_model_predictions_json, gemini_observations_json, inspector_assessment,
            corrective_action, is_sample
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'synced', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ws_id,
            user_id,
            client_uuid,
            asset_id,
            asset_tag,
            inspector_name,
            captured_at,
            synced_at,
            created_offline,
            image_key,
            annotated_key,
            diff_key,
            previous_inspection_id,
            audio_key,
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
        f"SELECT * FROM inspections WHERE {ws_sql} AND client_uuid = ?",
        (*ws_params, client_uuid),
    ).fetchone()
    return jsonify(
        {
            "status": "created",
            "inspection": serialize_inspection_row(saved),
        }
    ), 201


@inspection_bp.get("/api/inspections")
def list_inspections():
    """Return inspections in the active workspace ordered newest-first."""
    db = get_db()
    ws_sql, ws_params = workspace_filter_sql()
    asset_tag = (request.args.get("asset_tag") or "").strip().upper()
    if asset_tag:
        rows = db.execute(
            f"""
            SELECT * FROM inspections
            WHERE {ws_sql} AND UPPER(asset_tag) = ?
            ORDER BY captured_at DESC, id DESC
            """,
            (*ws_params, asset_tag),
        ).fetchall()
    else:
        rows = db.execute(
            f"""
            SELECT * FROM inspections
            WHERE {ws_sql}
            ORDER BY captured_at DESC, id DESC
            LIMIT 200
            """,
            ws_params,
        ).fetchall()
    return jsonify({"inspections": [serialize_inspection_row(r) for r in rows]})


@inspection_bp.get("/api/inspections/<client_uuid>")
def get_inspection(client_uuid: str):
    """Return a single inspection by client_uuid within the active workspace."""
    db = get_db()
    ws_sql, ws_params = workspace_filter_sql()
    row = db.execute(
        f"SELECT * FROM inspections WHERE {ws_sql} AND client_uuid = ?",
        (*ws_params, client_uuid),
    ).fetchone()
    if not row:
        return jsonify({"error": "Inspection not found."}), 404
    return jsonify({"inspection": serialize_inspection_row(row)})


@inspection_bp.post("/api/inspections/<client_uuid>/translations")
def add_separate_translation(client_uuid: str):
    """Store an optional translation note separately WITHOUT overwriting original observation."""
    db = get_db()
    ws_sql, ws_params = workspace_filter_sql()
    row = db.execute(
        f"SELECT id, translated_notes_json FROM inspections WHERE {ws_sql} AND client_uuid = ?",
        (*ws_params, client_uuid),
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
    ws_sql, ws_params = workspace_filter_sql()
    row = db.execute(
        f"SELECT id, translated_notes_json FROM inspections WHERE {ws_sql} AND client_uuid = ?",
        (*ws_params, client_uuid),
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
    if not check_rate_limit("gemini", max_requests=15, window_sec=300):
        return (
            jsonify(
                {
                    "available": False,
                    "error": "Rate limit reached for optional Gemini Vision requests. Try again shortly.",
                }
            ),
            429,
        )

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
        ws_sql, ws_params = workspace_filter_sql()
        db.execute(
            f"UPDATE inspections SET gemini_observations_json = ? WHERE {ws_sql} AND client_uuid = ?",
            (json.dumps(result["observations"], ensure_ascii=False), *ws_params, client_uuid),
        )
        db.commit()

    return jsonify(result)
