"""Space lifecycle services: create, read, update, archive and delete.

Every operation re-checks authorization using the verified acting user from the
session. Private Spaces are deliberately reported as ``not found`` to
non-members so that guessing UUIDs does not reveal their existence.
"""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError

from ..errors import Conflict, Forbidden, NotFound
from ..extensions import db
from ..models import Membership, Space, User, bump_version, utcnow
from ..models.constants import MEMBERSHIP_ACTIVE, ROLE_OWNER
from ..policies import (
    can_discover_space,
    can_manage_members,
    can_view_space,
    role_in_space,
)
from ..repositories import SpaceRepository
from ..schemas.space import space_schema
from ..utils.pagination import paginate


def serialize_space(space: Space, user: User | None = None) -> dict:
    data = space_schema.dump(space)
    data["role"] = role_in_space(user, space) if getattr(user, "id", None) else None
    return data


def create_space(
    owner: User, *, name: str, description: str | None = None, is_public: bool = False
) -> Space:
    space = Space(
        owner_id=owner.id,
        name=name,
        description=description,
        is_public=is_public,
    )
    db.session.add(space)
    db.session.flush()

    db.session.add(
        Membership(
            user_id=owner.id,
            space_id=space.id,
            role=ROLE_OWNER,
            status=MEMBERSHIP_ACTIVE,
        )
    )
    try:
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise Conflict("Could not create the Space") from exc
    return space


def list_user_spaces(user: User, page: int, per_page: int):
    return paginate(SpaceRepository.for_member(user.id), page, per_page)


def discover_spaces(user: User, query: str | None, page: int, per_page: int):
    return paginate(SpaceRepository.discover(query), page, per_page)


def get_visible_space(user: User, space_id: uuid.UUID) -> Space:
    """Return a Space the user may at least see in metadata form."""
    space = SpaceRepository.get_active(space_id)
    if space is None:
        raise NotFound("Space not found")
    if can_view_space(user, space) or can_discover_space(user, space):
        return space
    raise NotFound("Space not found")


def get_member_space(user: User, space_id: uuid.UUID) -> Space:
    """Return a Space the user is an active member of, or raise not found."""
    space = SpaceRepository.get_active(space_id)
    if space is None or not can_view_space(user, space):
        raise NotFound("Space not found")
    return space


def update_space(user: User, space_id: uuid.UUID, data: dict) -> Space:
    space = get_member_space(user, space_id)
    if not can_manage_members(user, space):
        raise Forbidden("You do not have permission to edit this Space")

    for field in ("name", "description", "is_public"):
        if field in data:
            setattr(space, field, data[field])
    bump_version(space)
    db.session.commit()
    return space


def archive_space(user: User, space_id: uuid.UUID) -> Space:
    space = get_member_space(user, space_id)
    if not can_manage_members(user, space):
        raise Forbidden("You do not have permission to archive this Space")
    space.archived_at = utcnow()
    bump_version(space)
    db.session.commit()
    return space


def delete_space(user: User, space_id: uuid.UUID) -> None:
    space = get_member_space(user, space_id)
    if space.owner_id != user.id:
        raise Forbidden("Only the owner can delete this Space")
    space.deleted_at = utcnow()
    bump_version(space)
    db.session.commit()
