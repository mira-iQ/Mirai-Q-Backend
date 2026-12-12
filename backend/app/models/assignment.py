"""Assignments and append-only assignment submissions."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .base import (
    GUID,
    SoftDeleteMixin,
    TimestampMixin,
    UUIDMixin,
    VersionMixin,
    utcnow,
)


class Assignment(db.Model, UUIDMixin, TimestampMixin, VersionMixin, SoftDeleteMixin):
    __tablename__ = "assignments"

    space_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("spaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    space = relationship("Space")
    creator = relationship("User")

    __table_args__ = (Index("ix_assignments_space_deleted", "space_id", "deleted_at"),)


class AssignmentSubmission(db.Model, UUIDMixin, TimestampMixin):
    """An append-only submission. Existing submissions are never overwritten."""

    __tablename__ = "assignment_submissions"

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("assignments.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    assignment = relationship("Assignment")
    user = relationship("User")

    __table_args__ = (
        Index("ix_submissions_assignment_user", "assignment_id", "user_id"),
    )
