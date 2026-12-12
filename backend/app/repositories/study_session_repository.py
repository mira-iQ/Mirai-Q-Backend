"""Queries for Space study sessions."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from ..extensions import db
from ..models import StudySession
from .base import BaseRepository


class StudySessionRepository(BaseRepository[StudySession]):
    model = StudySession

    @staticmethod
    def for_space(space_id: uuid.UUID):
        return (
            select(StudySession)
            .where(
                StudySession.space_id == space_id,
                StudySession.deleted_at.is_(None),
            )
            .order_by(StudySession.starts_at.asc())
        )

    @staticmethod
    def get_active(session_id: uuid.UUID) -> StudySession | None:
        return db.session.scalar(
            select(StudySession).where(
                StudySession.id == session_id,
                StudySession.deleted_at.is_(None),
            )
        )
