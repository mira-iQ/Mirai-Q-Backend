"""Join requests for public Spaces."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .base import GUID, TimestampMixin, UUIDMixin
from .constants import JOIN_PENDING


class JoinRequest(db.Model, UUIDMixin, TimestampMixin):
    __tablename__ = "join_requests"

    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    space_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("spaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), default=JOIN_PENDING, nullable=False)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user = relationship("User", foreign_keys=[user_id])
    reviewer = relationship("User", foreign_keys=[reviewed_by])
    space = relationship("Space")

    __table_args__ = (
        Index("ix_join_requests_space_status", "space_id", "status"),
        Index("ix_join_requests_user_space", "user_id", "space_id"),
    )
