"""Pluggable Speech Recognition (ASR) status & transcription endpoints."""

from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request

from config import Config
from services.asr_engine import get_asr_status, transcribe_audio_file

asr_bp = Blueprint("asr_api", __name__, url_prefix="/api/asr")


@asr_bp.get("/status")
def asr_status():
    """Return availability status of optional local ASR add-ons (e.g., IndicConformer)."""
    return jsonify(get_asr_status())


@asr_bp.post("/transcribe")
def asr_transcribe():
    """Attempt local speech-to-text on an uploaded audio clip without failing offline saves."""
    audio_file = request.files.get("audio")
    language = (request.form.get("language") or "hi").strip().lower()

    if audio_file is None:
        return jsonify({"error": "Audio file is required under field 'audio'."}), 400

    Config.ensure_directories()
    temp_path = Config.UPLOAD_DIR / f"asr_tmp_{uuid.uuid4().hex[:10]}.webm"
    audio_file.save(str(temp_path))

    try:
        result = transcribe_audio_file(temp_path, language_code=language)
    finally:
        temp_path.unlink(missing_ok=True)

    return jsonify(result)
