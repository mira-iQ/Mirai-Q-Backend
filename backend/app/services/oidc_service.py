"""Server-side verification of Google OIDC ID tokens.

The client's claimed email is never trusted: the ID token signature, issuer,
audience and expiry are verified before any account is created or linked.

Verification uses ``google-auth`` when available. Deployments that cannot ship
that dependency, and tests, may provide a callable at
``GOOGLE_TOKEN_VERIFIER`` that returns verified claims (raising on failure).
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import select

from ..errors import ApiError, AuthenticationRequired, BadRequest, Conflict
from ..extensions import db
from ..models import User
from ..repositories import UserRepository

try:  # pragma: no cover - depends on optional production dependency
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    _GOOGLE_AUTH_AVAILABLE = True
except Exception:  # pragma: no cover
    _GOOGLE_AUTH_AVAILABLE = False

_ALLOWED_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


def _decode_with_provider(raw_token: str) -> dict:
    verifier = current_app.config.get("GOOGLE_TOKEN_VERIFIER")
    if callable(verifier):
        try:
            return verifier(raw_token)
        except Exception as exc:  # noqa: BLE001 - normalized to auth failure
            raise AuthenticationRequired("Invalid Google ID token") from exc

    client_id = current_app.config.get("GOOGLE_CLIENT_ID")
    if not client_id:
        raise BadRequest("Google sign-in is not configured")
    if not _GOOGLE_AUTH_AVAILABLE:  # pragma: no cover
        raise ApiError(
            "Google token verification is unavailable",
            status_code=503,
            code="provider_unavailable",
        )
    try:  # pragma: no cover - requires network and google-auth
        return google_id_token.verify_oauth2_token(
            raw_token, google_requests.Request(), client_id
        )
    except Exception as exc:  # pragma: no cover
        raise AuthenticationRequired("Invalid Google ID token") from exc


def _validate_claims(claims: dict) -> dict:
    if not isinstance(claims, dict):
        raise AuthenticationRequired("Invalid Google ID token")

    issuer = current_app.config.get("GOOGLE_ISSUER", "https://accounts.google.com")
    if claims.get("iss") not in _ALLOWED_ISSUERS | {issuer}:
        raise AuthenticationRequired("Invalid Google token issuer")

    exp = claims.get("exp")
    if not isinstance(exp, (int, float)):
        raise AuthenticationRequired("Google token has no expiry")
    if datetime.fromtimestamp(exp, tz=timezone.utc) <= datetime.now(timezone.utc):
        raise AuthenticationRequired("Google token has expired")

    email = claims.get("email")
    verified = claims.get("email_verified")
    if not email or verified not in (True, "true", "True"):
        raise AuthenticationRequired("A verified Google email is required")

    if not claims.get("sub"):
        raise AuthenticationRequired("Google token is missing a subject")
    return claims


def _unique_username(email: str) -> str:
    base = re.sub(r"[^a-z0-9_.-]", "", email.split("@")[0].lower())[:40] or "learner"
    candidate = base
    counter = 1
    while UserRepository.username_exists(candidate):
        suffix = f"-{counter}"
        candidate = f"{base[: 50 - len(suffix)]}{suffix}"
        counter += 1
    return candidate


def login_with_google(raw_token: str) -> User:
    """Verify a Google ID token and return the linked or newly created user."""
    claims = _validate_claims(_decode_with_provider(raw_token))
    email = claims["email"].strip().lower()
    subject = str(claims["sub"])
    picture = claims.get("picture")

    user = db.session.scalar(
        select(User).where(
            User.oauth_provider == "google", User.oauth_subject == subject
        )
    )

    if user is None:
        user = UserRepository.get_by_email(email)
        if user is not None:
            if user.deleted_at is not None:
                raise AuthenticationRequired("Account is not available")
            if user.oauth_subject and user.oauth_subject != subject:
                raise Conflict("This email is linked to another Google account")
            user.oauth_provider = "google"
            user.oauth_subject = subject
            if picture and not user.avatar_url:
                user.avatar_url = picture
        else:
            user = User(
                username=_unique_username(email),
                email=email,
                password_hash=None,
                oauth_provider="google",
                oauth_subject=subject,
                avatar_url=picture,
            )
            db.session.add(user)

    db.session.flush()
    if not user.is_active or user.deleted_at is not None:
        raise AuthenticationRequired("Account is not available")

    db.session.commit()
    return user
