"""Offline synchronization routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ....extensions import limiter
from ....schemas.sync import SyncBatchSchema
from ....services import change_log_service, sync_service
from ....utils.sync_cursor import decode_cursor, encode_cursor

bp = Blueprint("sync", __name__)


@bp.post("/sync/batch")
@jwt_required()
@limiter.limit("240 per hour")
def sync_batch():
    data = SyncBatchSchema().load(request.get_json(silent=True) or {})
    return jsonify(
        sync_service.process_batch(
            current_user, data.get("device_id"), data["operations"]
        )
    )


@bp.get("/sync/changes")
@jwt_required()
def sync_changes():
    after_sequence = decode_cursor(current_user.id, request.args.get("cursor"))
    try:
        limit = int(request.args.get("limit", 200))
    except (TypeError, ValueError):
        limit = 200
    limit = min(max(limit, 1), 500)

    entries, has_more, next_sequence = change_log_service.pull_changes(
        current_user, after_sequence, limit
    )
    return jsonify(
        {
            "changes": [change_log_service.serialize_change(entry) for entry in entries],
            "has_more": has_more,
            "next_cursor": encode_cursor(current_user.id, next_sequence),
        }
    )
