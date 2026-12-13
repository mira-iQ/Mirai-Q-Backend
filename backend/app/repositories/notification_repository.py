"""Queries for notifications and their delivery preferences."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from ..extensions import db
from ..models import Notification, NotificationPreference
from .base import BaseRepository


class NotificationRepository(BaseRepository[Notification]):
    model = Notification

    @staticmethod
    def for_user(
        user_id: uuid.UUID, *, unread_only: bool = False, category: str | None = None
    ):
        stmt = select(Notification).where(Notification.user_id == user_id)
        if unread_only:
            stmt = stmt.where(Notification.read_at.is_(None))
        if category is not None:
            stmt = stmt.where(Notification.type == category)
        return stmt.order_by(Notification.created_at.desc())

    @staticmethod
    def get_for_user(
        notification_id: uuid.UUID, user_id: uuid.UUID
    ) -> Notification | None:
        return db.session.scalar(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
            )
        )

    @staticmethod
    def preference(
        user_id: uuid.UUID, category: str
    ) -> NotificationPreference | None:
        return db.session.scalar(
            select(NotificationPreference).where(
                NotificationPreference.user_id == user_id,
                NotificationPreference.category == category,
            )
        )

    @staticmethod
    def preferences(user_id: uuid.UUID):
        return select(NotificationPreference).where(
            NotificationPreference.user_id == user_id
        )
