"""Opaque, tamper-evident sync cursors.

A cursor encodes the last change-log sequence the client has applied. It is
signed and bound to the authenticated user so clients cannot jump ahead by
editing a number or read another user's feed.
"""

from __future__ import annotations

import base64
import hashlib
import hmac

from flask import current_app

from ..errors import BadRequest

_SIGNATURE_LENGTH = 24


def _secret() -> bytes:
    return str(current_app.config["SECRET_KEY"]).encode("utf-8")


def _signature(message: str) -> str:
    return hmac.new(
        _secret(), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()[:_SIGNATURE_LENGTH]


def encode_cursor(user_id, sequence: int) -> str:
    message = f"{user_id}:{int(sequence)}"
    raw = f"{message}:{_signature(message)}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(user_id, cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        cursor_user, sequence_text, signature = raw.rsplit(":", 2)
        message = f"{cursor_user}:{sequence_text}"
        if not hmac.compare_digest(signature, _signature(message)):
            raise ValueError("bad signature")
        if cursor_user != str(user_id):
            raise ValueError("wrong user")
        sequence = int(sequence_text)
        if sequence < 0:
            raise ValueError("negative sequence")
    except (ValueError, UnicodeDecodeError, TypeError) as exc:
        raise BadRequest("Invalid sync cursor") from exc
    return sequence
