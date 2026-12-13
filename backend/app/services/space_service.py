"""Space lifecycle services: create, read, update, archive and delete.

Every operation re-checks authorization using the verified acting user from the
session. Private Spaces are deliberately reported as ``not found`` to
non-members so that guessing UUIDs does not reveal their existence.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from flask import current_app
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..errors import Conflict, Forbidden, NotFound
from ..extensions import db
from ..models import Membership, Space, User, bump_version, ensure_utc, utcnow
from ..models.constants import (
    CHANGE_CREATE,
    CHANGE_DELETE,
    CHANGE_UPDATE,
    MEMBERSHIP_ACTIVE,
    ROLE_MEMBER,
    ROLE_OWNER,
)
from ..policies import (
    can_discover_space,
    can_manage_members,
    can_view_space,
    role_in_space,
)
from ..repositories import SpaceRepository
from ..schemas.space import membership_schema, space_schema
from ..utils.pagination import paginate
from ..utils.tokens import generate_invite_token, hash_invite_token
from .change_log_service import record_space_change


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
    record_space_change(
        space.id,
        entity_type="space",
        entity_id=space.id,
        operation=CHANGE_CREATE,
        version=space.version,
        actor_id=owner.id,
        payload=space_schema.dump(space),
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
    record_space_change(
        space.id,
        entity_type="space",
        entity_id=space.id,
        operation=CHANGE_UPDATE,
        version=space.version,
        actor_id=user.id,
        payload=space_schema.dump(space),
    )
    db.session.commit()
    return space


def archive_space(user: User, space_id: uuid.UUID) -> Space:
    space = get_member_space(user, space_id)
    if not can_manage_members(user, space):
        raise Forbidden("You do not have permission to archive this Space")
    space.archived_at = utcnow()
    bump_version(space)
    record_space_change(
        space.id,
        entity_type="space",
        entity_id=space.id,
        operation=CHANGE_UPDATE,
        version=space.version,
        actor_id=user.id,
        payload=space_schema.dump(space),
    )
    db.session.commit()
    return space


def delete_space(user: User, space_id: uuid.UUID) -> None:
    space = get_member_space(user, space_id)
    if space.owner_id != user.id:
        raise Forbidden("Only the owner can delete this Space")
    space.deleted_at = utcnow()
    bump_version(space)
    record_space_change(
        space.id,
        entity_type="space",
        entity_id=space.id,
        operation=CHANGE_DELETE,
        version=space.version,
        actor_id=user.id,
        payload={"id": str(space.id), "deleted": True},
    )
    db.session.commit()


def rotate_invite(user: User, space_id: uuid.UUID):
    """Create a new invite token, invalidating any previous token.

    Returns the raw token (shown once) and its expiry. Only a hash is stored.
    """
    space = get_member_space(user, space_id)
    if not can_manage_members(user, space):
        raise Forbidden("You do not have permission to manage invites")

    ttl = int(current_app.config.get("INVITE_TOKEN_TTL_SECONDS") or 0)
    expires_at = utcnow() + timedelta(seconds=ttl) if ttl > 0 else None
    token = generate_invite_token()
    space.invite_code_hash = hash_invite_token(token)
    space.invite_code_expires_at = expires_at
    bump_version(space)
    db.session.commit()
    return token, expires_at


def revoke_invite(user: User, space_id: uuid.UUID) -> None:
    space = get_member_space(user, space_id)
    if not can_manage_members(user, space):
        raise Forbidden("You do not have permission to manage invites")
    space.invite_code_hash = None
    space.invite_code_expires_at = None
    bump_version(space)
    db.session.commit()


def join_by_invite(user: User, raw_token: str) -> Space:
    """Join a Space using an invite token. Unknown/expired tokens are hidden."""
    token_hash = hash_invite_token(raw_token)
    space = db.session.scalar(
        select(Space).where(
            Space.invite_code_hash == token_hash, Space.deleted_at.is_(None)
        )
    )
    if space is None or space.is_archived:
        raise NotFound("Invalid or expired invite")

    expiry = ensure_utc(space.invite_code_expires_at)
    if expiry is not None and expiry <= utcnow():
        raise NotFound("Invalid or expired invite")

    membership = db.session.scalar(
        select(Membership).where(
            Membership.user_id == user.id, Membership.space_id == space.id
        )
    )
    created = membership is None
    if created:
        membership = Membership(
            user_id=user.id,
            space_id=space.id,
            role=ROLE_MEMBER,
            status=MEMBERSHIP_ACTIVE,
        )
        db.session.add(membership)
    elif membership.status != MEMBERSHIP_ACTIVE:
        membership.status = MEMBERSHIP_ACTIVE
        membership.role = ROLE_MEMBER
        membership.joined_at = utcnow()
    else:
        return space

    db.session.flush()
    record_space_change(
        space.id,
        entity_type="membership",
        entity_id=membership.id,
        operation=CHANGE_CREATE if created else CHANGE_UPDATE,
        actor_id=user.id,
        payload=membership_schema.dump(membership),
    )
    db.session.commit()
    return space
