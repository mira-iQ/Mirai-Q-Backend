"""JWT callbacks: token lookup, revocation and consistent error responses."""

from __future__ import annotations

import uuid

from flask import jsonify
from sqlalchemy import select

from ....extensions import db, jwt
from ....models import RefreshToken, TokenBlocklist, User, ensure_utc, utcnow


def _error(code: str, message: str):
    return jsonify({"error": {"code": code, "message": message}}), 401


def _lookup_user(sub) -> User | None:
    if not sub:
        return None
    try:
        user_id = uuid.UUID(str(sub))
    except (ValueError, TypeError, AttributeError):
        return None
    return db.session.get(User, user_id)


def register_jwt_handlers() -> None:
    """Register callbacks on the shared JWT manager (idempotent)."""

    @jwt.token_in_blocklist_loader
    def token_is_revoked(_header, payload) -> bool:
        token_type = payload.get("type")
        jti = payload.get("jti")

        if token_type == "refresh":
            record = (
                db.session.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
                if jti
                else None
            )
            if record is None:
                return True
            return record.revoked_at is not None or ensure_utc(record.expires_at) <= utcnow()

        if jti and db.session.get(TokenBlocklist, jti) is not None:
            return True

        user = _lookup_user(payload.get("sub"))
        if user is None or user.deleted_at is not None or not user.is_active:
            return True
        return payload.get("ver") != user.token_version

    @jwt.user_lookup_loader
    def user_lookup(_header, payload):
        return _lookup_user(payload.get("sub"))

    @jwt.unauthorized_loader
    def unauthorized(_reason):
        return _error("authentication_required", "Authentication is required")

    @jwt.invalid_token_loader
    def invalid_token(_reason):
        return _error("invalid_token", "The provided token is invalid")

    @jwt.expired_token_loader
    def expired_token(_header, _payload):
        return _error("token_expired", "The provided token has expired")

    @jwt.revoked_token_loader
    def revoked_token(_header, _payload):
        return _error("token_revoked", "The provided token has been revoked")

    @jwt.needs_fresh_token_loader
    def needs_fresh_token(_header, _payload):
        return _error("fresh_token_required", "A fresh token is required")
