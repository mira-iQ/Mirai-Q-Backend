"""Assignment lifecycle and append-only submissions."""

from __future__ import annotations

import uuid

from ..errors import Forbidden, NotFound
from ..extensions import db
from ..models import Assignment, AssignmentSubmission, User, bump_version, utcnow
from ..policies import (
    can_create_assignment,
    can_edit_assignment,
    can_manage_members,
    can_submit_assignment,
    can_view_assignment,
)
from ..repositories import AssignmentRepository
from ..utils.pagination import paginate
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
    db.session.commit()
    return assignment


def delete_assignment(user: User, assignment_id: uuid.UUID) -> None:
    assignment = get_assignment(user, assignment_id)
    if not can_edit_assignment(user, assignment):
        raise Forbidden("You cannot delete this assignment")
    assignment.deleted_at = utcnow()
    bump_version(assignment)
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
