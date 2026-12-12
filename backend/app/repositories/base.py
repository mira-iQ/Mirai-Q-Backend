"""Small repository layer around SQLAlchemy sessions.

Repositories own query construction and do not commit; services own
transactions and business rules.
"""

from __future__ import annotations

from typing import Generic, TypeVar

from ..extensions import db

T = TypeVar("T")


class BaseRepository(Generic[T]):
    model: type[T]

    @classmethod
    def get(cls, identifier):
        return db.session.get(cls.model, identifier)

    @classmethod
    def add(cls, instance: T) -> T:
        db.session.add(instance)
        return instance

    @classmethod
    def delete(cls, instance: T) -> None:
        db.session.delete(instance)
