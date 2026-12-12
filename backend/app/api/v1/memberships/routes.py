"""Membership and ownership routes."""

from __future__ import annotations

import uuid

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ....schemas.space import (
    MemberRoleUpdateSchema,
    OwnerTransferSchema,
    membership_schema,
    memberships_schema,
)
from ....services import membership_service, space_service

bp = Blueprint("memberships", __name__)


@bp.get("/spaces/<uuid:space_id>/members")
@jwt_required()
def list_members(space_id: uuid.UUID):
    members = membership_service.list_members(current_user, space_id)
    return jsonify({"members": memberships_schema.dump(members)})


@bp.patch("/spaces/<uuid:space_id>/members/<uuid:membership_id>")
@jwt_required()
def update_member_role(space_id: uuid.UUID, membership_id: uuid.UUID):
    data = MemberRoleUpdateSchema().load(request.get_json(silent=True) or {})
    membership = membership_service.update_member_role(
        current_user, space_id, membership_id, data["role"]
    )
    return jsonify({"member": membership_schema.dump(membership)})


@bp.delete("/spaces/<uuid:space_id>/members/<uuid:membership_id>")
@jwt_required()
def remove_member(space_id: uuid.UUID, membership_id: uuid.UUID):
    membership_service.remove_member(current_user, space_id, membership_id)
    return jsonify({"message": "Member removed"})


@bp.post("/spaces/<uuid:space_id>/leave")
@jwt_required()
def leave_space(space_id: uuid.UUID):
    membership_service.leave_space(current_user, space_id)
    return jsonify({"message": "You left the Space"})


@bp.post("/spaces/<uuid:space_id>/transfer")
@jwt_required()
def transfer_ownership(space_id: uuid.UUID):
    data = OwnerTransferSchema().load(request.get_json(silent=True) or {})
    space = membership_service.transfer_ownership(
        current_user, space_id, data["new_owner_id"]
    )
    return jsonify({"space": space_service.serialize_space(space, current_user)})
