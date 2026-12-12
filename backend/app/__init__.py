"""Mirai-Q REST API application factory.

Responsibilities of this service:
  * identity, Spaces, membership and collaboration records;
  * offline synchronization coordination (idempotent batches and cursors);
  * a curated, offline-cacheable on-device model catalog.

It is deliberately *not* in the critical path for private local inference:
the downloadable model and local RAG index work without this API.
"""

from __future__ import annotations

import os

from flask import Flask, jsonify

from .config import get_config
from .errors import register_error_handlers
from .extensions import cors, db, jwt, limiter, migrate
from .logging_config import configure_logging

__version__ = "0.1.0"


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(get_config(config_name))
    _validate_config(app)

    os.makedirs(app.instance_path, exist_ok=True)
    configure_logging(app)
    _init_extensions(app)
    register_error_handlers(app)
    _register_blueprints(app)
    _register_cli(app)

    # Import models so ORM metadata is populated for migrations and tests.
    from . import models  # noqa: F401

    @app.get("/healthz")
    def root_healthz():
        return jsonify({"status": "ok", "service": "miraiq-api"})

    return app


def _init_extensions(app: Flask) -> None:
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    from .api.v1.auth.jwt_handlers import register_jwt_handlers

    register_jwt_handlers()
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=False,
    )
    limiter.init_app(app)


def _register_blueprints(app: Flask) -> None:
    from .api.v1 import register_blueprints

    register_blueprints(app)


def _register_cli(app: Flask) -> None:
    from .cli import register_cli

    register_cli(app)


def _validate_config(app: Flask) -> None:
    if app.config.get("ENV") != "production":
        return
    secret = app.config.get("SECRET_KEY") or ""
    jwt_secret = app.config.get("JWT_SECRET_KEY") or ""
    if not secret or secret.startswith("dev-") or len(secret) < 32:
        raise RuntimeError("Production requires a strong SECRET_KEY (>= 32 chars)")
    if not jwt_secret or jwt_secret.startswith("dev-") or len(jwt_secret) < 32:
        raise RuntimeError("Production requires a strong JWT_SECRET_KEY (>= 32 chars)")
    if app.config.get("DEBUG"):
        raise RuntimeError("DEBUG must be disabled in production")
