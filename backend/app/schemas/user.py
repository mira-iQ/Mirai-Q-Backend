"""Read-only serialization for user accounts."""

from __future__ import annotations

from marshmallow import fields

from .base import AwareDateTime, BaseSchema, UUIDString


class UserSchema(BaseSchema):
    id = UUIDString(dump_only=True)
    username = fields.String(dump_only=True)
    email = fields.Email(dump_only=True)
    avatar_url = fields.String(allow_none=True, dump_only=True)
    is_active = fields.Boolean(dump_only=True)
    created_at = AwareDateTime(dump_only=True)
    updated_at = AwareDateTime(dump_only=True)


class SessionSchema(BaseSchema):
    jti = fields.String(dump_only=True)
    user_agent = fields.String(allow_none=True, dump_only=True)
    created_at = AwareDateTime(dump_only=True)
    expires_at = AwareDateTime(dump_only=True)


user_schema = UserSchema()
session_schema = SessionSchema()
sessions_schema = SessionSchema(many=True)
