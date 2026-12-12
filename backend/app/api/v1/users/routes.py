"""Authenticated user profile, credential and session routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ....errors import NotFound
from ....extensions import db
from ....schemas.auth import (
    delete_account_schema,
    password_change_schema,
    profile_update_schema,
)
from ....schemas.user import sessions_schema, user_schema
from ....services import auth_service, token_service

bp = Blueprint("users", __name__)


def _user_agent() -> str | None:
    return request.user_agent.string or None


@bp.get("/me")
@jwt_required()
def get_me():
    return jsonify({"user": user_schema.dump(current_user)})


@bp.patch("/me")
@jwt_required()
def update_me():
    data = profile_update_schema.load(request.get_json(silent=True) or {})
    user = auth_service.update_profile(current_user, data)
    return jsonify({"user": user_schema.dump(user)})


@bp.delete("/me")
@jwt_required()
def delete_me():
    data = delete_account_schema.load(request.get_json(silent=True) or {})
    auth_service.delete_account(current_user, password=data.get("password"))
    return jsonify({"message": "Account deleted"})


@bp.post("/me/password")
@jwt_required()
def change_password():
    data = password_change_schema.load(request.get_json(silent=True) or {})
    auth_service.change_password(
        current_user,
        current_password=data["current_password"],
        new_password=data["new_password"],
    )
    # Other sessions were revoked; issue a fresh pair for this device.
    tokens = token_service.issue_tokens(current_user, user_agent=_user_agent())
    return jsonify({"message": "Password updated", "tokens": tokens})


@bp.get("/me/sessions")
@jwt_required()
def list_sessions():
    sessions = token_service.list_active_sessions(current_user)
    return jsonify({"sessions": sessions_schema.dump(sessions)})


@bp.delete("/me/sessions/<string:jti>")
@jwt_required()
def revoke_session(jti: str):
    revoked = token_service.revoke_refresh_token(current_user, jti)
    if not revoked:
        raise NotFound("Session not found")
    db.session.commit()
    return jsonify({"message": "Session revoked"})
