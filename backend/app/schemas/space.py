"""Request and response schemas for Spaces and membership."""

from __future__ import annotations

from marshmallow import ValidationError, fields, pre_load, validate, validates_schema

from .base import AwareDateTime, BaseSchema, UUIDString


class SpaceCreateSchema(BaseSchema):
    name = fields.String(required=True, validate=validate.Length(min=1, max=120))
    description = fields.String(
        allow_none=True, validate=validate.Length(max=5000)
    )
    is_public = fields.Boolean(load_default=False)

    @pre_load
    def strip_name(self, data, **kwargs):
        if isinstance(data, dict) and isinstance(data.get("name"), str):
            data = dict(data)
            data["name"] = data["name"].strip()
        return data


class SpaceUpdateSchema(BaseSchema):
    name = fields.String(validate=validate.Length(min=1, max=120))
    description = fields.String(allow_none=True, validate=validate.Length(max=5000))
    is_public = fields.Boolean()

    @pre_load
    def strip_name(self, data, **kwargs):
        if isinstance(data, dict) and isinstance(data.get("name"), str):
            data = dict(data)
            data["name"] = data["name"].strip()
        return data

    @validates_schema
    def require_a_field(self, data, **kwargs):
        if not data:
            raise ValidationError("At least one Space field is required")


class SpaceSchema(BaseSchema):
    id = UUIDString(dump_only=True)
    owner_id = UUIDString(dump_only=True)
    name = fields.String(dump_only=True)
    description = fields.String(allow_none=True, dump_only=True)
    is_public = fields.Boolean(dump_only=True)
    is_archived = fields.Boolean(dump_only=True)
    version = fields.Integer(dump_only=True)
    created_at = AwareDateTime(dump_only=True)
    updated_at = AwareDateTime(dump_only=True)


class MembershipSchema(BaseSchema):
    id = UUIDString(dump_only=True)
    user_id = UUIDString(dump_only=True)
    username = fields.String(attribute="user.username", dump_only=True)
    role = fields.String(dump_only=True)
    status = fields.String(dump_only=True)
    joined_at = AwareDateTime(dump_only=True)


class MemberRoleUpdateSchema(BaseSchema):
    role = fields.String(
        required=True,
        validate=validate.OneOf(["admin", "member"]),
    )


class OwnerTransferSchema(BaseSchema):
    new_owner_id = UUIDString(required=True)


class InviteJoinSchema(BaseSchema):
    token = fields.String(required=True, validate=validate.Length(min=20, max=256))


class JoinRequestDecisionSchema(BaseSchema):
    decision = fields.String(
        required=True,
        validate=validate.OneOf(["accept", "reject", "accepted", "rejected"]),
    )


class JoinRequestSchema(BaseSchema):
    id = UUIDString(dump_only=True)
    space_id = UUIDString(dump_only=True)
    space_name = fields.String(attribute="space.name", dump_only=True)
    user_id = UUIDString(dump_only=True)
    username = fields.String(attribute="user.username", dump_only=True)
    status = fields.String(dump_only=True)
    reviewed_by = UUIDString(dump_only=True)
    created_at = AwareDateTime(dump_only=True)
    decided_at = AwareDateTime(dump_only=True)


space_schema = SpaceSchema()
spaces_schema = SpaceSchema(many=True)
membership_schema = MembershipSchema()
memberships_schema = MembershipSchema(many=True)
join_request_schema = JoinRequestSchema()
join_requests_schema = JoinRequestSchema(many=True)
