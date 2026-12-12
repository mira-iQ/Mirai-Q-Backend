"""Queries for Space resources."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from ..extensions import db
from ..models import Resource
from .base import BaseRepository


class ResourceRepository(BaseRepository[Resource]):
    model = Resource

    @staticmethod
    def for_space(space_id: uuid.UUID):
        return (
            select(Resource)
            .where(Resource.space_id == space_id, Resource.deleted_at.is_(None))
            .order_by(Resource.created_at.desc())
        )

    @staticmethod
    def get_active(
        resource_id: uuid.UUID, space_id: uuid.UUID | None = None
    ) -> Resource | None:
        stmt = select(Resource).where(
            Resource.id == resource_id, Resource.deleted_at.is_(None)
        )
        if space_id is not None:
            stmt = stmt.where(Resource.space_id == space_id)
        return db.session.scalar(stmt)
