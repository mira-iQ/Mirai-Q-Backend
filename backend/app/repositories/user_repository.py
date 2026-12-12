"""User lookups and identity checks."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select

from ..extensions import db
from ..models import Space, User
from .base import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    @staticmethod
    def get_by_id(user_id: uuid.UUID) -> User | None:
        return db.session.get(User, user_id)

    @staticmethod
    def get_by_email(email: str) -> User | None:
        return db.session.scalar(
            select(User).where(func.lower(User.email) == email.strip().lower())
        )

    @staticmethod
    def get_by_username(username: str) -> User | None:
        return db.session.scalar(
            select(User).where(func.lower(User.username) == username.strip().lower())
        )

    @staticmethod
    def find_by_identifier(identifier: str) -> User | None:
        """Find an active, non-deleted user by email or username."""
        value = identifier.strip().lower()
        return db.session.scalar(
            select(User).where(
                func.lower(User.email) == value,
                User.deleted_at.is_(None),
            )
        ) or db.session.scalar(
            select(User).where(
                func.lower(User.username) == value,
                User.deleted_at.is_(None),
            )
        )

    @staticmethod
    def email_exists(email: str) -> bool:
        value = email.strip().lower()
        return (
            db.session.scalar(select(func.count()).select_from(User).where(
                func.lower(User.email) == value
            ))
            or 0
        ) > 0

    @staticmethod
    def username_exists(username: str) -> bool:
        value = username.strip().lower()
        return (
            db.session.scalar(select(func.count()).select_from(User).where(
                func.lower(User.username) == value
            ))
            or 0
        ) > 0

    @staticmethod
    def owned_space_count(user_id: uuid.UUID) -> int:
        return (
            db.session.scalar(
                select(func.count())
                .select_from(Space)
                .where(Space.owner_id == user_id, Space.deleted_at.is_(None))
            )
            or 0
        )
