import hmac
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class SecurityError(ValueError):
    """Raised when encryption, decryption, or token validation fails."""


def _get_fernet() -> Fernet:
    """Return a Fernet instance configured from settings."""
    settings = get_settings()
    key = settings.GITHUB_TOKEN_ENCRYPTION_KEY.strip()
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise SecurityError("Invalid GITHUB_TOKEN_ENCRYPTION_KEY configuration.") from exc


def encrypt_token(plaintext: str) -> str:
    """Encrypt a sensitive OAuth token with Fernet symmetric encryption."""
    if not plaintext:
        raise SecurityError("Cannot encrypt an empty token.")
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_token(ciphertext: str) -> str:
    """Decrypt a Fernet-encrypted token."""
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
    """Mint an HS256 JWT for authenticated candidate API requests."""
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
    """Verify and decode an HS256 candidate JWT."""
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
    """Compare X-Internal-Secret in constant time."""
    if not provided_secret:
        return False
    settings = get_settings()
    return hmac.compare_digest(provided_secret, settings.INTERNAL_API_SECRET)
