"""Handlers for offline-capable sync operations.

Each handler validates permissions and versions at sync time, mutates the
session, and writes a change-log entry. Handlers never commit: the batch
processor owns the transaction and the idempotency receipt.
"""

from __future__ import annotations

import uuid

from marshmallow import ValidationError

from ..extensions import db
from ..models import (
    Assignment,
    AssignmentSubmission,
    Notification,
    StudySession,
    User,
    bump_version,
    ensure_utc,
    utcnow,
)
from ..models.constants import (
    CHANGE_CREATE,
    CHANGE_DELETE,
    CHANGE_UPDATE,
    SCOPE_SPACE,
    SCOPE_USER,
)
from ..policies import (
    can_create_assignment,
    can_create_study_session,
    can_edit_assignment,
    can_edit_study_session,
    can_submit_assignment,
)
from ..repositories import AssignmentRepository, SpaceRepository, StudySessionRepository
from ..schemas.assignment import (
    AssignmentCreateSchema,
    AssignmentUpdateSchema,
    SubmissionCreateSchema,
    assignment_schema,
    submission_schema,
)
from ..schemas.study_session import (
    StudySessionCreateSchema,
    StudySessionUpdateSchema,
    study_session_schema,
)
from ..services.change_log_service import record_change
from .registry import SyncConflict, SyncRejected, applied, register


def _payload(operation: dict) -> dict:
    payload = operation.get("payload")
    if not isinstance(payload, dict):
        raise SyncRejected("payload must be an object", code="validation_failed")
    return payload


def _entity_id(operation: dict) -> uuid.UUID:
    identifier = operation.get("entity_id")
    if identifier is None:
        raise SyncRejected("entity_id is required", code="validation_failed")
    return identifier


def _base_version(operation: dict) -> int:
    version = operation.get("base_version")
    if version is None:
        raise SyncRejected("base_version is required", code="validation_failed")
    return int(version)


def _uuid_or_reject(value, field: str) -> uuid.UUID:
    if value is None:
        raise SyncRejected(f"{field} is required", code="validation_failed")
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError) as exc:
        raise SyncRejected(
            f"{field} must be a UUID", code="validation_failed"
        ) from exc


def _load(schema, payload: dict, *, drop: tuple[str, ...] = ()):
    data = {key: value for key, value in payload.items() if key not in drop}
    try:
        return schema.load(data)
    except ValidationError as exc:
        raise SyncRejected(
            "Invalid operation payload",
            code="validation_failed",
            details=exc.messages,
        ) from exc


def _space_for_create(user: User, payload: dict, allowed):
    space_id = _uuid_or_reject(payload.get("space_id"), "space_id")
    space = SpaceRepository.get_active(space_id)
    if space is None:
        raise SyncRejected("Space not found", code="not_found")
    if not allowed(user, space):
        raise SyncRejected(
            "You do not have permission to perform this operation", code="forbidden"
        )
    return space


def _reload_assignment(payload: dict, field: str) -> Assignment:
    identifier = _uuid_or_reject(payload.get(field), field)
    assignment = AssignmentRepository.get_active(identifier)
    if assignment is None:
        raise SyncRejected("Assignment not found", code="not_found")
    return assignment


def _check_assignment_version(operation: dict, assignment: Assignment) -> None:
    base = _base_version(operation)
    if assignment.version != base:
        raise SyncConflict(
            "Assignment was changed on the server",
            entity=assignment_schema.dump(assignment),
            server_version=assignment.version,
        )


@register("assignment.create")
def create_assignment(user: User, operation: dict) -> dict:
    entity_id = _entity_id(operation)
    payload = _payload(operation)
    data = _load(AssignmentCreateSchema(), payload, drop=("space_id",))
    space = _space_for_create(user, payload, can_create_assignment)

    if db.session.get(Assignment, entity_id) is not None:
        raise SyncConflict("An assignment with this id already exists")

    assignment = Assignment(
        id=entity_id,
        space_id=space.id,
        created_by=user.id,
        title=data["title"],
        instructions=data.get("instructions"),
        due_at=data.get("due_at"),
    )
    db.session.add(assignment)
    db.session.flush()

    entity = assignment_schema.dump(assignment)
    record_change(
        scope_type=SCOPE_SPACE,
        scope_id=space.id,
        space_id=space.id,
        entity_type="assignment",
        entity_id=str(assignment.id),
        operation=CHANGE_CREATE,
        version=assignment.version,
        actor_id=user.id,
        payload=entity,
    )
    return applied(operation, entity=entity, server_version=assignment.version)


