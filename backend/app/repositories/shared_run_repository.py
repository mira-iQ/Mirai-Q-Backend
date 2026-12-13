"""Queries for explicitly shared agent runs."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from ..extensions import db
from ..models import SharedAgentRun
from .base import BaseRepository


class SharedRunRepository(BaseRepository[SharedAgentRun]):
    model = SharedAgentRun

    @staticmethod
    def for_space(space_id: uuid.UUID):
        return (
            select(SharedAgentRun)
            .where(SharedAgentRun.space_id == space_id)
            .order_by(SharedAgentRun.created_at.desc())
        )

    @staticmethod
    def get_by_client_run(
        space_id: uuid.UUID, client_run_id: str
    ) -> SharedAgentRun | None:
        return db.session.scalar(
            select(SharedAgentRun).where(
                SharedAgentRun.space_id == space_id,
                SharedAgentRun.client_run_id == client_run_id,
            )
        )
