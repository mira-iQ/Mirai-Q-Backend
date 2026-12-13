"""Routes for explicitly shared agent runs."""

from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ....extensions import limiter
from ....schemas.shared_run import (
    SharedRunCreateSchema,
    shared_run_schema,
    shared_runs_schema,
)
from ....services import shared_run_service
from ....utils.pagination import parse_pagination

bp = Blueprint("shared_runs", __name__)


@bp.get("/spaces/<uuid:space_id>/shared-agent-runs")
@jwt_required()
def list_shared_runs(space_id: uuid.UUID):
    page, per_page = parse_pagination()
    items, meta = shared_run_service.list_runs(current_user, space_id, page, per_page)
    return jsonify({"shared_agent_runs": shared_runs_schema.dump(items), "meta": meta})


@bp.post("/spaces/<uuid:space_id>/shared-agent-runs")
@jwt_required()
@limiter.limit("60 per hour")
def share_agent_run(space_id: uuid.UUID):
    data = SharedRunCreateSchema().load(request.get_json(silent=True) or {})
    run, created = shared_run_service.share_run(current_user, space_id, data)
    return (
        jsonify({"shared_agent_run": shared_run_schema.dump(run)}),
        201 if created else 200,
    )
