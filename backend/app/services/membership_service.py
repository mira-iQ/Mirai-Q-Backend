"""Membership management: roles, removal, leaving and ownership transfer.

Owner transfer is the only way to change ownership. An owner cannot leave or
delete their account while owning Spaces; they must transfer or delete those
Spaces first.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select

from ..errors import Conflict, Forbidden, NotFound
from ..extensions import db
from ..models import Membership, Space, User, bump_version
from ..models.constants import (
    CHANGE_DELETE,
    CHANGE_UPDATE,
    MEMBERSHIP_ACTIVE,
    MEMBERSHIP_LEFT,
    MEMBERSHIP_REMOVED,
    ROLE_ADMIN,
    ROLE_MEMBER,
    ROLE_OWNER,
)
from ..policies import active_membership, can_manage_members, role_in_space
from ..schemas.space import membership_schema, space_schema
from .change_log_service import record_space_change, record_user_change
from .space_service import get_member_space


def _target_membership(space: Space, membership_id: uuid.UUID) -> Membership:
    membership = db.session.get(Membership, membership_id)
    if membership is None or membership.space_id != space.id:
        raise NotFound("Member not found")
    if membership.status != MEMBERSHIP_ACTIVE:
        raise NotFound("Member not found")
    return membership


def list_members(user: User, space_id: uuid.UUID) -> list[Membership]:
    space = get_member_space(user, space_id)
    return list(
        db.session.scalars(
            select(Membership)
            .where(
                Membership.space_id == space.id,
                Membership.status == MEMBERSHIP_ACTIVE,
            )
            .order_by(Membership.joined_at.asc())
        ).all()
    )


def update_member_role(
    actor: User, space_id: uuid.UUID, membership_id: uuid.UUID, role: str
) -> Membership:
    space = get_member_space(actor, space_id)
    if not can_manage_members(actor, space):
        raise Forbidden("You do not have permission to manage members")

    target = _target_membership(space, membership_id)
    if target.role == ROLE_OWNER:
        raise Forbidden("Transfer ownership to change the owner's role")
    if role == ROLE_OWNER:
        raise Forbidden("Use ownership transfer instead of role assignment")

    actor_role = role_in_space(actor, space)
    if actor_role == ROLE_ADMIN and target.role == ROLE_ADMIN:
        raise Forbidden("Admins cannot modify other admins")

    target.role = role
    record_space_change(
        space.id,
        entity_type="membership",
        entity_id=target.id,
        operation=CHANGE_UPDATE,
        actor_id=actor.id,
        payload=membership_schema.dump(target),
    )
    db.session.commit()
    return target


def remove_member(
    actor: User, space_id: uuid.UUID, membership_id: uuid.UUID
) -> Membership:
    space = get_member_space(actor, space_id)
    if not can_manage_members(actor, space):
        raise Forbidden("You do not have permission to manage members")

    target = _target_membership(space, membership_id)
    if target.role == ROLE_OWNER:
        raise Forbidden("The owner cannot be removed")

    actor_role = role_in_space(actor, space)
    if actor_role == ROLE_ADMIN and target.role == ROLE_ADMIN:
        raise Forbidden("Admins cannot remove other admins")

    target.status = MEMBERSHIP_REMOVED
    record_space_change(
        space.id,
        entity_type="membership",
        entity_id=target.id,
        operation=CHANGE_DELETE,
        actor_id=actor.id,
        payload={
            "id": str(target.id),
            "user_id": str(target.user_id),
            "status": MEMBERSHIP_REMOVED,
        },
    )
    record_user_change(
        target.user_id,
        entity_type="space",
        entity_id=space.id,
        operation=CHANGE_DELETE,
        space_id=space.id,
        actor_id=actor.id,
        payload={"id": str(space.id), "membership_status": MEMBERSHIP_REMOVED},
    )
    db.session.commit()
    return target


def leave_space(user: User, space_id: uuid.UUID) -> Membership:
    space = get_member_space(user, space_id)
    if space.owner_id == user.id:
        raise Conflict("Transfer ownership before leaving this Space")

    membership = active_membership(user, space)
    if membership is None:
        raise NotFound("Space not found")

    membership.status = MEMBERSHIP_LEFT
    record_space_change(
        space.id,
        entity_type="membership",
        entity_id=membership.id,
        operation=CHANGE_DELETE,
        actor_id=user.id,
        payload={"id": str(membership.id), "user_id": str(user.id), "status": MEMBERSHIP_LEFT},
    )
    record_user_change(
        user.id,
        entity_type="space",
        entity_id=space.id,
        operation=CHANGE_DELETE,
        space_id=space.id,
        actor_id=user.id,
        payload={"id": str(space.id), "membership_status": MEMBERSHIP_LEFT},
    )
    db.session.commit()
    return membership


def transfer_ownership(
    actor: User, space_id: uuid.UUID, new_owner_id: uuid.UUID
) -> Space:
    space = get_member_space(actor, space_id)
    if space.owner_id != actor.id:
        raise Forbidden("Only the owner can transfer ownership")

    if new_owner_id == actor.id:
        raise Conflict("You already own this Space")

    new_owner = db.session.get(User, new_owner_id)
    if new_owner is None or new_owner.deleted_at is not None or not new_owner.is_active:
        raise NotFound("User not found")

    target = db.session.scalar(
        select(Membership).where(
            Membership.user_id == new_owner.id, Membership.space_id == space.id
        )
    )
    if target is None or target.status != MEMBERSHIP_ACTIVE:
        raise Conflict("The new owner must be an active member of the Space")

    previous_owner = db.session.scalar(
        select(Membership).where(
            Membership.user_id == actor.id, Membership.space_id == space.id
        )
    )
    if previous_owner is not None:
        previous_owner.role = ROLE_ADMIN

    target.role = ROLE_OWNER
    space.owner_id = new_owner.id
    bump_version(space)
    record_space_change(
        space.id,
        entity_type="space",
        entity_id=space.id,
        operation=CHANGE_UPDATE,
        version=space.version,
        actor_id=actor.id,
        payload=space_schema.dump(space),
    )
    for membership in filter(None, (previous_owner, target)):
        record_space_change(
            space.id,
            entity_type="membership",
            entity_id=membership.id,
            operation=CHANGE_UPDATE,
            actor_id=actor.id,
            payload=membership_schema.dump(membership),
        )
    db.session.commit()
    return space


__all__ = [
    "ROLE_MEMBER",
    "leave_space",
    "list_members",
    "remove_member",
    "transfer_ownership",
    "update_member_role",
]
