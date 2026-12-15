"""Optional online Gemini Vision visual observation advisor for FIELDGENIUS.

STRICT GUARANTEES:
- NEVER required for core offline inspection, OpenCV analysis, saving, or PDF export.
- API key is read strictly from environment variable GEMINI_API_KEY (never hardcoded).
- Gracefully handles missing API key, offline mode, timeouts, and API failures.
- Never fabricates results; clearly frames output as optional AI visual observations
  requiring human technician verification.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from config import Config

SYSTEM_PROMPT = """You are assisting a manufacturing and industrial maintenance technician reviewing a component photograph.
Provide concise, grounded visual observations based ONLY on what is visibly present in the image.
Rules:
- Never claim certified defect detection or fabricate numerical confidence/accuracy percentages.
- Distinguish clearly between visible surface features and suggested physical checks.
- Return strictly valid JSON with keys:
  "summary": string (2-3 concise sentences describing visible condition),
  "visible_features": array of up to 4 short strings describing visible cues (e.g. surface staining, bolts, nameplate, wear),
  "inspection_points": array of up to 4 practical physical checks the technician should verify on site,
  "safety_reminder": string (1 brief industrial safety check, e.g. LOTO/pressure/temperature)
"""


def analyze_with_gemini_vision(
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
    asset_tag: str = "",
    ocr_text: str = "",
    technician_notes: str = "",
) -> dict[str, Any]:
    """Run optional online Gemini Vision observation analysis.

    Returns a structured response with `available: bool`. Never raises uncaught errors
    that would block the inspection workflow.
    """
    if not Config.is_gemini_configured():
        return {
            "available": False,
            "status": "api_key_not_configured",
            "model": None,
            "observations": None,
            "message": (
                "Gemini Vision API key is not configured. Core inspection, OpenCV baseline "
                "indicators, Knowledge Memory, and PDF export operate fully offline without it."
            ),
        }

    try:
        from google import genai
        from google.genai import types
    except Exception as exc:
        return {
            "available": False,
            "status": "sdk_unavailable",
            "model": None,
            "observations": None,
            "message": f"google-genai SDK unavailable: {exc}",
        }

    context_lines = [SYSTEM_PROMPT]
    if asset_tag:
        context_lines.append(f"Component ID: {asset_tag}")
    if ocr_text:
        context_lines.append(f"OCR Nameplate Text: {ocr_text[:300]}")
    if technician_notes:
        context_lines.append(f"Technician Note (for context only): {technician_notes[:400]}")

    prompt = "\n".join(context_lines)

    try:
        client = genai.Client(api_key=Config.GEMINI_API_KEY)
        response = client.models.generate_content(
            model=Config.GEMINI_MODEL,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type or "image/jpeg"),
                prompt,
            ],
            config=types.GenerateContentConfig(
                temperature=0.2,
                response_mime_type="application/json",
            ),
        )
        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise ValueError("Empty response from Gemini Vision API.")

        parsed = json.loads(raw_text)
        observations = {
            "source": "gemini_vision_online",
            "model": Config.GEMINI_MODEL,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "summary": str(parsed.get("summary") or "").strip(),
            "visible_features": [
                str(x).strip() for x in (parsed.get("visible_features") or []) if str(x).strip()
            ][:5],
            "inspection_points": [
                str(x).strip() for x in (parsed.get("inspection_points") or []) if str(x).strip()
            ][:5],
            "safety_reminder": str(parsed.get("safety_reminder") or "").strip(),
            "disclaimer": (
                "Optional online Gemini Vision observations only — NOT confirmed defect detection "
                "or a substitute for technician inspection."
            ),
        }
        return {
            "available": True,
            "status": "ok",
            "model": Config.GEMINI_MODEL,
            "observations": observations,
            "message": f"Gemini Vision observations generated ({Config.GEMINI_MODEL}).",
        }
    except Exception as exc:
        return {
            "available": False,
            "status": "network_or_api_error",
            "model": Config.GEMINI_MODEL,
            "observations": None,
            "message": (
                f"Gemini Vision unavailable right now (offline or API error: {type(exc).__name__}). "
                "Local OpenCV indicators, IndexedDB storage, and PDF reports remain unaffected."
            ),
        }
