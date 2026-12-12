"""Space discovery and membership-scoped queries."""

from __future__ import annotations

import uuid

from sqlalchemy import and_, or_, select

from ..extensions import db
from ..models import Membership, Space
from ..models.constants import MANAGER_ROLES, MEMBERSHIP_ACTIVE
from .base import BaseRepository


class SpaceRepository(BaseRepository[Space]):
    model = Space

    @staticmethod
    def get_active(space_id: uuid.UUID) -> Space | None:
        return db.session.scalar(
            select(Space).where(Space.id == space_id, Space.deleted_at.is_(None))
        )

    @staticmethod
    def for_member(user_id: uuid.UUID):
        return (
            select(Space)
            .join(Membership, Membership.space_id == Space.id)
            .where(
                Membership.user_id == user_id,
                Membership.status == MEMBERSHIP_ACTIVE,
                Space.deleted_at.is_(None),
            )
            .order_by(Space.updated_at.desc())
        )

    @staticmethod
    def discover(query: str | None = None):
        stmt = select(Space).where(
            Space.is_public.is_(True),
            Space.archived_at.is_(None),
            Space.deleted_at.is_(None),
        )
        if query:
            like = f"%{query.strip()}%"
            stmt = stmt.where(or_(Space.name.ilike(like), Space.description.ilike(like)))
        return stmt.order_by(Space.created_at.desc())

    @staticmethod
    def managed_space_ids(user_id: uuid.UUID):
        """Select ids of live Spaces the user owns or administers."""
        return (
            select(Space.id)
            .outerjoin(
                Membership,
                and_(
                    Membership.space_id == Space.id,
                    Membership.user_id == user_id,
                    Membership.status == MEMBERSHIP_ACTIVE,
                ),
            )
            .where(
                Space.deleted_at.is_(None),
                or_(Space.owner_id == user_id, Membership.role.in_(MANAGER_ROLES)),
            )
        )
