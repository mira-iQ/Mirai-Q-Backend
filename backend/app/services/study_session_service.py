"""Study session scheduling inside a Space."""

from __future__ import annotations

import uuid

from ..errors import Forbidden, NotFound, ValidationFailed
from ..extensions import db
from ..models import StudySession, User, bump_version, ensure_utc, utcnow
from ..models.constants import CHANGE_CREATE, CHANGE_DELETE, CHANGE_UPDATE
from ..policies import can_create_study_session, can_edit_study_session, can_view_space
from ..repositories import StudySessionRepository
from ..schemas.study_session import study_session_schema
from ..utils.pagination import paginate
from .change_log_service import record_space_change
from .space_service import get_member_space


def list_sessions(user: User, space_id: uuid.UUID, page: int, per_page: int):
    space = get_member_space(user, space_id)
    return paginate(StudySessionRepository.for_space(space.id), page, per_page)


def get_session(user: User, session_id: uuid.UUID) -> StudySession:
    session = StudySessionRepository.get_active(session_id)
    if session is None or not can_view_space(user, session.space):
        raise NotFound("Study session not found")
    return session


def _check_times(session: StudySession, data: dict) -> None:
    starts = ensure_utc(data.get("starts_at", session.starts_at))
    if "ends_at" in data:
        ends = ensure_utc(data["ends_at"])
    else:
        ends = ensure_utc(session.ends_at)
    if ends is not None and ends <= starts:
        raise ValidationFailed("ends_at must be after starts_at")


def create_session(user: User, space_id: uuid.UUID, data: dict) -> StudySession:
    space = get_member_space(user, space_id)
    if not can_create_study_session(user, space):
        raise Forbidden("You cannot schedule study sessions in this Space")

    session = StudySession(
        space_id=space.id,
        created_by=user.id,
        title=data["title"],
        starts_at=data["starts_at"],
        ends_at=data.get("ends_at"),
    )
    db.session.add(session)
    db.session.flush()
    entity = study_session_schema.dump(session)
    record_space_change(
        space.id,
        entity_type="study_session",
        entity_id=session.id,
        operation=CHANGE_CREATE,
        version=session.version,
        actor_id=user.id,
        payload=entity,
    )
    db.session.commit()
    return session


def update_session(user: User, session_id: uuid.UUID, data: dict) -> StudySession:
    session = get_session(user, session_id)
    if not can_edit_study_session(user, session):
        raise Forbidden("You cannot edit this study session")

    _check_times(session, data)
    for field in ("title", "starts_at", "ends_at"):
        if field in data:
            setattr(session, field, data[field])
    bump_version(session)
    db.session.flush()
    entity = study_session_schema.dump(session)
    record_space_change(
        session.space_id,
        entity_type="study_session",
        entity_id=session.id,
        operation=CHANGE_UPDATE,
        version=session.version,
        actor_id=user.id,
        payload=entity,
    )
    db.session.commit()
    return session


def delete_session(user: User, session_id: uuid.UUID) -> None:
    session = get_session(user, session_id)
    if not can_edit_study_session(user, session):
        raise Forbidden("You cannot delete this study session")
    session.deleted_at = utcnow()
    bump_version(session)
    db.session.flush()
    record_space_change(
        session.space_id,
        entity_type="study_session",
        entity_id=session.id,
        operation=CHANGE_DELETE,
        version=session.version,
        actor_id=user.id,
        payload={"id": str(session.id), "deleted": True},
    )
    db.session.commit()
