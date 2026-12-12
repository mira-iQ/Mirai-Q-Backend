"""Request schemas for authentication and account endpoints."""

from __future__ import annotations

import re

from marshmallow import ValidationError, fields, pre_load, validate, validates_schema

from ..utils.security import validate_password_strength
from .base import BaseSchema

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,50}$")


def password_validator(value: str) -> str:
    try:
        return validate_password_strength(value)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


class RegisterRequestSchema(BaseSchema):
    username = fields.String(
        required=True,
        validate=[validate.Length(min=3, max=50), validate.Regexp(USERNAME_PATTERN)],
    )
    email = fields.Email(required=True, validate=validate.Length(max=255))
    password = fields.String(
        required=True, load_only=True, validate=password_validator
    )

    @pre_load
    def normalize_identity(self, data, **kwargs):
        if isinstance(data, dict):
            data = dict(data)
            if isinstance(data.get("username"), str):
                data["username"] = data["username"].strip().lower()
            if isinstance(data.get("email"), str):
                data["email"] = data["email"].strip().lower()
        return data


class LoginRequestSchema(BaseSchema):
    identifier = fields.String(required=True, validate=validate.Length(min=3, max=255))
    password = fields.String(required=True, load_only=True)

    @pre_load
    def normalize_identity(self, data, **kwargs):
        if isinstance(data, dict) and isinstance(data.get("identifier"), str):
            data = dict(data)
            data["identifier"] = data["identifier"].strip().lower()
        return data


class LogoutRequestSchema(BaseSchema):
    revoke_access = fields.Boolean(load_default=False)
    all_devices = fields.Boolean(load_default=False)


class GoogleLoginRequestSchema(BaseSchema):
    id_token = fields.String(required=True, load_only=True, validate=validate.Length(max=8192))


class PasswordChangeRequestSchema(BaseSchema):
    current_password = fields.String(required=True, load_only=True)
    new_password = fields.String(
        required=True, load_only=True, validate=password_validator
    )


class ProfileUpdateRequestSchema(BaseSchema):
    username = fields.String(
        validate=[validate.Length(min=3, max=50), validate.Regexp(USERNAME_PATTERN)]
    )
    email = fields.Email(validate=validate.Length(max=255))
    avatar_url = fields.URL(allow_none=True, validate=validate.Length(max=500))

    @validates_schema
    def require_at_least_one_field(self, data, **kwargs):
        if not data:
            raise ValidationError("At least one profile field is required")

    @pre_load
    def normalize_identity(self, data, **kwargs):
        if isinstance(data, dict):
            data = dict(data)
            if isinstance(data.get("username"), str):
                data["username"] = data["username"].strip().lower()
            if isinstance(data.get("email"), str):
                data["email"] = data["email"].strip().lower()
        return data


class DeleteAccountRequestSchema(BaseSchema):
    password = fields.String(load_only=True, allow_none=True)
    confirm = fields.Boolean(required=True)

    @validates_schema
    def require_confirmation(self, data, **kwargs):
        if data.get("confirm") is not True:
            raise ValidationError("Account deletion must be explicitly confirmed", "confirm")


register_schema = RegisterRequestSchema()
login_schema = LoginRequestSchema()
logout_schema = LogoutRequestSchema()
google_login_schema = GoogleLoginRequestSchema()
password_change_schema = PasswordChangeRequestSchema()
profile_update_schema = ProfileUpdateRequestSchema()
delete_account_schema = DeleteAccountRequestSchema()
