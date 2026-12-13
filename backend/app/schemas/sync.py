"""Request schemas for offline sync batches."""

from __future__ import annotations

import json

from flask import current_app
from marshmallow import ValidationError, fields, validate, validates_schema

from .base import BaseSchema, UUIDString


class SyncOperationSchema(BaseSchema):
    operation_id = fields.String(
        required=True, validate=validate.Length(min=1, max=64)
    )
    type = fields.String(required=True, validate=validate.Length(min=1, max=80))
    entity_id = UUIDString(load_default=None, allow_none=True)
    base_version = fields.Integer(
        load_default=None, allow_none=True, validate=validate.Range(min=0)
    )
    payload = fields.Dict(required=True)


class SyncBatchSchema(BaseSchema):
    device_id = fields.String(
        load_default=None, allow_none=True, validate=validate.Length(max=100)
    )
    operations = fields.List(
        fields.Nested(SyncOperationSchema), required=True, validate=validate.Length(min=1)
    )

    @validates_schema
    def bounded_batch(self, data, **kwargs):
        operations = data.get("operations")
        if operations is None:
            return
        max_operations = int(current_app.config["SYNC_MAX_BATCH_OPERATIONS"])
        if len(operations) > max_operations:
            raise ValidationError(
                f"A batch may contain at most {max_operations} operations",
                field_name="operations",
            )
        max_bytes = int(current_app.config["SYNC_MAX_PAYLOAD_BYTES"])
        total = sum(
            len(json.dumps(operation.get("payload") or {}, separators=(",", ":")))
            for operation in operations
        )
        if total > max_bytes:
            raise ValidationError(
                f"Batch payload must be {max_bytes} bytes or smaller",
                field_name="operations",
            )
