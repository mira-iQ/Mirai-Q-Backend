"""Shared ORM primitives: portable UUID type and common column mixins.

All public identifiers are UUIDs. A custom :class:`GUID` type keeps the same
model code working on SQLite (development, offline unit tests) and PostgreSQL
(production) without exposing sequential primary keys.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import CHAR, DateTime, Integer, TypeDecorator
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column


def utcnow() -> datetime:
    """Return an aware UTC timestamp."""
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime | None) -> datetime | None:
    """Return an aware UTC datetime.

    SQLite discards timezone information, so values read back are naive. This
    helper re-attaches UTC consistently before comparisons or serialization.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class GUID(TypeDecorator):
    """Platform-independent UUID column.

    Uses PostgreSQL's native UUID type when available and a 36-character
    string elsewhere. Values are always exposed as :class:`uuid.UUID`.
    """

    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, uuid.UUID):
            value = uuid.UUID(str(value))
        return value if dialect.name == "postgresql" else str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(str(value))


class UUIDMixin:
    """Adds a UUID primary key with a stable default."""

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    """Adds UTC created/updated timestamps."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class VersionMixin:
    """Adds an optimistic concurrency version counter.

    Offline clients send ``base_version`` with a write; the server applies the
    write only when it matches the current version and then increments it.
    """

    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class SoftDeleteMixin:
    """Adds a nullable deletion marker used for soft deletes and tombstones."""

    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def bump_version(instance) -> int:
    """Increment an instance's version counter and return the new value."""
    current = getattr(instance, "version", None)
    instance.version = (current or 0) + 1
    return instance.version
