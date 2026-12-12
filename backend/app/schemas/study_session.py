"""Request and response schemas for study sessions."""

from __future__ import annotations

from marshmallow import ValidationError, fields, pre_load, validate, validates_schema

from .base import AwareDateTime, BaseSchema, UUIDString


def _strip_title(data):
    if isinstance(data, dict) and isinstance(data.get("title"), str):
        data = dict(data)
        data["title"] = data["title"].strip()
    return data


class StudySessionCreateSchema(BaseSchema):
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    starts_at = AwareDateTime(required=True)
    ends_at = AwareDateTime(allow_none=True, load_default=None)

    @pre_load
    def strip_title(self, data, **kwargs):
        return _strip_title(data)

    @validates_schema
    def ordered_times(self, data, **kwargs):
        if data.get("ends_at") is not None and data["ends_at"] <= data["starts_at"]:
            raise ValidationError(
                "ends_at must be after starts_at", field_name="ends_at"
            )


class StudySessionUpdateSchema(BaseSchema):
    title = fields.String(validate=validate.Length(min=1, max=200))
    starts_at = AwareDateTime()
    ends_at = AwareDateTime(allow_none=True)

    @pre_load
    def strip_title(self, data, **kwargs):
        return _strip_title(data)

    @validates_schema
    def require_a_field(self, data, **kwargs):
        if not data:
            raise ValidationError("At least one study session field is required")

    @validates_schema
    def ordered_times(self, data, **kwargs):
        if "starts_at" in data and data.get("ends_at") is not None:
            if data["ends_at"] <= data["starts_at"]:
                raise ValidationError(
                    "ends_at must be after starts_at", field_name="ends_at"
                )


class StudySessionSchema(BaseSchema):
    id = UUIDString(dump_only=True)
    space_id = UUIDString(dump_only=True)
    created_by = UUIDString(dump_only=True)
    creator_username = fields.String(attribute="creator.username", dump_only=True)
    title = fields.String(dump_only=True)
    starts_at = AwareDateTime(dump_only=True)
    ends_at = AwareDateTime(dump_only=True)
    version = fields.Integer(dump_only=True)
    created_at = AwareDateTime(dump_only=True)
    updated_at = AwareDateTime(dump_only=True)


study_session_schema = StudySessionSchema()
study_sessions_schema = StudySessionSchema(many=True)
