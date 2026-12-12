"""Request and response schemas for assignments and submissions."""

from __future__ import annotations

from marshmallow import ValidationError, fields, pre_load, validate, validates_schema

from .base import AwareDateTime, BaseSchema, UUIDString


def _strip_title(data):
    if isinstance(data, dict) and isinstance(data.get("title"), str):
        data = dict(data)
        data["title"] = data["title"].strip()
    return data


class AssignmentCreateSchema(BaseSchema):
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    instructions = fields.String(
        allow_none=True, load_default=None, validate=validate.Length(max=20000)
    )
    due_at = AwareDateTime(allow_none=True, load_default=None)

    @pre_load
    def strip_title(self, data, **kwargs):
        return _strip_title(data)


class AssignmentUpdateSchema(BaseSchema):
    title = fields.String(validate=validate.Length(min=1, max=200))
    instructions = fields.String(
        allow_none=True, validate=validate.Length(max=20000)
    )
    due_at = AwareDateTime(allow_none=True)

    @pre_load
    def strip_title(self, data, **kwargs):
        return _strip_title(data)

    @validates_schema
    def require_a_field(self, data, **kwargs):
        if not data:
            raise ValidationError("At least one assignment field is required")


class SubmissionCreateSchema(BaseSchema):
    answer = fields.String(required=True, validate=validate.Length(min=1, max=20000))


class AssignmentSchema(BaseSchema):
    id = UUIDString(dump_only=True)
    space_id = UUIDString(dump_only=True)
    created_by = UUIDString(dump_only=True)
    creator_username = fields.String(attribute="creator.username", dump_only=True)
    title = fields.String(dump_only=True)
    instructions = fields.String(allow_none=True, dump_only=True)
    due_at = AwareDateTime(dump_only=True)
    version = fields.Integer(dump_only=True)
    created_at = AwareDateTime(dump_only=True)
    updated_at = AwareDateTime(dump_only=True)


class SubmissionSchema(BaseSchema):
    id = UUIDString(dump_only=True)
    assignment_id = UUIDString(dump_only=True)
    user_id = UUIDString(dump_only=True)
    username = fields.String(attribute="user.username", dump_only=True)
    answer = fields.String(dump_only=True)
    submitted_at = AwareDateTime(dump_only=True)


assignment_schema = AssignmentSchema()
assignments_schema = AssignmentSchema(many=True)
submission_schema = SubmissionSchema()
submissions_schema = SubmissionSchema(many=True)
