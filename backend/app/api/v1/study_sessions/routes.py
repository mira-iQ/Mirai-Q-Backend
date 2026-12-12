"""Space study session routes."""

from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ....extensions import limiter
from ....schemas.study_session import (
    StudySessionCreateSchema,
    StudySessionUpdateSchema,
    study_session_schema,
    study_sessions_schema,
)
from ....services import study_session_service
from ....utils.pagination import parse_pagination

bp = Blueprint("study_sessions", __name__)


@bp.get("/spaces/<uuid:space_id>/study-sessions")
@jwt_required()
def list_sessions(space_id: uuid.UUID):
    page, per_page = parse_pagination()
    items, meta = study_session_service.list_sessions(
        current_user, space_id, page, per_page
    )
    return jsonify({"study_sessions": study_sessions_schema.dump(items), "meta": meta})


@bp.post("/spaces/<uuid:space_id>/study-sessions")
@jwt_required()
@limiter.limit("60 per hour")
def create_session(space_id: uuid.UUID):
    data = StudySessionCreateSchema().load(request.get_json(silent=True) or {})
    session = study_session_service.create_session(current_user, space_id, data)
    return jsonify({"study_session": study_session_schema.dump(session)}), 201


@bp.get("/study-sessions/<uuid:session_id>")
@jwt_required()
def get_session(session_id: uuid.UUID):
    session = study_session_service.get_session(current_user, session_id)
    return jsonify({"study_session": study_session_schema.dump(session)})


@bp.patch("/study-sessions/<uuid:session_id>")
@jwt_required()
def update_session(session_id: uuid.UUID):
    data = StudySessionUpdateSchema().load(request.get_json(silent=True) or {})
    session = study_session_service.update_session(current_user, session_id, data)
    return jsonify({"study_session": study_session_schema.dump(session)})


@bp.delete("/study-sessions/<uuid:session_id>")
@jwt_required()
def delete_session(session_id: uuid.UUID):
    study_session_service.delete_session(current_user, session_id)
    return jsonify({"message": "Study session deleted"})
