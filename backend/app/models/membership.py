"""Space membership and role assignment."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .base import GUID, TimestampMixin, UUIDMixin, utcnow
from .constants import MEMBERSHIP_ACTIVE, ROLE_MEMBER


class Membership(db.Model, UUIDMixin, TimestampMixin):
    __tablename__ = "memberships"

    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    space_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("spaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), default=ROLE_MEMBER, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=MEMBERSHIP_ACTIVE, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    user = relationship("User")
    space = relationship("Space")

    __table_args__ = (
        UniqueConstraint("user_id", "space_id", name="uq_memberships_user_space"),
        Index("ix_memberships_space_status", "space_id", "status"),
    )
