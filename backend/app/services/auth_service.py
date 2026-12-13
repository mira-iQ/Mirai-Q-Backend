"""Registration, authentication and profile services.

Services own transactions and business rules. They never build SQL by string
concatenation and never trust client-supplied identity or role fields.
"""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError

from ..errors import AuthenticationRequired, Conflict
from ..extensions import db
from ..models import User, utcnow
from ..models.constants import CHANGE_UPDATE
from ..repositories import UserRepository
from ..schemas.user import user_schema
from ..utils.security import hash_password, password_needs_rehash, verify_password
from . import token_service
from .change_log_service import record_user_change

# A valid hash used to keep invalid-login timing closer to the success path.
_DUMMY_PASSWORD_HASH = hash_password("miraiq-dummy-password-not-real")


def register_user(*, username: str, email: str, password: str) -> User:
    """Create a new email/password account."""
    if UserRepository.email_exists(email):
        raise Conflict("An account with this email already exists")
    if UserRepository.username_exists(username):
        raise Conflict("That username is already taken")

    user = User(
        username=username.strip().lower(),
        email=email.strip().lower(),
        password_hash=hash_password(password),
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError as exc:  # race between check and insert
        db.session.rollback()
        raise Conflict("An account with those details already exists") from exc
    return user


def authenticate(*, identifier: str, password: str) -> User:
    """Authenticate by email or username with a generic failure message."""
    user = UserRepository.find_by_identifier(identifier)
    if user is None or not user.is_active or user.deleted_at is not None:
        verify_password(_DUMMY_PASSWORD_HASH, password)
        raise AuthenticationRequired("Invalid credentials")

    if not verify_password(user.password_hash, password):
        raise AuthenticationRequired("Invalid credentials")

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        db.session.commit()
    return user


def update_profile(user: User, data: dict) -> User:
    """Update permitted profile fields for the authenticated user."""
    username = data.get("username")
    email = data.get("email")
    changed = False

    if username is not None and username != user.username:
        if UserRepository.username_exists(username):
            raise Conflict("That username is already taken")
        user.username = username
        changed = True

    if email is not None and email != user.email:
        if UserRepository.email_exists(email):
            raise Conflict("An account with this email already exists")
        user.email = email
        changed = True

    if "avatar_url" in data:
        user.avatar_url = data["avatar_url"]
        changed = True

    if changed:
        db.session.flush()
        record_user_change(
            user.id,
            entity_type="user",
            entity_id=user.id,
            operation=CHANGE_UPDATE,
            actor_id=user.id,
            payload=user_schema.dump(user),
        )

    db.session.commit()
    return user


def change_password(user: User, *, current_password: str, new_password: str) -> None:
    """Change a password, revoking sessions and invalidating issued tokens."""
    if not verify_password(user.password_hash, current_password):
        raise AuthenticationRequired("Current password is incorrect")
    if verify_password(user.password_hash, new_password):
        raise Conflict("New password must differ from the current password")

    user.password_hash = hash_password(new_password)
    user.token_version += 1
    token_service.revoke_all_refresh_tokens(user)
    db.session.commit()


def delete_account(user: User, *, password: str | None = None) -> None:
    """Soft-delete an account after re-authentication.

    Owners must transfer or delete their Spaces first so shared content is not
    orphaned. Identifiers are anonymized so the email/username can be reused and
    personal data is no longer stored.
    """
    if user.password_hash and not verify_password(user.password_hash, password or ""):
        raise AuthenticationRequired("Re-authentication is required")

    if UserRepository.owned_space_count(user.id) > 0:
        raise Conflict("Transfer or delete owned Spaces before deleting your account")

    token_service.revoke_all_refresh_tokens(user)

    suffix = uuid.uuid4().hex[:12]
    user.deleted_at = utcnow()
    user.is_active = False
    user.token_version += 1
    user.email = f"deleted+{suffix}@invalid.local"
    user.username = f"deleted_{suffix}"
    user.avatar_url = None
    user.password_hash = None
    user.oauth_provider = None
    user.oauth_subject = None
    db.session.commit()
