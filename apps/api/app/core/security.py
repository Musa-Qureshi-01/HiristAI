"""JWT token utilities for Clerk integration."""
from __future__ import annotations

import time
from typing import Any

from jose import JWTError, jwt

from app.core.config import settings

ALGORITHM = "RS256"


def create_access_token(
    subject: str | int,
    expires_in: int = 3600,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Create a signed JWT access token.

    Args:
        subject: The token subject (usually user id or clerk_id).
        expires_in: Token lifetime in seconds.
        extra_claims: Additional payload claims.

    Returns:
        Encoded JWT string.
    """
    now = int(time.time())
    payload: dict[str, Any] = {
        "sub": str(subject),
        "iat": now,
        "exp": now + expires_in,
        "iss": "hiristai",
    }
    if extra_claims:
        payload.update(extra_claims)

    return jwt.encode(payload, settings.APP_SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and verify a JWT access token.

    Args:
        token: Encoded JWT string.

    Returns:
        Decoded payload dict.

    Raises:
        JWTError: If the token is invalid or expired.
    """
    return jwt.decode(token, settings.APP_SECRET_KEY, algorithms=["HS256"])


def verify_clerk_token(token: str, jwks: dict[str, Any]) -> dict[str, Any]:
    """Verify a Clerk-issued JWT using JWKS.

    Args:
        token: The raw Clerk session JWT.
        jwks: The JSON Web Key Set fetched from Clerk's JWKS endpoint.

    Returns:
        Decoded and verified claims.

    Raises:
        JWTError: If verification fails.
    """
    header = jwt.get_unverified_header(token)
    kid = header.get("kid")
    key = next(
        (k for k in jwks.get("keys", []) if k.get("kid") == kid),
        None,
    )
    if key is None:
        raise JWTError(f"No matching key found for kid={kid}")

    return jwt.decode(
        token,
        key,
        algorithms=[ALGORITHM],
        options={"verify_aud": False},
    )


def extract_token_from_header(authorization: str) -> str:
    """Extract the raw token from an Authorization: Bearer <token> header.

    Args:
        authorization: The full Authorization header value.

    Returns:
        The raw token string.

    Raises:
        ValueError: If the header format is invalid.
    """
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise ValueError("Invalid authorization header format. Expected 'Bearer <token>'.")
    return parts[1]
