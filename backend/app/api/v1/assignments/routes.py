"""Space assignment and submission routes."""

from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ....extensions import limiter
from ....schemas.assignment import (
    AssignmentCreateSchema,
    AssignmentUpdateSchema,
    SubmissionCreateSchema,
    assignment_schema,
    assignments_schema,
    submission_schema,
    submissions_schema,
)
from ....services import assignment_service
from ....utils.pagination import parse_pagination

bp = Blueprint("assignments", __name__)


@bp.get("/spaces/<uuid:space_id>/assignments")
@jwt_required()
def list_assignments(space_id: uuid.UUID):
    page, per_page = parse_pagination()
    items, meta = assignment_service.list_assignments(
        current_user, space_id, page, per_page
    )
    return jsonify({"assignments": assignments_schema.dump(items), "meta": meta})


@bp.post("/spaces/<uuid:space_id>/assignments")
@jwt_required()
@limiter.limit("60 per hour")
def create_assignment(space_id: uuid.UUID):
    data = AssignmentCreateSchema().load(request.get_json(silent=True) or {})
    assignment = assignment_service.create_assignment(current_user, space_id, data)
    return jsonify({"assignment": assignment_schema.dump(assignment)}), 201


@bp.get("/assignments/<uuid:assignment_id>")
@jwt_required()
def get_assignment(assignment_id: uuid.UUID):
    assignment = assignment_service.get_assignment(current_user, assignment_id)
    return jsonify({"assignment": assignment_schema.dump(assignment)})


@bp.patch("/assignments/<uuid:assignment_id>")
@jwt_required()
def update_assignment(assignment_id: uuid.UUID):
    data = AssignmentUpdateSchema().load(request.get_json(silent=True) or {})
    assignment = assignment_service.update_assignment(
        current_user, assignment_id, data
    )
    return jsonify({"assignment": assignment_schema.dump(assignment)})


@bp.delete("/assignments/<uuid:assignment_id>")
@jwt_required()
def delete_assignment(assignment_id: uuid.UUID):
    assignment_service.delete_assignment(current_user, assignment_id)
    return jsonify({"message": "Assignment deleted"})


@bp.get("/assignments/<uuid:assignment_id>/submissions")
@jwt_required()
def list_submissions(assignment_id: uuid.UUID):
    submissions, see_all = assignment_service.list_submissions(
        current_user, assignment_id
    )
    return jsonify(
        {
            "submissions": submissions_schema.dump(submissions),
            "scope": "all" if see_all else "own",
        }
    )


@bp.post("/assignments/<uuid:assignment_id>/submissions")
@jwt_required()
@limiter.limit("60 per hour")
def submit_assignment(assignment_id: uuid.UUID):
    data = SubmissionCreateSchema().load(request.get_json(silent=True) or {})
    submission = assignment_service.submit_assignment(
        current_user, assignment_id, data["answer"]
    )
    return jsonify({"submission": submission_schema.dump(submission)}), 201
