"""Assignment lifecycle and append-only submissions."""

from __future__ import annotations

import uuid

from ..errors import Forbidden, NotFound
from ..extensions import db
from ..models import Assignment, AssignmentSubmission, User, bump_version, utcnow
from ..models.constants import CHANGE_CREATE, CHANGE_DELETE, CHANGE_UPDATE
from ..policies import (
    can_create_assignment,
    can_edit_assignment,
    can_manage_members,
    can_submit_assignment,
    can_view_assignment,
)
from ..repositories import AssignmentRepository
from ..schemas.assignment import assignment_schema, submission_schema
from ..utils.pagination import paginate
from .change_log_service import record_space_change, record_user_change
from .space_service import get_member_space


def list_assignments(user: User, space_id: uuid.UUID, page: int, per_page: int):
    space = get_member_space(user, space_id)
    return paginate(AssignmentRepository.for_space(space.id), page, per_page)


def get_assignment(user: User, assignment_id: uuid.UUID) -> Assignment:
    assignment = AssignmentRepository.get_active(assignment_id)
    if assignment is None or not can_view_assignment(user, assignment):
        raise NotFound("Assignment not found")
    return assignment


def create_assignment(user: User, space_id: uuid.UUID, data: dict) -> Assignment:
    space = get_member_space(user, space_id)
    if not can_create_assignment(user, space):
        raise Forbidden("You cannot create assignments in this Space")

    assignment = Assignment(
        space_id=space.id,
        created_by=user.id,
        title=data["title"],
        instructions=data.get("instructions"),
        due_at=data.get("due_at"),
    )
    db.session.add(assignment)
    db.session.flush()
    entity = assignment_schema.dump(assignment)
    record_space_change(
        space.id,
        entity_type="assignment",
        entity_id=assignment.id,
        operation=CHANGE_CREATE,
        version=assignment.version,
        actor_id=user.id,
        payload=entity,
    )
    db.session.commit()
    return assignment


def update_assignment(
    user: User, assignment_id: uuid.UUID, data: dict
) -> Assignment:
    assignment = get_assignment(user, assignment_id)
    if not can_edit_assignment(user, assignment):
        raise Forbidden("You cannot edit this assignment")

    for field in ("title", "instructions", "due_at"):
        if field in data:
            setattr(assignment, field, data[field])
    bump_version(assignment)
    db.session.flush()
    entity = assignment_schema.dump(assignment)
    record_space_change(
        assignment.space_id,
        entity_type="assignment",
        entity_id=assignment.id,
        operation=CHANGE_UPDATE,
        version=assignment.version,
        actor_id=user.id,
        payload=entity,
    )
    db.session.commit()
    return assignment


def delete_assignment(user: User, assignment_id: uuid.UUID) -> None:
    assignment = get_assignment(user, assignment_id)
    if not can_edit_assignment(user, assignment):
        raise Forbidden("You cannot delete this assignment")
    assignment.deleted_at = utcnow()
    bump_version(assignment)
    db.session.flush()
    record_space_change(
        assignment.space_id,
        entity_type="assignment",
        entity_id=assignment.id,
        operation=CHANGE_DELETE,
        version=assignment.version,
        actor_id=user.id,
        payload={"id": str(assignment.id), "deleted": True},
    )
    db.session.commit()


def submit_assignment(
    user: User, assignment_id: uuid.UUID, answer: str
) -> AssignmentSubmission:
    assignment = get_assignment(user, assignment_id)
    if not can_submit_assignment(user, assignment):
        raise Forbidden("You cannot submit this assignment")

    submission = AssignmentSubmission(
        assignment_id=assignment.id, user_id=user.id, answer=answer
    )
    db.session.add(submission)
    db.session.flush()
    entity = submission_schema.dump(submission)
    record_user_change(
        user.id,
        entity_type="submission",
        entity_id=submission.id,
        operation=CHANGE_CREATE,
        space_id=assignment.space_id,
        actor_id=user.id,
        payload=entity,
    )
    db.session.commit()
    return submission


def list_submissions(user: User, assignment_id: uuid.UUID):
    """Managers and the assignment creator see all submissions; members see own."""
    assignment = get_assignment(user, assignment_id)
    see_all = assignment.created_by == user.id or can_manage_members(
        user, assignment.space
    )
    stmt = AssignmentRepository.submissions(
        assignment.id, None if see_all else user.id
    )
    return list(db.session.scalars(stmt).all()), see_all
