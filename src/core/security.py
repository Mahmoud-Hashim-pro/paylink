"""Banking-grade cryptographic & authentication primitives: Argon2id, strict HS256 JWT, constant-time HMAC."""

from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError

from src.core.exceptions import AuthenticationError

# Argon2id configuration (OWASP recommended)
_PASSWORD_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=19456,
    parallelism=1,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def hash_password(plain_password: str) -> str:
    """Hash password with Argon2id (never plaintext, MD5, or SHA1)."""
    if not plain_password or len(plain_password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    return _PASSWORD_HASHER.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify password against an Argon2id hash in constant time."""
    if not password_hash.startswith("$argon2id$"):
        return False
    try:
        return _PASSWORD_HASHER.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def create_jwt_token(
    *,
    subject: str,
    role: str,
    token_type: str,
    secret_key: str,
    expires_minutes: int,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Mint a strictly HS256-signed JWT access or refresh token."""
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "token_type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, secret_key, algorithm="HS256")


def decode_jwt_token(token: str, secret_key: str, expected_type: str = "access") -> dict[str, Any]:
    """Decode and strictly verify JWT (explicitly rejects alg='none' and wrong token types)."""
    if not token or token.count(".") != 2:
        raise AuthenticationError("INVALID_TOKEN", "Malformed bearer token.")

    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("INVALID_TOKEN", "Malformed JWT header.") from exc

    alg = str(header.get("alg", "")).upper()
    if alg != "HS256":
        raise AuthenticationError("INVALID_TOKEN_ALGORITHM", "Unsupported JWT signing algorithm.")

    try:
        claims = jwt.decode(
            token,
            secret_key,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "role", "token_type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("TOKEN_EXPIRED", "Authentication token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("INVALID_TOKEN", "Invalid authentication token.") from exc

    if claims.get("token_type") != expected_type:
        raise AuthenticationError("INVALID_TOKEN_TYPE", f"Expected '{expected_type}' token.")

    return claims


def compute_sha256_hex(data: bytes) -> str:
    """Compute SHA-256 hex digest for idempotency payloads and settlement files."""
    return hashlib.sha256(data).hexdigest()


def compute_hmac_sha256(secret: str, payload: bytes) -> str:
    """Compute HMAC-SHA256 hex signature."""
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_hmac_sha256(secret: str, payload: bytes, provided_signature: str) -> bool:
    """Verify HMAC-SHA256 using constant-time comparison to prevent timing attacks."""
    if not provided_signature:
        return False
    expected = compute_hmac_sha256(secret, payload)
    clean_provided = provided_signature.removeprefix("sha256=").strip().lower()
    return hmac.compare_digest(expected.lower(), clean_provided)
