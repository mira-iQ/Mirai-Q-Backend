"""Schema base classes and custom fields."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from marshmallow import RAISE, Schema, ValidationError, fields


class BaseSchema(Schema):
    """Base schema that rejects unknown fields by default.

    Rejecting unknown fields helps prevent clients from smuggling sensitive
    attributes such as ``role``, ``user_id`` or ``owner_id``.
    """

    class Meta:
        unknown = RAISE


class UUIDString(fields.Field):
    """Serialize UUIDs to strings and parse UUID strings on load."""

    def _serialize(self, value, attr, obj, **kwargs):
        return str(value) if value is not None else None

    def _deserialize(self, value, attr, data, **kwargs):
        if isinstance(value, uuid.UUID):
            return value
        try:
            return uuid.UUID(str(value))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValidationError("Not a valid UUID.") from exc


class AwareDateTime(fields.Field):
    """Serialize datetimes as ISO-8601 UTC strings and parse them back."""

    def _serialize(self, value, attr, obj, **kwargs):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    def _deserialize(self, value, attr, data, **kwargs):
        if value is None:
            return None
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, str):
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValidationError("Not a valid ISO-8601 datetime.") from exc
        else:
            raise ValidationError("Not a valid ISO-8601 datetime.")
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
