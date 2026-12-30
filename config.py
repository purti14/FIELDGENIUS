"""FIELDGENIUS application configuration (Local Offline-First + Cloud Production)."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Base configuration supporting both local offline SQLite and cloud PostgreSQL/R2."""

    BASE_DIR = BASE_DIR
    APP_NAME = "FIELDGENIUS"
    APP_VERSION = "1.1.0-cloud"
    ASSET_VERSION = "20261231v14"
    SEND_FILE_MAX_AGE_DEFAULT = 0

    APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
    IS_PRODUCTION = APP_ENV == "production" or bool(os.getenv("RENDER", "").strip())

    SECRET_KEY = os.getenv("SECRET_KEY", "fieldgenius-local-dev-key").strip()
    DEBUG = (
        False
        if IS_PRODUCTION
        else os.getenv("FLASK_DEBUG", "true").lower() in ("1", "true", "yes")
    )
    HOST = os.getenv("FLASK_HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", os.getenv("FLASK_PORT", "5000")))

    # Session cookie security defaults
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = (
        True
        if IS_PRODUCTION
        else os.getenv("FORCE_SECURE_COOKIES", "false").lower() in ("1", "true", "yes")
    )
    PERMANENT_SESSION_LIFETIME = int(os.getenv("SESSION_LIFETIME_DAYS", "14")) * 86400

    # Database configuration: leave DATABASE_URL blank for local SQLite; set postgresql:// for Supabase
    DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
    SKIP_STARTUP_DB_INIT = os.getenv("SKIP_STARTUP_DB_INIT", "false").lower() in (
        "1",
        "true",
        "yes",
    )

    # Media storage configuration: "local" (instance/uploads) or "r2" / "s3" (Cloudflare R2 / Supabase S3)
    STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local").strip().lower()
    R2_ACCOUNT_ID = os.getenv("R2_ACCOUNT_ID", "").strip()
    R2_ENDPOINT_URL = os.getenv("R2_ENDPOINT_URL", "").strip()
    R2_ACCESS_KEY_ID = os.getenv("R2_ACCESS_KEY_ID", "").strip()
    R2_SECRET_ACCESS_KEY = os.getenv("R2_SECRET_ACCESS_KEY", "").strip()
    R2_BUCKET_NAME = os.getenv("R2_BUCKET_NAME", "").strip()
    R2_REGION = os.getenv("R2_REGION", "auto").strip()
    R2_PRESIGN_EXPIRY_SEC = int(os.getenv("R2_PRESIGN_EXPIRY_SEC", "900"))

    # Authentication toggle: enabled automatically in production or when AUTH_REQUIRED=true
    AUTH_REQUIRED = (
        True
        if IS_PRODUCTION
        else os.getenv("AUTH_REQUIRED", "false").lower() in ("1", "true", "yes")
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
    def is_postgres(cls) -> bool:
        """Return True when configured to use PostgreSQL (e.g., Supabase)."""
        return cls.DATABASE_URL.startswith(("postgres://", "postgresql://"))

    @classmethod
    def is_r2_storage(cls) -> bool:
        """Return True when configured to persist media in S3-compatible R2/Supabase Storage."""
        return cls.STORAGE_BACKEND in ("r2", "s3") and bool(
            cls.R2_BUCKET_NAME and cls.R2_ACCESS_KEY_ID and cls.R2_SECRET_ACCESS_KEY
        )

    @classmethod
    def resolved_s3_endpoint(cls) -> str:
        """Return explicit R2/S3 endpoint URL or construct standard Cloudflare R2 endpoint."""
        if cls.R2_ENDPOINT_URL:
            return cls.R2_ENDPOINT_URL
        if cls.R2_ACCOUNT_ID:
            return f"https://{cls.R2_ACCOUNT_ID}.r2.cloudflarestorage.com"
        return ""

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
