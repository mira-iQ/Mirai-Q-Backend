"""Registration, authentication and profile services.

Services own transactions and business rules. They never build SQL by string
concatenation and never trust client-supplied identity or role fields.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError

from ..errors import AuthenticationRequired, Conflict
from ..extensions import db
from ..models import User
from ..repositories import UserRepository
from ..utils.security import hash_password, password_needs_rehash, verify_password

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

    if username is not None and username != user.username:
        if UserRepository.username_exists(username):
            raise Conflict("That username is already taken")
        user.username = username

    if email is not None and email != user.email:
        if UserRepository.email_exists(email):
            raise Conflict("An account with this email already exists")
        user.email = email

    if "avatar_url" in data:
        user.avatar_url = data["avatar_url"]

    db.session.commit()
    return user
