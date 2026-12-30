"""FIELDGENIUS Flask application entry point (Local SQLite + Cloud Production)."""

from __future__ import annotations

import argparse
from pathlib import Path

from flask import Flask, jsonify, request
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from database.db import close_db, init_db
from routes.asr_api import asr_bp
from routes.auth_api import auth_bp
from routes.health_api import health_bp
from routes.inspection_api import inspection_bp
from routes.knowledge_api import knowledge_bp
from routes.language_api import language_bp
from routes.pages import pages_bp
from routes.report_api import report_bp
from routes.sync_api import sync_bp
from services.auth import auth_required_guard, ensure_csrf_token, load_current_user


def create_app() -> Flask:
    """Create and configure the FIELDGENIUS Flask application."""
    if Config.IS_PRODUCTION and Config.SECRET_KEY == "fieldgenius-local-dev-key-change-me":
        raise RuntimeError(
            "Production startup blocked: set a strong random SECRET_KEY environment variable."
        )

    Config.ensure_directories()
    if not Config.SKIP_STARTUP_DB_INIT:
        init_db()

    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.config.from_object(Config)

    # Trust reverse-proxy TLS headers (Render / Cloudflare) for secure cookies and URLs
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)  # type: ignore[method-assign]

    # Register teardown, auth/CSRF guard, and blueprints
    app.teardown_appcontext(close_db)
    app.before_request(auth_required_guard)
    app.register_blueprint(auth_bp)
    app.register_blueprint(pages_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(inspection_bp)
    app.register_blueprint(knowledge_bp)
    app.register_blueprint(asr_bp)
    app.register_blueprint(language_bp)
    app.register_blueprint(report_bp)
    app.register_blueprint(sync_bp)

    @app.context_processor
    def inject_template_globals():
        return {
            "asset_version": Config.ASSET_VERSION,
            "current_user": load_current_user(),
            "auth_required": Config.AUTH_REQUIRED,
            "csrf_token": ensure_csrf_token(),
        }

    @app.after_request
    def add_security_and_cache_headers(response):
        path = request.path or ""
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if Config.IS_PRODUCTION:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )

        if path.startswith("/static/vendor/") or path.startswith("/static/fonts/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif (
            path.startswith("/static/i18n/")
            or path.startswith("/static/js/")
            or path.startswith("/static/css/")
        ):
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

    @app.errorhandler(413)
    def payload_too_large(_err):
        return (
            jsonify(
                {
                    "error": "Uploaded file exceeds the 25 MB maximum size limit.",
                    "status": "payload_too_large",
                }
            ),
            413,
        )

    @app.errorhandler(500)
    def internal_server_error(_err):
        if (request.path or "").startswith("/api/"):
            return jsonify({"error": "Internal server error.", "status": "error"}), 500
        return "Internal server error.", 500

    return app


app = create_app()


def _resolve_ssl_context(use_https: bool, cert_arg: str, key_arg: str):
    """Resolve HTTPS SSL context: explicit/local CA cert first, adhoc fallback."""
    if not use_https and not cert_arg and not Config.SSL_CERT_FILE:
        return None

    cert_path = Path(cert_arg or Config.SSL_CERT_FILE) if (cert_arg or Config.SSL_CERT_FILE) else None
    key_path = Path(key_arg or Config.SSL_KEY_FILE) if (key_arg or Config.SSL_KEY_FILE) else None

    if cert_path and key_path and cert_path.exists() and key_path.exists():
        print(f"[FIELDGENIUS] Using TLS certificate: {cert_path}")
        return (str(cert_path), str(key_path))

    default_cert = Config.CERTS_DIR / "server.crt"
    default_key = Config.CERTS_DIR / "server.key"
    if default_cert.exists() and default_key.exists():
        print(f"[FIELDGENIUS] Using local dev CA-signed TLS certificate: {default_cert}")
        return (str(default_cert), str(default_key))

    print(
        "[FIELDGENIUS] Using ad-hoc self-signed HTTPS certificate. "
        "Note: Chrome allows Camera/Mic on self-signed certs but blocks Service Worker offline caching "
        "unless using a trusted cert (run scripts/generate_local_ca.py or adb reverse localhost)."
    )
    return "adhoc"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run FIELDGENIUS Flask server.")
    parser.add_argument("--host", default=Config.HOST, help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=Config.PORT, help="Bind port (default: 5000)")
    parser.add_argument(
        "--https",
        action="store_true",
        help="Serve over HTTPS (uses instance/certs/server.crt if present, else ad-hoc cert).",
    )
    parser.add_argument("--cert", default="", help="Optional path to TLS certificate PEM.")
    parser.add_argument("--key", default="", help="Optional path to TLS private key PEM.")
    args = parser.parse_args()

    ssl_context = _resolve_ssl_context(args.https, args.cert, args.key)
    app.run(
        host=args.host,
        port=args.port,
        debug=Config.DEBUG,
        ssl_context=ssl_context,
    )
