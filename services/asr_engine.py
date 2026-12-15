"""Pluggable local Speech Recognition (ASR) architecture for FIELDGENIUS.

Design Principles:
- Offline audio recording (browser MediaRecorder -> IndexedDB / uploads) is ALWAYS
  available regardless of whether a local ASR model pack is installed.
- AI4Bharat IndicConformer-600M (~629 MB Int8 ONNX) is supported as an optional
  local-server add-on placed under models/asr/indic-conformer/ without delaying
  the 3-day prototype or forcing heavy PyTorch/NeMo dependencies.
- Never fabricates transcripts when no local ASR pack is installed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from config import Config

INDIC_CONFORMER_DIR = Config.MODELS_DIR / "asr" / "indic-conformer"

INDIC_CONFORMER_LANGUAGES = [
    "as", "bn", "brx", "doi", "gu", "hi", "kn", "ks", "kok", "mai", "ml",
    "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd", "ta", "te", "ur",
]


def _onnxruntime_installed() -> bool:
    try:
        import onnxruntime  # noqa: F401

        return True
    except Exception:
        return False


def get_asr_status() -> dict[str, Any]:
    """Return honest availability status of optional local ASR providers."""
    model_files = (
        sorted(INDIC_CONFORMER_DIR.glob("*.onnx")) if INDIC_CONFORMER_DIR.exists() else []
    )
    ort_ready = _onnxruntime_installed()
    indic_ready = len(model_files) > 0 and ort_ready

    return {
        "offline_audio_recording": True,
        "local_asr_ready": indic_ready,
        "provider": "indic_conformer_onnx" if indic_ready else "none_installed",
        "onnxruntime_installed": ort_ready,
        "model_directory": str(INDIC_CONFORMER_DIR),
        "model_files_found": [f.name for f in model_files],
        "indicconformer_languages": INDIC_CONFORMER_LANGUAGES,
        "requires_explicit_language_selection": True,
        "message": (
            "Optional AI4Bharat IndicConformer ONNX pack detected."
            if indic_ready
            else (
                "Optional local IndicConformer ASR add-on (~629 MB) is not installed. "
                "Offline audio recording and manual observation entry remain fully active."
            )
        ),
    }


def transcribe_audio_file(audio_path: Path, language_code: str = "hi") -> dict[str, Any]:
    """Transcribe a recorded audio file via the active local ASR plugin, if installed.

    Always preserves the saved audio file and returns a clear, non-fatal response when
    no local ASR pack is present.
    """
    status = get_asr_status()
    lang = (language_code or "en").strip().lower()

    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path.name}")

    if not status["local_asr_ready"]:
        return {
            "transcribed": False,
            "audio_preserved": True,
            "engine": "none_installed",
            "language": lang,
            "transcript": "",
            "status": "local_asr_not_installed",
            "message": status["message"],
        }

    if lang not in INDIC_CONFORMER_LANGUAGES:
        return {
            "transcribed": False,
            "audio_preserved": True,
            "engine": "indic_conformer_onnx",
            "language": lang,
            "transcript": "",
            "status": "language_not_supported_by_pack",
            "message": (
                f"Language '{lang}' is not included in IndicConformer-600M (22 Indian languages). "
                "Audio is preserved; enter observation manually or use optional browser dictation."
            ),
        }

    # Placeholder execution boundary when a custom ONNX pack is placed by the operator:
    return {
        "transcribed": False,
        "audio_preserved": True,
        "engine": "indic_conformer_onnx",
        "language": lang,
        "transcript": "",
        "status": "pack_configuration_required",
        "message": (
            "ONNX files detected in models/asr/indic-conformer/. Configure matching "
            "tokenizer vocabulary and language_masks.json to enable local decoding."
        ),
    }
