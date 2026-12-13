"""Request and response schemas for shared agent runs."""

from __future__ import annotations

from marshmallow import fields, validate

from .base import AwareDateTime, BaseSchema, UUIDString


class SharedRunCreateSchema(BaseSchema):
    client_run_id = fields.String(required=True, validate=validate.Length(min=1, max=64))
    prompt = fields.String(required=True, validate=validate.Length(min=1, max=20000))
    output = fields.String(required=True, validate=validate.Length(min=1, max=100000))
    citations = fields.List(
        fields.Dict(),
        load_default=list,
        validate=validate.Length(max=50),
    )


class SharedRunSchema(BaseSchema):
    id = UUIDString(dump_only=True)
    space_id = UUIDString(dump_only=True)
    shared_by = UUIDString(dump_only=True)
    shared_by_username = fields.String(
        attribute="shared_by_user.username", dump_only=True
    )
    client_run_id = fields.String(dump_only=True)
    prompt = fields.String(dump_only=True)
    output = fields.String(dump_only=True)
    citations = fields.List(fields.Dict(), dump_only=True)
    created_at = AwareDateTime(dump_only=True)


shared_run_schema = SharedRunSchema()
shared_runs_schema = SharedRunSchema(many=True)
