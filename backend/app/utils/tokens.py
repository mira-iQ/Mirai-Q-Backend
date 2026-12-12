"""Opaque token and request-header helpers.

Invite secrets are generated as high-entropy tokens and only their digest is
stored. Bearer tokens are read from the Authorization header for refresh-token
fingerprint checks.
"""

from __future__ import annotations

from flask import request

from .security import constant_time_equals, generate_opaque_token, sha256_hex

INVITE_TOKEN_BYTES = 32


def generate_invite_token() -> str:
    return generate_opaque_token(INVITE_TOKEN_BYTES)


def hash_invite_token(raw_token: str) -> str:
    return sha256_hex(raw_token)


def verify_invite_token(raw_token: str | None, stored_hash: str | None) -> bool:
    if not raw_token or not stored_hash:
        return False
    return constant_time_equals(sha256_hex(raw_token), stored_hash)


def raw_bearer_token() -> str | None:
    """Extract the raw bearer token from the Authorization header."""
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    return token.strip()
