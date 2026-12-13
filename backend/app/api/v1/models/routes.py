"""Approved model catalog route."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from ....extensions import limiter
from ....services import model_catalog_service

bp = Blueprint("models", __name__)


@bp.get("/models/catalog")
@limiter.limit("120 per minute")
def list_catalog():
    query = request.args.get("q")
    if query is not None:
        query = query[:100]
    model_format = request.args.get("format")
    models, version = model_catalog_service.list_models(query, model_format)
    return jsonify(
        {"models": models, "count": len(models), "catalog_version": version}
    )
