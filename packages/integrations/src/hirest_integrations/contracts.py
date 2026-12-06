"""Common contracts and exceptions for HiristAI Integration Hub providers."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Protocol

from pydantic import BaseModel, Field

ProviderName = Literal["google_gmail", "microsoft_outlook"]


class IntegrationError(Exception):
    """Base error for integration adapters."""


class IntegrationAuthError(IntegrationError):
    """Raised when OAuth authorization, refresh, or revocation fails (reauth_required)."""


class CursorExpiredError(IntegrationError):
    """Raised when Gmail historyId or Outlook deltaLink has expired."""


class ProviderRateLimitError(IntegrationError):
    """Raised when an upstream mailbox provider throttles requests."""

    def __init__(self, message: str, *, retry_after_s: float = 5.0) -> None:
        super().__init__(message)
        self.retry_after_s = retry_after_s


class OAuthTokens(BaseModel):
    """Normalized OAuth token bundle returned by provider adapters."""

    access_token: str
    refresh_token: str | None = None
    expires_at: datetime | None = None
    scopes: list[str] = Field(default_factory=list)
    external_account_id: str
    account_email: str


class NormalizedMessage(BaseModel):
    """Provider-agnostic normalized email message (no raw attachments)."""

    provider_message_id: str
    thread_id: str = ""
    sender_email: str = ""
    sender_name: str = ""
    sender_domain: str = ""
    subject: str = ""
    snippet: str = ""
    raw_html: str = ""
    body_text: str = ""
    received_at: datetime
    source_web_url: str = ""


class IncrementalSyncBatch(BaseModel):
    """Result of one bounded incremental or initial sync call."""

    messages: list[NormalizedMessage] = Field(default_factory=list)
    next_cursor_type: str  # history_id | delta_link
    next_cursor_value: str = ""


class IntegrationProvider(Protocol):
    """Common provider interface for Gmail and Outlook adapters."""

    provider_name: ProviderName

    def build_auth_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str: ...

    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> OAuthTokens: ...

    def refresh_access_token(self, *, refresh_token: str) -> OAuthTokens: ...

    def revoke_token(self, *, token: str) -> None: ...

    def sync_messages(
        self,
        *,
        access_token: str,
        cursor_value: str | None,
        lookback_days: int = 30,
        max_messages: int = 50,
    ) -> IncrementalSyncBatch: ...

