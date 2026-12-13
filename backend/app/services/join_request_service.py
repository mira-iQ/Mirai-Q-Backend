"""Join request submission, cancellation and review.

Accepting a request and creating the membership happen in one transaction so a
request cannot be accepted twice or produce duplicate memberships. Membership
has a database uniqueness constraint as a second line of defense.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..errors import Conflict, NotFound
from ..extensions import db
from ..models import JoinRequest, Membership, Space, User, utcnow
from ..models.constants import (
    CHANGE_CREATE,
    CHANGE_UPDATE,
    JOIN_ACCEPTED,
    JOIN_CANCELLED,
    JOIN_PENDING,
    JOIN_REJECTED,
    MEMBERSHIP_ACTIVE,
    NOTIFICATION_JOIN_REQUEST,
    ROLE_MEMBER,
)
from ..policies import can_discover_space, can_manage_members, role_in_space
from ..repositories import JoinRequestRepository, SpaceRepository
from ..schemas.space import membership_schema
from ..utils.pagination import paginate
from . import notification_service
from .change_log_service import record_space_change

logger = logging.getLogger(__name__)


def create_request(user: User, space_id: uuid.UUID) -> tuple[JoinRequest, bool]:
    space = SpaceRepository.get_active(space_id)
    if space is None or not can_discover_space(user, space):
        raise NotFound("Space not found")

    if role_in_space(user, space) is not None:
        raise Conflict("You are already a member of this Space")

    existing = JoinRequestRepository.pending_between(user.id, space.id)
    if existing is not None:
        return existing, False

    request = JoinRequest(user_id=user.id, space_id=space.id, status=JOIN_PENDING)
    db.session.add(request)
    db.session.commit()

    try:
        notification_service.notify_space_managers(
            space,
            NOTIFICATION_JOIN_REQUEST,
            payload={
                "join_request_id": str(request.id),
                "space_id": str(space.id),
                "space_name": space.name,
                "username": user.username,
            },
            exclude_user_id=user.id,
        )
    except Exception:  # pragma: no cover - notifications must not break requests
        logger.warning("could not enqueue join request notification", exc_info=True)

    return request, True


def cancel_request(user: User, request_id: uuid.UUID) -> JoinRequest:
    request = db.session.get(JoinRequest, request_id)
    if request is None or request.user_id != user.id:
        raise NotFound("Join request not found")
    if request.status != JOIN_PENDING:
        raise Conflict("Only pending requests can be cancelled")
    request.status = JOIN_CANCELLED
    request.decided_at = utcnow()
    db.session.commit()
    return request


def list_incoming(user: User, page: int, per_page: int):
    return paginate(JoinRequestRepository.incoming_for(user.id), page, per_page)


def list_mine(user: User, page: int, per_page: int):
    return paginate(JoinRequestRepository.for_user(user.id), page, per_page)


def decide_request(user: User, request_id: uuid.UUID, decision: str) -> JoinRequest:
    decision = "accepted" if decision in {"accept", "accepted"} else "rejected"

    request = db.session.get(JoinRequest, request_id)
    if request is None:
        raise NotFound("Join request not found")

    space = db.session.get(Space, request.space_id)
    # Only managers may decide. Report not-found to avoid leaking request ids.
    if space is None or not can_manage_members(user, space):
        raise NotFound("Join request not found")

    if request.status != JOIN_PENDING:
        raise Conflict("This request has already been decided")

    request.reviewed_by = user.id
    request.decided_at = utcnow()

    if decision == "accepted":
        membership = db.session.scalar(
            select(Membership).where(
                Membership.user_id == request.user_id,
                Membership.space_id == request.space_id,
            )
        )
        membership_created = membership is None
        if membership_created:
            membership = Membership(
                user_id=request.user_id,
                space_id=request.space_id,
                role=ROLE_MEMBER,
                status=MEMBERSHIP_ACTIVE,
            )
            db.session.add(membership)
        elif membership.status != MEMBERSHIP_ACTIVE:
            membership.status = MEMBERSHIP_ACTIVE
            membership.role = ROLE_MEMBER
            membership.joined_at = utcnow()
        request.status = JOIN_ACCEPTED
        db.session.flush()
        record_space_change(
            space.id,
            entity_type="membership",
            entity_id=membership.id,
            operation=CHANGE_CREATE if membership_created else CHANGE_UPDATE,
            actor_id=user.id,
            payload=membership_schema.dump(membership),
        )
    else:
        request.status = JOIN_REJECTED

    try:
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        current = db.session.get(JoinRequest, request_id)
        if current is not None and current.status == JOIN_ACCEPTED:
            return current
        raise Conflict("The request could not be processed") from exc

    try:
        notification_service.notify_user(
            request.user_id,
            NOTIFICATION_JOIN_REQUEST,
            space_id=space.id,
            payload={
                "join_request_id": str(request.id),
                "space_id": str(space.id),
                "status": request.status,
            },
        )
    except Exception:  # pragma: no cover - notifications must not break decisions
        logger.warning("could not enqueue join decision notification", exc_info=True)

    return request
