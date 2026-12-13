"""Centralized authorization policies for Spaces and their content.

Every protected read or write must call one of these functions. Routes never
trust a role, owner id or permission flag supplied by a client; the acting user
comes from the verified session and authorization is re-evaluated server-side.

A user's role is resolved from an *active* membership. The owner always
resolves to ``owner`` even if a membership row is missing, which keeps the
account recoverable if data is repaired.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select

from ..extensions import db
from ..models import Membership, Space, User
from ..models.constants import (
    MANAGER_ROLES,
    MEMBERSHIP_ACTIVE,
    ROLE_OWNER,
)


def _user_id(user) -> uuid.UUID | None:
    return getattr(user, "id", None) if user is not None else None


def active_membership(user: User | None, space: Space | None) -> Membership | None:
    user_id = _user_id(user)
    if user_id is None or space is None:
        return None
    return db.session.scalar(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.space_id == space.id,
            Membership.status == MEMBERSHIP_ACTIVE,
        )
    )


def role_in_space(user: User | None, space: Space | None) -> str | None:
    """Return the user's effective role in a Space, or ``None``."""
    user_id = _user_id(user)
    if user_id is None or space is None:
        return None
    if space.owner_id == user_id:
        return ROLE_OWNER
    membership = active_membership(user, space)
    return membership.role if membership else None


def is_space_manager(user: User | None, space: Space | None) -> bool:
    return role_in_space(user, space) in MANAGER_ROLES


def _space_is_live(space: Space | None) -> bool:
    return space is not None and space.deleted_at is None


def can_discover_space(user: User | None, space: Space | None) -> bool:
    """Public, unarchived, undeleted Spaces are discoverable by anyone."""
    if not _space_is_live(space):
        return False
    return bool(space.is_public and not space.is_archived)


def can_view_space(user: User | None, space: Space | None) -> bool:
    """Only current members may read Space content."""
    if not _space_is_live(space):
        return False
    return role_in_space(user, space) is not None


def can_request_to_join(user: User | None, space: Space | None) -> bool:
    """A non-member may request to join a live, public Space."""
    if _user_id(user) is None or not can_discover_space(user, space):
        return False
    return role_in_space(user, space) is None


def can_manage_members(user: User | None, space: Space | None) -> bool:
    if not _space_is_live(space):
        return False
    return is_space_manager(user, space)


def can_upload_resource(user: User | None, space: Space | None) -> bool:
    if not _space_is_live(space) or space.is_archived:
        return False
    return role_in_space(user, space) is not None


def can_share_agent_output(user: User | None, space: Space | None) -> bool:
    if not _space_is_live(space) or space.is_archived:
        return False
    return role_in_space(user, space) is not None


def can_edit_assignment(user: User | None, assignment) -> bool:
    """Managers and the assignment creator may edit an assignment."""
    if _user_id(user) is None or assignment is None:
        return False
    space = assignment.space
    if not _space_is_live(space) or space.is_archived or assignment.deleted_at is not None:
        return False
    role = role_in_space(user, space)
    if role is None:
        return False
    return role in MANAGER_ROLES or assignment.created_by == _user_id(user)


def can_view_assignment(user: User | None, assignment) -> bool:
    return assignment is not None and can_view_space(user, assignment.space)


def can_create_assignment(user: User | None, space: Space | None) -> bool:
    if not _space_is_live(space) or space.is_archived:
        return False
    return role_in_space(user, space) is not None


def can_submit_assignment(user: User | None, assignment) -> bool:
    """Any current member may submit (submissions are append-only)."""
    if _user_id(user) is None or assignment is None:
        return False
    space = assignment.space
    if not _space_is_live(space) or space.is_archived or assignment.deleted_at is not None:
        return False
    return role_in_space(user, space) is not None


def can_create_study_session(user: User | None, space: Space | None) -> bool:
    if not _space_is_live(space) or space.is_archived:
        return False
    return role_in_space(user, space) is not None


def can_edit_study_session(user: User | None, session) -> bool:
    """Managers and the session creator may edit a study session."""
    if _user_id(user) is None or session is None:
        return False
    if getattr(session, "deleted_at", None) is not None:
        return False
    space = session.space
    if not _space_is_live(space) or space.is_archived:
        return False
    role = role_in_space(user, space)
    if role is None:
        return False
    return role in MANAGER_ROLES or session.created_by == _user_id(user)
