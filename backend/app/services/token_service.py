"""JWT issuing, refresh-token rotation and revocation.

Refresh tokens are single-use. Presenting an already-rotated token is treated
as possible theft and revokes every active refresh token for that user.
"""

from __future__ import annotations

from datetime import datetime, timezone

from flask_jwt_extended import create_access_token, create_refresh_token, decode_token, get_jwt
from sqlalchemy import select, update

from ..errors import AuthenticationRequired
from ..extensions import db
from ..models import RefreshToken, TokenBlocklist, User, ensure_utc, utcnow
from ..utils.security import sha256_hex


def _create_pair(user: User):
    refresh = create_refresh_token(
        identity=str(user.id), additional_claims={"ver": user.token_version}
    )
    refresh_claims = decode_token(refresh)
    # Link the access token to its refresh session so logout can revoke exactly
    # this session instead of every session on the account.
    access = create_access_token(
        identity=str(user.id),
        additional_claims={"ver": user.token_version, "sid": refresh_claims["jti"]},
    )
    access_claims = decode_token(access)
    return access, refresh, access_claims, refresh_claims


def _persist_refresh(user: User, refresh: str, refresh_claims: dict, user_agent: str | None):
    record = RefreshToken(
        user_id=user.id,
        jti=refresh_claims["jti"],
        token_hash=sha256_hex(refresh),
        expires_at=datetime.fromtimestamp(refresh_claims["exp"], tz=timezone.utc),
        user_agent=(user_agent or "")[:255] or None,
    )
    db.session.add(record)
    return record


def _payload(access: str, refresh: str, access_claims: dict) -> dict:
    now = int(datetime.now(timezone.utc).timestamp())
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "Bearer",
        "expires_in": max(0, int(access_claims["exp"]) - now),
    }


def issue_tokens(user: User, *, user_agent: str | None = None) -> dict:
    """Issue a new access/refresh pair and record the refresh token."""
    access, refresh, access_claims, refresh_claims = _create_pair(user)
    _persist_refresh(user, refresh, refresh_claims, user_agent)
    db.session.commit()
    return _payload(access, refresh, access_claims)


def rotate_refresh_token(
    user: User, raw_refresh: str | None, *, user_agent: str | None = None
) -> dict:
    """Rotate a refresh token, detecting reuse of an already-rotated token."""
    claims = get_jwt()
    jti = claims.get("jti")
    record = (
        db.session.scalar(select(RefreshToken).where(RefreshToken.jti == jti)) if jti else None
    )
    if record is None:
        raise AuthenticationRequired("Refresh token is not recognized")

    if record.token_hash != sha256_hex(raw_refresh or ""):
        _revoke_everything(user)
        raise AuthenticationRequired("Refresh token is invalid")

    if record.revoked_at is not None:
        # Reuse of a rotated token: assume compromise and revoke everything.
        _revoke_everything(user)
        raise AuthenticationRequired("Refresh token has already been used")

    if ensure_utc(record.expires_at) <= utcnow():
        raise AuthenticationRequired("Refresh token has expired")

    access, refresh, access_claims, refresh_claims = _create_pair(user)
    _persist_refresh(user, refresh, refresh_claims, user_agent)
    record.revoked_at = utcnow()
    record.replaced_by_jti = refresh_claims["jti"]
    db.session.commit()
    return _payload(access, refresh, access_claims)


def _revoke_everything(user: User) -> None:
    """Invalidate all sessions and currently issued access tokens."""
    user.token_version += 1
    revoke_all_refresh_tokens(user)
    db.session.commit()


def revoke_all_refresh_tokens(user: User) -> None:
    """Revoke every active refresh token for a user (no commit)."""
    db.session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def revoke_refresh_token(user: User, jti: str) -> bool:
    """Revoke a single refresh token owned by the user."""
    record = db.session.scalar(
        select(RefreshToken).where(
            RefreshToken.jti == jti, RefreshToken.user_id == user.id
        )
    )
    if record is None:
        return False
    if record.revoked_at is not None:
        return False
    record.revoked_at = utcnow()
    return True


def list_active_sessions(user: User) -> list[RefreshToken]:
    return list(
        db.session.scalars(
            select(RefreshToken)
            .where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > utcnow(),
            )
            .order_by(RefreshToken.created_at.desc())
        ).all()
    )


def blocklist_access_token(jti: str | None, user_id, expires_at: datetime) -> None:
    """Immediately revoke the current access token (no commit)."""
    if not jti:
        return
    if db.session.get(TokenBlocklist, jti) is None:
        db.session.add(
            TokenBlocklist(
                jti=jti, token_type="access", user_id=user_id, expires_at=expires_at
            )
        )
