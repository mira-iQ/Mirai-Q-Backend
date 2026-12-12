"""Response schemas for Space resources."""

from __future__ import annotations

from marshmallow import fields

from .base import AwareDateTime, BaseSchema, UUIDString


class ResourceSchema(BaseSchema):
    id = UUIDString(dump_only=True)
    space_id = UUIDString(dump_only=True)
    uploader_id = UUIDString(dump_only=True)
    uploader_username = fields.String(attribute="uploader.username", dump_only=True)
    filename = fields.String(dump_only=True)
    mime_type = fields.String(dump_only=True)
    size_bytes = fields.Integer(dump_only=True)
    checksum = fields.String(dump_only=True)
    version = fields.Integer(dump_only=True)
    created_at = AwareDateTime(dump_only=True)


resource_schema = ResourceSchema()
resources_schema = ResourceSchema(many=True)
