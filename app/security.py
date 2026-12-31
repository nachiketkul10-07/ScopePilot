"""Cryptographic helpers for Argon2id passwords, sessions, CSRF, and rate-limit keys."""

from __future__ import annotations

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a password with Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a password against an Argon2id hash without raising on mismatch."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_password_rehash(password_hash: str) -> bool:
    """Return True if stored Argon2 hash uses outdated parameters."""
    return _password_hasher.check_needs_rehash(password_hash)


def generate_session_token() -> str:
    """Generate a high-entropy opaque session cookie token."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """Hash an opaque session token with SHA-256 for database storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def derive_csrf_token(secret_key: str, session_token_hash: str) -> str:
    """Derive a session-bound CSRF token without storing it in plaintext."""
    return hmac.new(
        key=secret_key.encode("utf-8"),
        msg=f"csrf:{session_token_hash}".encode(),
        digestmod=hashlib.sha256,
    ).hexdigest()


def verify_csrf_token(secret_key: str, session_token_hash: str, candidate: str) -> bool:
    """Constant-time check of a CSRF token bound to the current session."""
    if not candidate:
        return False
    expected = derive_csrf_token(secret_key, session_token_hash)
    return hmac.compare_digest(expected, candidate)


def hmac_key_hash(secret_key: str, namespace: str, value: str) -> str:
    """Keyed hash for email/IP identifiers stored in login_attempts."""
    return hmac.new(
        key=secret_key.encode("utf-8"),
        msg=f"{namespace}:{value.strip().lower()}".encode(),
        digestmod=hashlib.sha256,
    ).hexdigest()
