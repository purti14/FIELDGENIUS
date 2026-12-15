"""FIELDGENIUS Flask application entry point."""

from __future__ import annotations

import argparse

from flask import Flask

from config import Config
from database.db import close_db, init_db
from routes.asr_api import asr_bp
from routes.health_api import health_bp
from routes.inspection_api import inspection_bp
from routes.knowledge_api import knowledge_bp
from routes.language_api import language_bp
from routes.pages import pages_bp
from routes.report_api import report_bp
from routes.sync_api import sync_bp


def create_app() -> Flask:
    """Create and configure the FIELDGENIUS Flask application."""
    Config.ensure_directories()
    init_db()

    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.config.from_object(Config)

    # Register teardown and blueprints (preserving all Day 1 routes)
    app.teardown_appcontext(close_db)
    app.register_blueprint(pages_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(inspection_bp)
    app.register_blueprint(knowledge_bp)
    app.register_blueprint(asr_bp)
    app.register_blueprint(language_bp)
    app.register_blueprint(report_bp)
    app.register_blueprint(sync_bp)

    @app.context_processor
    def inject_asset_version():
        return {"asset_version": Config.ASSET_VERSION}

    @app.after_request
    def add_cache_headers(response):
        from flask import request

        path = request.path or ""
        if path.startswith("/static/vendor/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif (
            path.startswith("/static/i18n/")
            or path.startswith("/static/js/")
            or path.startswith("/static/css/")
        ):
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

    return app


app = create_app()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run FIELDGENIUS local Flask server.")
    parser.add_argument("--host", default=Config.HOST, help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=Config.PORT, help="Bind port (default: 5000)")
    parser.add_argument(
        "--https",
        action="store_true",
        help="Serve with ad-hoc local HTTPS (required for smartphone Camera/Mic/SW over Wi-Fi).",
    )
    args = parser.parse_args()

    ssl_context = "adhoc" if args.https else None
    app.run(
        host=args.host,
        port=args.port,
        debug=Config.DEBUG,
        ssl_context=ssl_context,
    )
