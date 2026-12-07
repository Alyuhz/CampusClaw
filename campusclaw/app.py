from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from flask import Flask, render_template

from . import (
    api_docs,
    assistant,
    auth,
    conversations,
    grades,
    guidance,
    learning,
    materials,
    mcp_management,
    search,
    telemetry,
)
from .config import load_config
from .db import close_db, database_is_ready, init_db, ready_for_traffic
from .http import api_response, configure_logging, register_http


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.update(load_config(test_config))
    app.config["MAX_CONTENT_LENGTH"] = int(app.config["MAX_UPLOAD_BYTES"]) + 65_536
    app.json.ensure_ascii = False
    configure_logging(app)

    app.teardown_appcontext(close_db)
    init_db(app)
    telemetry.register_metrics(app)
    register_http(app)
    app.before_request(auth.protect_api)

    app.register_blueprint(auth.bp)
    app.register_blueprint(materials.bp)
    app.register_blueprint(search.bp)
    app.register_blueprint(assistant.bp)
    app.register_blueprint(api_docs.bp)
    app.register_blueprint(guidance.bp)
    app.register_blueprint(learning.bp)
    app.register_blueprint(grades.bp)
    app.register_blueprint(conversations.bp)
    app.register_blueprint(mcp_management.bp)

    @app.get("/health")
    def health() -> tuple:
        database_status = "ok" if database_is_ready() else "unavailable"
        status = 200 if database_status == "ok" else 503
        return api_response(
            {
                "status": "ok" if status == 200 else "degraded",
                "version": app.config["APP_VERSION"],
                "time": datetime.now(UTC).replace(microsecond=0).isoformat(),
                "dependencies": {"database": database_status},
            },
            status=status,
        )

    @app.get("/ready")
    def ready() -> tuple:
        available = ready_for_traffic()
        return api_response({"ready": available}, status=200 if available else 503)

    @app.get("/")
    def index() -> str:
        return render_template("index.html", version=app.config["APP_VERSION"])

    return app
