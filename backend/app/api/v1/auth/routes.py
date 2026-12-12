"""Authentication and session routes."""

from __future__ import annotations

from datetime import datetime, timezone

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, get_jwt, jwt_required

from ....extensions import db, limiter
from ....models import utcnow
from ....schemas.auth import (
    google_login_schema,
    login_schema,
    logout_schema,
    register_schema,
)
from ....schemas.user import user_schema
from ....services import auth_service, oidc_service, token_service
from ....utils.tokens import raw_bearer_token

bp = Blueprint("auth", __name__)


def _user_agent() -> str | None:
    agent = request.user_agent.string
    return agent or None


@bp.post("/register")
@limiter.limit("10 per hour")
def register():
    data = register_schema.load(request.get_json(silent=True) or {})
    user = auth_service.register_user(
        username=data["username"], email=data["email"], password=data["password"]
    )
    tokens = token_service.issue_tokens(user, user_agent=_user_agent())
    return jsonify({"user": user_schema.dump(user), "tokens": tokens}), 201


@bp.post("/login")
@limiter.limit("10 per minute")
def login():
    data = login_schema.load(request.get_json(silent=True) or {})
    user = auth_service.authenticate(
        identifier=data["identifier"], password=data["password"]
    )
    tokens = token_service.issue_tokens(user, user_agent=_user_agent())
    return jsonify({"user": user_schema.dump(user), "tokens": tokens})


@bp.post("/refresh")
@jwt_required(refresh=True, skip_revocation_check=True)
@limiter.limit("60 per hour")
def refresh():
    # Revocation is handled inside rotate_refresh_token so that reuse of an
    # already-rotated token can revoke every active session for the account.
    tokens = token_service.rotate_refresh_token(
        current_user, raw_bearer_token(), user_agent=_user_agent()
    )
    return jsonify({"tokens": tokens})


@bp.post("/logout")
@jwt_required()
def logout():
    data = logout_schema.load(request.get_json(silent=True) or {})
    claims = get_jwt()

    if data.get("all_devices"):
        current_user.token_version += 1
        token_service.revoke_all_refresh_tokens(current_user)
    else:
        session_id = claims.get("sid")
        if session_id:
            token_service.revoke_refresh_token(current_user, session_id)

    exp = claims.get("exp")
    expires_at = (
        datetime.fromtimestamp(exp, tz=timezone.utc) if isinstance(exp, (int, float)) else utcnow()
    )
    token_service.blocklist_access_token(claims.get("jti"), current_user.id, expires_at)
    db.session.commit()
    return jsonify({"message": "Logged out"})


@bp.post("/google")
@limiter.limit("10 per hour")
def google_login():
    data = google_login_schema.load(request.get_json(silent=True) or {})
    user = oidc_service.login_with_google(data["id_token"])
    tokens = token_service.issue_tokens(user, user_agent=_user_agent())
    return jsonify({"user": user_schema.dump(user), "tokens": tokens})
