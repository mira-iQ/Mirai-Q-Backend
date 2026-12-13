"""Notification creation, listing and delivery preferences.

In-app notifications are only created when the recipient's per-category
preference allows them. Creation is a best-effort follow-up to the primary
action: callers commit the domain change first and then notify.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select

from ..errors import NotFound, ValidationFailed
from ..extensions import db
from ..models import (
    Membership,
    Notification,
    NotificationPreference,
    User,
    bump_version,
    ensure_utc,
    utcnow,
)
from ..models.constants import (
    MEMBERSHIP_ACTIVE,
    MANAGER_ROLES,
    NOTIFICATION_CATEGORIES,
)
from ..repositories import NotificationRepository
from ..utils.pagination import paginate
from .change_log_service import record_user_change

_DEFAULTS = {
    "in_app_enabled": True,
    "email_enabled": True,
    "push_enabled": True,
}


def _preference(user_id: uuid.UUID, category: str) -> NotificationPreference | None:
    return NotificationRepository.preference(user_id, category)


def _in_app_enabled(user_id: uuid.UUID, category: str) -> bool:
    preference = _preference(user_id, category)
    return True if preference is None else preference.in_app_enabled


def list_notifications(
    user: User,
    page: int,
    per_page: int,
    *,
    unread_only: bool = False,
    category: str | None = None,
):
    if category is not None and category not in NOTIFICATION_CATEGORIES:
        raise ValidationFailed("Unknown notification category")
    stmt = NotificationRepository.for_user(
        user.id, unread_only=unread_only, category=category
    )
    return paginate(stmt, page, per_page)


def mark_read(user: User, notification_id: uuid.UUID) -> Notification:
    notification = NotificationRepository.get_for_user(notification_id, user.id)
    if notification is None:
        raise NotFound("Notification not found")

    if notification.read_at is None:
        notification.read_at = utcnow()
        bump_version(notification)
        db.session.flush()

        read_at = ensure_utc(notification.read_at)
        record_user_change(
            user.id,
            entity_type="notification",
            entity_id=notification.id,
            operation="update",
            version=notification.version,
            space_id=notification.space_id,
            actor_id=user.id,
            payload={
                "id": str(notification.id),
                "read_at": read_at.isoformat().replace("+00:00", "Z")
                if read_at
                else None,
            },
        )
        db.session.commit()
    return notification


def list_preferences(user: User) -> list[dict]:
    stored = {
        preference.category: preference
        for preference in db.session.scalars(
            NotificationRepository.preferences(user.id)
        ).all()
    }
    result = []
    for category in NOTIFICATION_CATEGORIES:
        preference = stored.get(category)
        result.append(
            {
                "category": category,
                "in_app_enabled": preference.in_app_enabled
                if preference
                else _DEFAULTS["in_app_enabled"],
                "email_enabled": preference.email_enabled
                if preference
                else _DEFAULTS["email_enabled"],
                "push_enabled": preference.push_enabled
                if preference
                else _DEFAULTS["push_enabled"],
            }
        )
    return result


def update_preferences(user: User, items: list[dict]) -> list[dict]:
    for item in items:
        category = item["category"]
        preference = _preference(user.id, category)
        if preference is None:
            preference = NotificationPreference(
                user_id=user.id,
                category=category,
                in_app_enabled=_DEFAULTS["in_app_enabled"],
                email_enabled=_DEFAULTS["email_enabled"],
                push_enabled=_DEFAULTS["push_enabled"],
            )
            db.session.add(preference)
        for field in ("in_app_enabled", "email_enabled", "push_enabled"):
            if item.get(field) is not None:
                setattr(preference, field, item[field])
    db.session.commit()
    return list_preferences(user)


def create_notification(
    user_id: uuid.UUID,
    category: str,
    *,
    payload: dict | None = None,
    space_id: uuid.UUID | None = None,
) -> Notification | None:
    if category not in NOTIFICATION_CATEGORIES:
        raise ValidationFailed("Unknown notification category")
    if not _in_app_enabled(user_id, category):
        return None
    notification = Notification(
        user_id=user_id,
        space_id=space_id,
        type=category,
        payload=payload or {},
    )
    db.session.add(notification)
    return notification


def notify_user(
    user_id: uuid.UUID,
    category: str,
    *,
    payload: dict | None = None,
    space_id: uuid.UUID | None = None,
) -> Notification | None:
    notification = create_notification(
        user_id, category, payload=payload, space_id=space_id
    )
    db.session.commit()
    return notification


def notify_space_managers(
    space,
    category: str,
    *,
    payload: dict | None = None,
    exclude_user_id: uuid.UUID | None = None,
) -> list[Notification]:
    manager_ids = set(
        db.session.scalars(
            select(Membership.user_id).where(
                Membership.space_id == space.id,
                Membership.status == MEMBERSHIP_ACTIVE,
                Membership.role.in_(MANAGER_ROLES),
            )
        ).all()
    )
    manager_ids.add(space.owner_id)

    created = []
    for user_id in manager_ids:
        if user_id == exclude_user_id:
            continue
        notification = create_notification(
            user_id,
            category,
            payload=payload,
            space_id=space.id,
        )
        if notification is not None:
            created.append(notification)
    if created:
        db.session.commit()
    return created
