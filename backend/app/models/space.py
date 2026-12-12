"""Study Space model.

A Space is a public or private study group. Private Spaces must never be
discoverable; the ``is_public`` flag plus policy checks enforce that rule.
Invite secrets are stored only as hashes.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .base import GUID, SoftDeleteMixin, TimestampMixin, UUIDMixin, VersionMixin


class Space(db.Model, UUIDMixin, TimestampMixin, VersionMixin, SoftDeleteMixin):
    __tablename__ = "spaces"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    invite_code_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    invite_code_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    owner = relationship("User", foreign_keys=[owner_id])

    @property
    def is_archived(self) -> bool:
        return self.archived_at is not None
