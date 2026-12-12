"""Queries for join requests."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from ..extensions import db
from ..models import JoinRequest
from ..models.constants import JOIN_PENDING
from .base import BaseRepository
from .space_repository import SpaceRepository


class JoinRequestRepository(BaseRepository[JoinRequest]):
    model = JoinRequest

    @staticmethod
    def pending_between(user_id: uuid.UUID, space_id: uuid.UUID) -> JoinRequest | None:
        return db.session.scalar(
            select(JoinRequest).where(
                JoinRequest.user_id == user_id,
                JoinRequest.space_id == space_id,
                JoinRequest.status == JOIN_PENDING,
            )
        )

    @staticmethod
    def incoming_for(manager_id: uuid.UUID):
        managed_ids = SpaceRepository.managed_space_ids(manager_id)
        return (
            select(JoinRequest)
            .where(
                JoinRequest.space_id.in_(managed_ids),
                JoinRequest.status == JOIN_PENDING,
            )
            .order_by(JoinRequest.created_at.asc())
        )

    @staticmethod
    def for_user(user_id: uuid.UUID):
        return (
            select(JoinRequest)
            .where(JoinRequest.user_id == user_id)
            .order_by(JoinRequest.created_at.desc())
        )
