"""Cloud-hosted learning resources shared inside a Space.

Uploaded files live in private object storage (or a local upload directory in
development). ``object_key`` is a random server-generated key; user-supplied
filenames are never used as storage paths.
"""

from __future__ import annotations

import uuid

from sqlalchemy import BigInteger, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from .base import GUID, SoftDeleteMixin, TimestampMixin, UUIDMixin, VersionMixin


class Resource(db.Model, UUIDMixin, TimestampMixin, VersionMixin, SoftDeleteMixin):
    __tablename__ = "resources"

    space_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("spaces.id", ondelete="CASCADE"), index=True, nullable=False
    )
    uploader_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    object_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)

    space = relationship("Space")
    uploader = relationship("User")

    __table_args__ = (Index("ix_resources_space_deleted", "space_id", "deleted_at"),)
