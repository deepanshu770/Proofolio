"""Cryptographic helpers for Fernet token encryption, HS256 JWTs, and internal secrets."""

import hmac
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError


class SecurityError(AuthenticationError, ValueError):
    """Raised when encryption, decryption, or token validation fails."""

    default_status_code = 401
    default_error_code = "security_error"


def _get_fernet() -> Fernet:
    """Instantiate a Fernet cipher from the configured GITHUB_TOKEN_ENCRYPTION_KEY."""
    settings = get_settings()
    key = settings.GITHUB_TOKEN_ENCRYPTION_KEY.strip()
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise SecurityError(
            "Server encryption configuration is invalid.",
            status_code=500,
            error_code="configuration_error",
            internal_message=f"Invalid GITHUB_TOKEN_ENCRYPTION_KEY: {exc}",
        ) from exc


def encrypt_token(plaintext: str) -> str:
    """Encrypt a sensitive OAuth token at rest using Fernet symmetric encryption."""
    if not plaintext:
        raise SecurityError("Cannot encrypt an empty token.")
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_token(ciphertext: str) -> str:
    """Decrypt a Fernet-encrypted OAuth token and reject tampered ciphertexts."""
    if not ciphertext:
        raise SecurityError("Cannot decrypt an empty ciphertext.")
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise SecurityError("Encrypted token is invalid or tampered.") from exc


def create_access_jwt(
    candidate_id: str,
    slug: str,
    expires_in_seconds: int | None = None,
) -> str:
    """Mint a signed HS256 JWT containing the candidate ID and portfolio slug."""
    settings = get_settings()
    ttl = expires_in_seconds or settings.BACKEND_JWT_EXPIRE_SECONDS
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(candidate_id),
        "slug": slug,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl)).timestamp()),
    }
    return jwt.encode(
        payload,
        settings.BACKEND_JWT_SECRET,
        algorithm=settings.BACKEND_JWT_ALGORITHM,
    )


def verify_access_jwt(token: str) -> dict[str, Any]:
    """Verify an HS256 candidate JWT and return its decoded claims."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.BACKEND_JWT_SECRET,
            algorithms=[settings.BACKEND_JWT_ALGORITHM],
        )
    except jwt.PyJWTError as exc:
        raise SecurityError("Invalid or expired access token.") from exc

    if not payload.get("sub"):
        raise SecurityError("Token missing subject claim.")
    return payload


def verify_internal_secret(provided_secret: str | None) -> bool:
    """Compare the provided `X-Internal-Secret` header in constant time."""
    if not provided_secret:
        return False
    settings = get_settings()
    return hmac.compare_digest(provided_secret, settings.INTERNAL_API_SECRET)
