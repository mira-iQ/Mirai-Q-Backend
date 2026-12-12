"""Space lifecycle routes."""

from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ....extensions import limiter
from ....schemas.space import InviteJoinSchema, SpaceCreateSchema, SpaceUpdateSchema
from ....services import space_service
from ....utils.pagination import parse_pagination

bp = Blueprint("spaces", __name__, url_prefix="/spaces")


@bp.post("")
@jwt_required()
@limiter.limit("30 per hour")
def create_space():
    data = SpaceCreateSchema().load(request.get_json(silent=True) or {})
    space = space_service.create_space(current_user, **data)
    return jsonify({"space": space_service.serialize_space(space, current_user)}), 201


@bp.get("")
@jwt_required()
def list_spaces():
    page, per_page = parse_pagination()
    items, meta = space_service.list_user_spaces(current_user, page, per_page)
    return jsonify(
        {
            "spaces": [space_service.serialize_space(item, current_user) for item in items],
            "meta": meta,
        }
    )


@bp.get("/discover")
@jwt_required(optional=True)
def discover_spaces():
    page, per_page = parse_pagination()
    query = request.args.get("q")
    items, meta = space_service.discover_spaces(current_user, query, page, per_page)
    return jsonify(
        {
            "spaces": [space_service.serialize_space(item, current_user) for item in items],
            "meta": meta,
        }
    )


@bp.get("/<uuid:space_id>")
@jwt_required(optional=True)
def get_space(space_id: uuid.UUID):
    space = space_service.get_visible_space(current_user, space_id)
    return jsonify({"space": space_service.serialize_space(space, current_user)})


@bp.post("/join-by-invite")
@jwt_required()
@limiter.limit("20 per hour")
def join_by_invite():
    data = InviteJoinSchema().load(request.get_json(silent=True) or {})
    space = space_service.join_by_invite(current_user, data["token"])
    return jsonify({"space": space_service.serialize_space(space, current_user)})


@bp.post("/<uuid:space_id>/invite")
@jwt_required()
def create_invite(space_id: uuid.UUID):
    token, expires_at = space_service.rotate_invite(current_user, space_id)
    return jsonify(
        {
            "token": token,
            "expires_at": expires_at.isoformat().replace("+00:00", "Z")
            if expires_at
            else None,
        }
    )


@bp.delete("/<uuid:space_id>/invite")
@jwt_required()
def revoke_invite(space_id: uuid.UUID):
    space_service.revoke_invite(current_user, space_id)
    return jsonify({"message": "Invite revoked"})


@bp.patch("/<uuid:space_id>")
@jwt_required()
def update_space(space_id: uuid.UUID):
    data = SpaceUpdateSchema().load(request.get_json(silent=True) or {})
    space = space_service.update_space(current_user, space_id, data)
    return jsonify({"space": space_service.serialize_space(space, current_user)})


@bp.post("/<uuid:space_id>/archive")
@jwt_required()
def archive_space(space_id: uuid.UUID):
    space = space_service.archive_space(current_user, space_id)
    return jsonify({"space": space_service.serialize_space(space, current_user)})


@bp.delete("/<uuid:space_id>")
@jwt_required()
def delete_space(space_id: uuid.UUID):
    space_service.delete_space(current_user, space_id)
    return jsonify({"message": "Space deleted"})
