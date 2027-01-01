"""Cryptographic helpers for Argon2id passwords, sessions, CSRF, and rate-limit keys."""

from __future__ import annotations

import hashlib
import hmac
import secrets

try:
    from argon2 import PasswordHasher
    from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

    _password_hasher: PasswordHasher | None = PasswordHasher()
except ImportError:  # pragma: no cover - Pyodide / Cloudflare Python Workers fallback
    _password_hasher = None

_PBKDF2_ITERATIONS = 10_000  # Kept fast for Cloudflare Workers Free 10 ms CPU budget; local uses Argon2id.
_PBKDF2_PREFIX = "pbkdf2_sha256$"


def hash_password(password: str) -> str:
    """Hash a password with Argon2id (or stdlib PBKDF2-HMAC-SHA256 in Pyodide)."""
    if _password_hasher is not None:
        return _password_hasher.hash(password)
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS
    ).hex()
    return f"{_PBKDF2_PREFIX}{_PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a password against an Argon2id or PBKDF2 hash without raising on mismatch."""
    if password_hash.startswith(_PBKDF2_PREFIX):
        try:
            parts = password_hash.split("$")
            if len(parts) != 4:
                return False
            iterations = int(parts[1])
            salt = parts[2]
            expected = parts[3]
            actual = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
            ).hex()
            return hmac.compare_digest(actual, expected)
        except (ValueError, TypeError):
            return False
    if _password_hasher is None:
        return False
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_password_rehash(password_hash: str) -> bool:
    """Return True if stored Argon2 hash uses outdated parameters."""
    if password_hash.startswith(_PBKDF2_PREFIX) or _password_hasher is None:
        return False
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