@register("assignment.update")
def update_assignment(user: User, operation: dict) -> dict:
    entity_id = _entity_id(operation)
    payload = _payload(operation)
    data = _load(AssignmentUpdateSchema(), payload)

    assignment = AssignmentRepository.get_active(entity_id)
    if assignment is None:
        raise SyncRejected("Assignment not found", code="not_found")
    if not can_edit_assignment(user, assignment):
        raise SyncRejected(
            "You cannot edit this assignment", code="forbidden"
        )
    _check_assignment_version(operation, assignment)

    for field in ("title", "instructions", "due_at"):
        if field in data:
            setattr(assignment, field, data[field])
    bump_version(assignment)
    db.session.flush()

    entity = assignment_schema.dump(assignment)
    record_change(
        scope_type=SCOPE_SPACE,
        scope_id=assignment.space_id,
        space_id=assignment.space_id,
        entity_type="assignment",
        entity_id=str(assignment.id),
        operation=CHANGE_UPDATE,
        version=assignment.version,
        actor_id=user.id,
        payload=entity,
    )
    return applied(operation, entity=entity, server_version=assignment.version)


@register("assignment.delete")
def delete_assignment(user: User, operation: dict) -> dict:
    assignment = AssignmentRepository.get_active(_entity_id(operation))
    if assignment is None:
        raise SyncRejected("Assignment not found", code="not_found")
    if not can_edit_assignment(user, assignment):
        raise SyncRejected(
            "You cannot delete this assignment", code="forbidden"
        )
    _check_assignment_version(operation, assignment)

    assignment.deleted_at = utcnow()
    bump_version(assignment)
    db.session.flush()

    entity = {"id": str(assignment.id), "deleted": True}
    record_change(
        scope_type=SCOPE_SPACE,
        scope_id=assignment.space_id,
        space_id=assignment.space_id,
        entity_type="assignment",
        entity_id=str(assignment.id),
        operation=CHANGE_DELETE,
        version=assignment.version,
        actor_id=user.id,
        payload=entity,
    )
    return applied(operation, entity=entity, server_version=assignment.version)


@register("assignment.submit")
def submit_assignment(user: User, operation: dict) -> dict:
    entity_id = _entity_id(operation)
    payload = _payload(operation)
    data = _load(SubmissionCreateSchema(), payload, drop=("assignment_id",))
    assignment = _reload_assignment(payload, "assignment_id")
    if not can_submit_assignment(user, assignment):
        raise SyncRejected("You cannot submit this assignment", code="forbidden")

    if db.session.get(AssignmentSubmission, entity_id) is not None:
        raise SyncConflict("A submission with this id already exists")

    submission = AssignmentSubmission(
        id=entity_id,
        assignment_id=assignment.id,
        user_id=user.id,
        answer=data["answer"],
    )
    db.session.add(submission)
    db.session.flush()

    entity = submission_schema.dump(submission)
    record_change(
        scope_type=SCOPE_USER,
        scope_id=user.id,
        space_id=assignment.space_id,
        entity_type="submission",
        entity_id=str(submission.id),
        operation=CHANGE_CREATE,
        version=None,
        actor_id=user.id,
        payload=entity,
    )
    return applied(operation, entity=entity)


def _check_session_times(session: StudySession, data: dict) -> None:
    starts = ensure_utc(data.get("starts_at", session.starts_at))
    if "ends_at" in data:
        ends = ensure_utc(data["ends_at"])
    else:
        ends = ensure_utc(session.ends_at)
    if ends is not None and ends <= starts:
        raise SyncRejected("ends_at must be after starts_at", code="validation_failed")


