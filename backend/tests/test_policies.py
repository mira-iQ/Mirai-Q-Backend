"""Unit tests for Space authorization policies."""

from __future__ import annotations

from app.extensions import db
from app.models import Assignment, Membership, Space, User, utcnow
from app.models.constants import (
    MEMBERSHIP_ACTIVE,
    MEMBERSHIP_REMOVED,
    ROLE_ADMIN,
    ROLE_MEMBER,
    ROLE_OWNER,
)
from app.policies import (
    can_discover_space,
    can_edit_assignment,
    can_manage_members,
    can_request_to_join,
    can_share_agent_output,
    can_upload_resource,
    can_view_space,
    role_in_space,
)


def _user(name: str) -> User:
    user = User(username=name, email=f"{name}@example.com", password_hash="x")
    db.session.add(user)
    db.session.flush()
    return user


def _space(owner: User, *, public: bool = False) -> Space:
    space = Space(owner_id=owner.id, name="Study Group", is_public=public)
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
    db.session.commit()
    return space


def _member(space: Space, user: User, role: str = ROLE_MEMBER) -> Membership:
    membership = Membership(
        user_id=user.id, space_id=space.id, role=role, status=MEMBERSHIP_ACTIVE
    )
    db.session.add(membership)
    db.session.commit()
    return membership


def test_owner_has_full_access(app):
    owner = _user("owner")
    space = _space(owner)
    assert role_in_space(owner, space) == ROLE_OWNER
    assert can_view_space(owner, space)
    assert can_manage_members(owner, space)
    assert can_upload_resource(owner, space)
    assert can_share_agent_output(owner, space)


def test_admin_can_manage_members_but_regular_member_cannot(app):
    owner = _user("owner")
    admin = _user("admin")
    member = _user("member")
    space = _space(owner)
    _member(space, admin, ROLE_ADMIN)
    _member(space, member, ROLE_MEMBER)

    assert can_manage_members(admin, space)
    assert not can_manage_members(member, space)
    assert can_view_space(member, space)
    assert can_upload_resource(member, space)
    assert can_share_agent_output(member, space)


def test_private_space_is_not_discoverable(app):
    owner = _user("owner")
    outsider = _user("outsider")
    private = _space(owner, public=False)
    public = _space(owner, public=True)

    assert not can_discover_space(outsider, private)
    assert not can_view_space(outsider, private)

    assert can_discover_space(outsider, public)
    assert not can_view_space(outsider, public)


def test_join_eligibility(app):
    owner = _user("owner")
    outsider = _user("outsider")
    member = _user("member")
    public = _space(owner, public=True)
    private = _space(owner, public=False)
    _member(public, member)

    assert can_request_to_join(outsider, public)
    assert not can_request_to_join(member, public)
    assert not can_request_to_join(outsider, private)
    assert not can_request_to_join(None, public)


def test_removed_member_loses_access(app):
    owner = _user("owner")
    removed = _user("removed")
    space = _space(owner)
    membership = _member(space, removed, ROLE_MEMBER)
    assert can_view_space(removed, space)

    membership.status = MEMBERSHIP_REMOVED
    db.session.commit()

    assert role_in_space(removed, space) is None
    assert not can_view_space(removed, space)
    assert not can_upload_resource(removed, space)


def test_archived_and_deleted_spaces_are_hidden_from_discovery(app):
    owner = _user("owner")
    outsider = _user("outsider")
    space = _space(owner, public=True)

    space.archived_at = utcnow()
    db.session.commit()
    assert not can_discover_space(outsider, space)
    assert not can_upload_resource(owner, space)

    space.deleted_at = utcnow()
    db.session.commit()
    assert not can_discover_space(outsider, space)
    assert not can_view_space(owner, space)


def test_assignment_edit_rules(app):
    owner = _user("owner")
    member = _user("member")
    other = _user("other")
    space = _space(owner)
    _member(space, member)
    _member(space, other)

    assignment = Assignment(space_id=space.id, created_by=member.id, title="Essay")
    db.session.add(assignment)
    db.session.commit()

    assert can_edit_assignment(member, assignment)
    assert can_edit_assignment(owner, assignment)
    assert not can_edit_assignment(other, assignment)
    assert not can_edit_assignment(None, assignment)
