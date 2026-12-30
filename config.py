"""FIELDGENIUS application configuration."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Base configuration for FIELDGENIUS offline-first Flask server."""

    BASE_DIR = BASE_DIR
    APP_NAME = "FIELDGENIUS"
    APP_VERSION = "1.0.0-mvp"
    ASSET_VERSION = "20261230v13"
    SEND_FILE_MAX_AGE_DEFAULT = 0

    SECRET_KEY = os.getenv("SECRET_KEY", "fieldgenius-local-dev-key")
    DEBUG = os.getenv("FLASK_DEBUG", "true").lower() in ("1", "true", "yes")
    HOST = os.getenv("FLASK_HOST", "127.0.0.1")
    PORT = int(os.getenv("FLASK_PORT", "5000"))

    # Session cookie security defaults
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("FORCE_SECURE_COOKIES", "false").lower() in (
        "1",
        "true",
        "yes",
    )

    # Optional local trusted TLS cert paths (gitignored under instance/certs/)
    SSL_CERT_FILE = os.getenv("SSL_CERT_FILE", "").strip()
    SSL_KEY_FILE = os.getenv("SSL_KEY_FILE", "").strip()

    # Runtime storage directories (local-only, gitignored)
    INSTANCE_DIR = BASE_DIR / "instance"
    DATABASE_PATH = INSTANCE_DIR / "fieldgenius.db"
    UPLOAD_DIR = INSTANCE_DIR / "uploads"
    REPORT_DIR = INSTANCE_DIR / "reports"
    CERTS_DIR = INSTANCE_DIR / "certs"
    MODELS_DIR = BASE_DIR / "models"

    # Upload limits (25 MB to safely accommodate mobile camera image + audio note)
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
    ALLOWED_AUDIO_EXTENSIONS = {"webm", "ogg", "mp4", "m4a", "wav"}

    # Optional online Gemini Vision configuration (never required for core offline workflow)
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

    @classmethod
    def ensure_directories(cls) -> None:
        """Create required runtime directories if they do not exist."""
        for directory in (
            cls.INSTANCE_DIR,
            cls.UPLOAD_DIR,
            cls.REPORT_DIR,
            cls.MODELS_DIR,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    @classmethod
    def has_local_ai_model(cls) -> bool:
        """Return True if at least one local ONNX model file exists in models/."""
        if not cls.MODELS_DIR.exists():
            return False
        return any(cls.MODELS_DIR.glob("*.onnx"))

    @classmethod
    def is_gemini_configured(cls) -> bool:
        """Return True when GEMINI_API_KEY is present in environment (never exposed to clients)."""
        return bool(cls.GEMINI_API_KEY)