@register("study_session.create")
def create_study_session(user: User, operation: dict) -> dict:
    entity_id = _entity_id(operation)
    payload = _payload(operation)
    data = _load(StudySessionCreateSchema(), payload, drop=("space_id",))
    space = _space_for_create(user, payload, can_create_study_session)

    if db.session.get(StudySession, entity_id) is not None:
        raise SyncConflict("A study session with this id already exists")

    session = StudySession(
        id=entity_id,
        space_id=space.id,
        created_by=user.id,
        title=data["title"],
        starts_at=data["starts_at"],
        ends_at=data.get("ends_at"),
    )
    db.session.add(session)
    db.session.flush()

    entity = study_session_schema.dump(session)
    record_change(
        scope_type=SCOPE_SPACE,
        scope_id=space.id,
        space_id=space.id,
        entity_type="study_session",
        entity_id=str(session.id),
        operation=CHANGE_CREATE,
        version=session.version,
        actor_id=user.id,
        payload=entity,
    )
    return applied(operation, entity=entity, server_version=session.version)


@register("study_session.update")
def update_study_session(user: User, operation: dict) -> dict:
    entity_id = _entity_id(operation)
    payload = _payload(operation)
    data = _load(StudySessionUpdateSchema(), payload)

    session = StudySessionRepository.get_active(entity_id)
    if session is None:
        raise SyncRejected("Study session not found", code="not_found")
    if not can_edit_study_session(user, session):
        raise SyncRejected(
            "You cannot edit this study session", code="forbidden"
        )

    base = _base_version(operation)
    if session.version != base:
        raise SyncConflict(
            "Study session was changed on the server",
            entity=study_session_schema.dump(session),
            server_version=session.version,
        )

    _check_session_times(session, data)
    for field in ("title", "starts_at", "ends_at"):
        if field in data:
            setattr(session, field, data[field])
    bump_version(session)
    db.session.flush()

    entity = study_session_schema.dump(session)
    record_change(
        scope_type=SCOPE_SPACE,
        scope_id=session.space_id,
        space_id=session.space_id,
        entity_type="study_session",
        entity_id=str(session.id),
        operation=CHANGE_UPDATE,
        version=session.version,
        actor_id=user.id,
        payload=entity,
    )
    return applied(operation, entity=entity, server_version=session.version)


@register("study_session.delete")
def delete_study_session(user: User, operation: dict) -> dict:
    session = StudySessionRepository.get_active(_entity_id(operation))
    if session is None:
        raise SyncRejected("Study session not found", code="not_found")
    if not can_edit_study_session(user, session):
        raise SyncRejected(
            "You cannot delete this study session", code="forbidden"
        )

    base = _base_version(operation)
    if session.version != base:
        raise SyncConflict(
            "Study session was changed on the server",
            entity=study_session_schema.dump(session),
            server_version=session.version,
        )

    session.deleted_at = utcnow()
    bump_version(session)
    db.session.flush()

    entity = {"id": str(session.id), "deleted": True}
    record_change(
        scope_type=SCOPE_SPACE,
        scope_id=session.space_id,
        space_id=session.space_id,
        entity_type="study_session",
        entity_id=str(session.id),
        operation=CHANGE_DELETE,
        version=session.version,
        actor_id=user.id,
        payload=entity,
    )
    return applied(operation, entity=entity, server_version=session.version)


@register("notification.read")
def read_notification(user: User, operation: dict) -> dict:
    notification = db.session.get(Notification, _entity_id(operation))
    if notification is None or notification.user_id != user.id:
        raise SyncRejected("Notification not found", code="not_found")

    if notification.read_at is None:
        notification.read_at = utcnow()
        bump_version(notification)
        db.session.flush()

        read_at = ensure_utc(notification.read_at)
        entity = {
            "id": str(notification.id),
            "read_at": read_at.isoformat().replace("+00:00", "Z") if read_at else None,
        }
        record_change(
            scope_type=SCOPE_USER,
            scope_id=user.id,
            entity_type="notification",
            entity_id=str(notification.id),
            operation=CHANGE_UPDATE,
            version=notification.version,
            actor_id=user.id,
            payload=entity,
        )
    else:
        read_at = ensure_utc(notification.read_at)
        entity = {
            "id": str(notification.id),
            "read_at": read_at.isoformat().replace("+00:00", "Z") if read_at else None,
        }

    return applied(operation, entity=entity, server_version=notification.version)
