"""Request and response schemas for notifications and preferences."""

from __future__ import annotations

from marshmallow import ValidationError, fields, validate, validates_schema

from ..models.constants import NOTIFICATION_CATEGORIES
from .base import AwareDateTime, BaseSchema, UUIDString


class NotificationSchema(BaseSchema):
    id = UUIDString(dump_only=True)
    space_id = UUIDString(dump_only=True)
    type = fields.String(dump_only=True)
    payload = fields.Dict(dump_only=True)
    read_at = AwareDateTime(dump_only=True)
    version = fields.Integer(dump_only=True)
    created_at = AwareDateTime(dump_only=True)


class PreferenceSchema(BaseSchema):
    category = fields.String(dump_only=True)
    in_app_enabled = fields.Boolean(dump_only=True)
    email_enabled = fields.Boolean(dump_only=True)
    push_enabled = fields.Boolean(dump_only=True)


class PreferenceUpdateSchema(BaseSchema):
    category = fields.String(
        required=True, validate=validate.OneOf(NOTIFICATION_CATEGORIES)
    )
    in_app_enabled = fields.Boolean(allow_none=True, load_default=None)
    email_enabled = fields.Boolean(allow_none=True, load_default=None)
    push_enabled = fields.Boolean(allow_none=True, load_default=None)

    @validates_schema
    def require_a_flag(self, data, **kwargs):
        if not any(
            data.get(field) is not None
            for field in ("in_app_enabled", "email_enabled", "push_enabled")
        ):
            raise ValidationError("At least one preference flag is required")


class PreferencesUpdateSchema(BaseSchema):
    preferences = fields.List(
        fields.Nested(PreferenceUpdateSchema),
        required=True,
        validate=validate.Length(min=1, max=len(NOTIFICATION_CATEGORIES)),
    )


notification_schema = NotificationSchema()
notifications_schema = NotificationSchema(many=True)
preference_schema = PreferenceSchema()
preferences_schema = PreferenceSchema(many=True)
