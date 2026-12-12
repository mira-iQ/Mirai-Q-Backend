"""Security primitives for credentials and opaque secrets.

Passwords are hashed with Argon2id. Opaque secrets (invite tokens, refresh
token fingerprints) use a SHA-256 digest; these secrets are high entropy so a
fast digest is appropriate and avoids storing the raw secret.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2id."""
    return _hasher.hash(password)


def verify_password(stored_hash: str | None, password: str | None) -> bool:
    """Verify a password against a stored Argon2 hash without raising."""
    if not stored_hash or not password:
        return False
    try:
        return _hasher.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    try:
        return _hasher.check_needs_rehash(stored_hash)
    except (VerificationError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> str:
    """Raise :class:`ValueError` when a password is too weak."""
    if not isinstance(password, str):
        raise ValueError("Password must be a string")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at most {MAX_PASSWORD_LENGTH} characters")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Password must contain at least one letter and one number")
    return password


def sha256_hex(value: str) -> str:
    """Return the hex SHA-256 digest of a UTF-8 string."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def generate_opaque_token(nbytes: int = 32) -> str:
    """Generate a URL-safe, high-entropy opaque secret."""
    return secrets.token_urlsafe(nbytes)


def constant_time_equals(left: str | None, right: str | None) -> bool:
    """Compare two strings without leaking timing information."""
    if left is None or right is None:
        return False
    return hmac.compare_digest(str(left), str(right))
