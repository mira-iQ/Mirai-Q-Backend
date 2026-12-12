"""Queries for assignments and append-only submissions."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from ..extensions import db
from ..models import Assignment, AssignmentSubmission
from .base import BaseRepository


class AssignmentRepository(BaseRepository[Assignment]):
    model = Assignment

    @staticmethod
    def for_space(space_id: uuid.UUID):
        return (
            select(Assignment)
            .where(
                Assignment.space_id == space_id, Assignment.deleted_at.is_(None)
            )
            .order_by(Assignment.created_at.desc())
        )

    @staticmethod
    def get_active(
        assignment_id: uuid.UUID, space_id: uuid.UUID | None = None
    ) -> Assignment | None:
        stmt = select(Assignment).where(
            Assignment.id == assignment_id, Assignment.deleted_at.is_(None)
        )
        if space_id is not None:
            stmt = stmt.where(Assignment.space_id == space_id)
        return db.session.scalar(stmt)

    @staticmethod
    def submissions(assignment_id: uuid.UUID, user_id: uuid.UUID | None = None):
        stmt = select(AssignmentSubmission).where(
            AssignmentSubmission.assignment_id == assignment_id
        )
        if user_id is not None:
            stmt = stmt.where(AssignmentSubmission.user_id == user_id)
        return stmt.order_by(AssignmentSubmission.submitted_at.asc())
