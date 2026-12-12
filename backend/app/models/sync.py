"""Offline synchronization records.

``SyncEvent`` stores idempotency receipts for operations received from clients.
A duplicate ``operation_id`` returns the original result instead of applying the
operation twice. ``ChangeLog`` is an ordered, server-assigned feed that clients
pull with an opaque cursor to recover changes missed while offline.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .base import GUID, UUIDMixin, utcnow


class SyncEvent(db.Model, UUIDMixin):
    __tablename__ = "sync_events"

    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    device_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    operation_id: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    operation_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    state: Mapped[str] = mapped_column(String(20), default="applied", nullable=False)
    result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    server_received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    user = relationship("User")

    __table_args__ = (Index("ix_sync_events_user_received", "user_id", "server_received_at"),)


class ChangeLog(db.Model):
    __tablename__ = "change_log"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scope_type: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    scope_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True, index=True)
    space_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True, index=True)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    operation: Mapped[str] = mapped_column(String(10), nullable=False)
    version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    __table_args__ = (
        Index("ix_change_log_scope_seq", "scope_type", "scope_id", "seq"),
    )
