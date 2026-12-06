"""Authenticated token encryption (Fernet) and OAuth2 PKCE helpers."""

from __future__ import annotations

import base64
import hashlib
import os
import secrets

from cryptography.fernet import Fernet, InvalidToken


def generate_pkce_pair() -> tuple[str, str]:
    """Generate (code_verifier, S256 code_challenge) for OAuth2 PKCE."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


class TokenCipher:
    """Encrypts and decrypts provider OAuth tokens using Fernet authenticated encryption."""

    def __init__(self, key: str | bytes | None = None) -> None:
        raw_key = key or os.getenv("INTEGRATION_TOKEN_ENCRYPTION_KEY", "")
        if not raw_key:
            raise RuntimeError("INTEGRATION_TOKEN_ENCRYPTION_KEY must be configured.")
        key_bytes = raw_key.encode("ascii") if isinstance(raw_key, str) else raw_key
        self._fernet = Fernet(key_bytes)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("Failed to decrypt integration credential.") from exc

