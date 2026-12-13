"""Notification and preference routes."""

from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ....models.constants import NOTIFICATION_CATEGORIES
from ....schemas.notification import (
    PreferencesUpdateSchema,
    notification_schema,
    notifications_schema,
    preferences_schema,
)
from ....services import notification_service
from ....utils.pagination import parse_pagination

bp = Blueprint("notifications", __name__)


def _truthy(value: str | None) -> bool:
    return str(value).lower() in {"1", "true", "yes"}


@bp.get("/notifications")
@jwt_required()
def list_notifications():
    page, per_page = parse_pagination()
    category = request.args.get("category")
    if category is not None and category not in NOTIFICATION_CATEGORIES:
        category = "__invalid__"
    items, meta = notification_service.list_notifications(
        current_user,
        page,
        per_page,
        unread_only=_truthy(request.args.get("unread")),
        category=category,
    )
    return jsonify(
        {"notifications": notifications_schema.dump(items), "meta": meta}
    )


@bp.patch("/notifications/<uuid:notification_id>")
@jwt_required()
def mark_notification_read(notification_id: uuid.UUID):
    notification = notification_service.mark_read(current_user, notification_id)
    return jsonify({"notification": notification_schema.dump(notification)})


@bp.get("/notifications/preferences")
@jwt_required()
def get_preferences():
    preferences = preferences_schema.dump(
        notification_service.list_preferences(current_user)
    )
    return jsonify({"preferences": preferences})


@bp.patch("/notifications/preferences")
@jwt_required()
def update_preferences():
    data = PreferencesUpdateSchema().load(request.get_json(silent=True) or {})
    preferences = notification_service.update_preferences(
        current_user, data["preferences"]
    )
    return jsonify({"preferences": preferences_schema.dump(preferences)})
