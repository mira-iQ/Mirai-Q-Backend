"""Health and readiness endpoints.

Health checks are intentionally unauthenticated and cheap. The readiness
probe verifies the database connection but never exposes configuration.
"""

from __future__ import annotations

from flask import Blueprint, jsonify
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from ....extensions import db

bp = Blueprint("health", __name__)


@bp.get("")
@bp.get("/")
def health():
    from app import __version__

    return jsonify({"status": "ok", "service": "miraiq-api", "version": __version__})


@bp.get("/ready")
def readiness():
    try:
        db.session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return jsonify({"status": "unavailable", "database": "down"}), 503
    return jsonify({"status": "ready", "database": "up"})
