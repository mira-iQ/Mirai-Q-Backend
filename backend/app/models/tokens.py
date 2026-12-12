"""Refresh-token rotation and access-token revocation records.

Refresh tokens are stored server-side by ``jti`` so they can be rotated and
revoked. Reuse of an already-rotated refresh token is treated as a compromise:
all of the user's refresh tokens are revoked. Access tokens are short lived and
are additionally invalidated by ``User.token_version``; the blocklist provides
immediate revocation for explicit logout of the current access token.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .base import GUID, TimestampMixin, UUIDMixin, ensure_utc, utcnow


class RefreshToken(db.Model, UUIDMixin, TimestampMixin):
    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_jti: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)

    user = relationship("User")

    __table_args__ = (Index("ix_refresh_tokens_user_active", "user_id", "revoked_at"),)

    def is_active(self) -> bool:
        return self.revoked_at is None and ensure_utc(self.expires_at) > utcnow()


class TokenBlocklist(db.Model):
    __tablename__ = "token_blocklist"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    token_type: Mapped[str] = mapped_column(String(20), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
