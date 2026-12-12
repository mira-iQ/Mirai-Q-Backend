"""Join request routes for public Space membership."""

from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ....extensions import limiter
from ....schemas.space import (
    JoinRequestDecisionSchema,
    join_request_schema,
    join_requests_schema,
)
from ....services import join_request_service
from ....utils.pagination import parse_pagination

bp = Blueprint("join_requests", __name__)


@bp.post("/spaces/<uuid:space_id>/join-requests")
@jwt_required()
@limiter.limit("30 per hour")
def create_join_request(space_id: uuid.UUID):
    join_request, created = join_request_service.create_request(current_user, space_id)
    status = 201 if created else 200
    return jsonify({"request": join_request_schema.dump(join_request)}), status


@bp.get("/join-requests/incoming")
@jwt_required()
def incoming_requests():
    page, per_page = parse_pagination()
    items, meta = join_request_service.list_incoming(current_user, page, per_page)
    return jsonify({"requests": join_requests_schema.dump(items), "meta": meta})


@bp.get("/join-requests/mine")
@jwt_required()
def my_requests():
    page, per_page = parse_pagination()
    items, meta = join_request_service.list_mine(current_user, page, per_page)
    return jsonify({"requests": join_requests_schema.dump(items), "meta": meta})


@bp.post("/join-requests/<uuid:request_id>/decision")
@jwt_required()
def decide_request(request_id: uuid.UUID):
    data = JoinRequestDecisionSchema().load(request.get_json(silent=True) or {})
    join_request = join_request_service.decide_request(
        current_user, request_id, data["decision"]
    )
    return jsonify({"request": join_request_schema.dump(join_request)})


@bp.delete("/join-requests/<uuid:request_id>")
@jwt_required()
def cancel_request(request_id: uuid.UUID):
    join_request = join_request_service.cancel_request(current_user, request_id)
    return jsonify({"request": join_request_schema.dump(join_request)})
