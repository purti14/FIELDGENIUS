"""Language pack registry and on-demand offline OCR pack download API."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

from flask import Blueprint, jsonify, request

from config import Config
from services.asr_engine import get_asr_status

language_bp = Blueprint("language_api", __name__, url_prefix="/api/languages")

REGISTRY_PATH = Config.BASE_DIR / "static" / "i18n" / "languages.json"
TESS_VENDOR_DIR = Config.BASE_DIR / "static" / "vendor" / "tesseract"
TESSDATA_FAST_URL = "https://tessdata.projectnaptha.com/4.0.0_fast/{code}.traineddata.gz"

DOWNLOADABLE_OCR_CODES = {
    "eng", "hin", "asm", "ben", "guj", "kan", "mal", "mar",
    "nep", "ori", "pan", "san", "snd", "tam", "tel", "urd",
}


def _cached_ocr_codes() -> set[str]:
    if not TESS_VENDOR_DIR.exists():
        return set()
    return {p.name.replace(".traineddata.gz", "") for p in TESS_VENDOR_DIR.glob("*.traineddata.gz")}


@language_bp.get("")
def get_language_packs():
    """Return the 22+1 language registry with real local cache & ASR add-on status."""
    raw = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    cached = _cached_ocr_codes()
    asr_info = get_asr_status()

    languages = []
    for lang in raw.get("languages", []):
        item = dict(lang)
        ocr_code = item.get("ocr_code")
        if ocr_code and ocr_code in cached and item.get("ocr_status") in ("cached", "downloadable"):
            item["ocr_status"] = "cached"
        if item.get("indicconformer_supported") and asr_info["local_asr_ready"]:
            item["asr_status"] = "local_asr_ready"
        languages.append(item)

    return jsonify(
        {
            "languages": languages,
            "cached_ocr_codes": sorted(cached),
            "asr_status": asr_info,
        }
    )


@language_bp.post("/download-ocr")
def download_ocr_pack():
    """Download an official tessdata_fast Indian OCR pack locally for future offline use."""
    payload = request.get_json(silent=True) or {}
    code = (payload.get("ocr_code") or "").strip().lower()

    if code not in DOWNLOADABLE_OCR_CODES:
        return jsonify({"error": f"OCR pack '{code}' is not an official downloadable tessdata_fast pack."}), 400

    TESS_VENDOR_DIR.mkdir(parents=True, exist_ok=True)
    dest: Path = TESS_VENDOR_DIR / f"{code}.traineddata.gz"
    if dest.exists() and dest.stat().st_size > 1000:
        return jsonify({"status": "already_cached", "ocr_code": code, "size_bytes": dest.stat().st_size})

    url = TESSDATA_FAST_URL.format(code=code)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "FIELDGENIUS-OCRPack/1.0"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = resp.read()
        dest.write_bytes(data)
    except OSError as exc:
        return (
            jsonify(
                {
                    "status": "ephemeral_or_readonly",
                    "ocr_code": code,
                    "error": (
                        f"Server filesystem is read-only or ephemeral ({exc}); "
                        "English & Hindi OCR packs are bundled in the image."
                    ),
                }
            ),
            503,
        )
    except Exception as exc:
        return jsonify({"error": f"Unable to download OCR pack '{code}' while offline or blocked: {exc}"}), 503

    return jsonify(
        {
            "status": "downloaded",
            "ocr_code": code,
            "size_bytes": len(data),
            "ephemeral_notice": Config.IS_PRODUCTION,
        }
    ), 201
