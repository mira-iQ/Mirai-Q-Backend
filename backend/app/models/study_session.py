"""Scheduled study sessions within a Space."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .base import GUID, SoftDeleteMixin, TimestampMixin, UUIDMixin, VersionMixin


class StudySession(db.Model, UUIDMixin, TimestampMixin, VersionMixin, SoftDeleteMixin):
    __tablename__ = "study_sessions"

    space_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("spaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    space = relationship("Space")
    creator = relationship("User")

    __table_args__ = (
        Index("ix_study_sessions_space_starts", "space_id", "starts_at"),
    )
