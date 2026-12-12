"""Explicitly shared AI-generated results inside a Space.

A run is created only when the learner deliberately chooses to publish a local
result. Private conversations and prompts are never synced automatically.
``client_run_id`` provides idempotency so a retried share does not duplicate.
"""

from __future__ import annotations

import uuid

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .base import GUID, TimestampMixin, UUIDMixin


class SharedAgentRun(db.Model, UUIDMixin, TimestampMixin):
    __tablename__ = "shared_agent_runs"

    space_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("spaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    shared_by: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    client_run_id: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    output: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    space = relationship("Space")
    shared_by_user = relationship("User")

    __table_args__ = (
        UniqueConstraint("space_id", "client_run_id", name="uq_shared_runs_space_client"),
        Index("ix_shared_runs_space_created", "space_id", "created_at"),
    )
