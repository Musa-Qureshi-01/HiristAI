"""Official Google Gmail OAuth2 PKCE + historyId incremental sync adapter."""

from __future__ import annotations

import base64
import email.utils
import os
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .contracts import (
    CursorExpiredError,
    IncrementalSyncBatch,
    IntegrationAuthError,
    NormalizedMessage,
    OAuthTokens,
    ProviderName,
    ProviderRateLimitError,
)

GOOGLE_GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/userinfo.email",
]


def _decode_b64url(data: str) -> str:
    if not data:
        return ""
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")


def _extract_bodies(payload: dict) -> tuple[str, str]:
    """Extract (body_text, raw_html) from a Gmail MIME payload without downloading attachments."""
    text_parts: list[str] = []
    html_parts: list[str] = []

    def _walk(node: dict) -> None:
        mime = (node.get("mimeType") or "").lower()
        body = node.get("body") or {}
        if body.get("data") and not node.get("filename"):
            decoded = _decode_b64url(body["data"])
            if mime == "text/plain":
                text_parts.append(decoded)
            elif mime == "text/html":
                html_parts.append(decoded)
        for child in node.get("parts") or []:
            _walk(child)

    _walk(payload)
    return "\n".join(text_parts).strip(), "\n".join(html_parts).strip()


class GoogleGmailAdapter:
    """Official Google API client adapter for Gmail incremental synchronization."""

    provider_name: ProviderName = "google_gmail"

    def __init__(
        self,
        *,
        client_id: str | None = None,
        client_secret: str | None = None,
        scopes: list[str] | None = None,
        provider_name: ProviderName = "google_gmail",
    ) -> None:
        self.client_id = client_id or os.getenv("GOOGLE_CLIENT_ID", "")
        self.client_secret = client_secret or os.getenv("GOOGLE_CLIENT_SECRET", "")
        self.scopes = scopes or GOOGLE_GMAIL_SCOPES
        self.provider_name = provider_name

    def _require_configured(self) -> None:
        if not self.client_id or not self.client_secret:
            raise IntegrationAuthError("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are not configured.")

    def build_auth_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        self._require_configured()
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(self.scopes),
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"

    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> OAuthTokens:
        self._require_configured()
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                    "code_verifier": code_verifier,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            if resp.status_code >= 400:
                raise IntegrationAuthError(f"Google token exchange failed ({resp.status_code}).")
            tok = resp.json()
            access = tok["access_token"]
            prof = client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {access}"},
            )
            if prof.status_code >= 400:
                raise IntegrationAuthError("Failed to identify Google account.")
            info = prof.json()

        expires_in = int(tok.get("expires_in", 3600))
        return OAuthTokens(
            access_token=access,
            refresh_token=tok.get("refresh_token"),
            expires_at=datetime.now(UTC) + timedelta(seconds=expires_in),
            scopes=str(tok.get("scope", "")).split(),
            external_account_id=str(info.get("id") or info.get("email") or ""),
            account_email=str(info.get("email") or ""),
        )

    def refresh_access_token(self, *, refresh_token: str) -> OAuthTokens:
        self._require_configured()
        creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=self.client_id,
            client_secret=self.client_secret,
            scopes=GOOGLE_GMAIL_SCOPES,
        )
        try:
            creds.refresh(GoogleRequest())
        except Exception as exc:
            raise IntegrationAuthError(f"Google token refresh failed: {type(exc).__name__}") from exc
        return OAuthTokens(
            access_token=creds.token,
            refresh_token=creds.refresh_token or refresh_token,
            expires_at=creds.expiry.replace(tzinfo=UTC) if creds.expiry else datetime.now(UTC) + timedelta(hours=1),
            scopes=list(creds.scopes or GOOGLE_GMAIL_SCOPES),
            external_account_id="",
            account_email="",
        )

    def revoke_token(self, *, token: str) -> None:
        if not token:
            return
        try:
            with httpx.Client(timeout=10.0) as client:
                client.post("https://oauth2.googleapis.com/revoke", params={"token": token})
        except httpx.HTTPError:
            return

    def sync_messages(
        self,
        *,
        access_token: str,
        cursor_value: str | None,
        lookback_days: int = 30,
        max_messages: int = 50,
    ) -> IncrementalSyncBatch:
        creds = Credentials(token=access_token)
        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        try:
            profile = service.users().getProfile(userId="me").execute()
            latest_history_id = str(profile.get("historyId") or "")
            msg_ids: list[str] = []

            if cursor_value:
                try:
                    hist = service.users().history().list(
                        userId="me",
                        startHistoryId=cursor_value,
                        historyTypes=["messageAdded"],
                        maxResults=max_messages,
                    ).execute()
                    for rec in hist.get("history") or []:
                        for added in rec.get("messagesAdded") or []:
                            mid = (added.get("message") or {}).get("id")
                            if mid:
                                msg_ids.append(mid)
                    latest_history_id = str(hist.get("historyId") or latest_history_id)
                except HttpError as exc:
                    if exc.resp.status == 404:
                        raise CursorExpiredError("Gmail historyId expired; bounded resync required.") from exc
                    raise
            else:
                listed = service.users().messages().list(
                    userId="me",
                    q=f"newer_than:{max(1, lookback_days)}d",
                    maxResults=max_messages,
                ).execute()
                msg_ids = [m["id"] for m in (listed.get("messages") or []) if m.get("id")]

            normalized: list[NormalizedMessage] = []
            for mid in dict.fromkeys(msg_ids):
                raw_msg = service.users().messages().get(userId="me", id=mid, format="full").execute()
                headers = {
                    (h.get("name") or "").lower(): h.get("value") or ""
                    for h in ((raw_msg.get("payload") or {}).get("headers") or [])
                }
                sender_name, sender_email = email.utils.parseaddr(headers.get("from", ""))
                domain = sender_email.split("@")[-1].lower() if "@" in sender_email else ""
                body_text, raw_html = _extract_bodies(raw_msg.get("payload") or {})
                internal_ms = int(raw_msg.get("internalDate") or 0)
                recv_at = (
                    datetime.fromtimestamp(internal_ms / 1000.0, tz=UTC)
                    if internal_ms
                    else datetime.now(UTC)
                )
                normalized.append(
                    NormalizedMessage(
                        provider_message_id=mid,
                        thread_id=str(raw_msg.get("threadId") or ""),
                        sender_email=sender_email,
                        sender_name=sender_name,
                        sender_domain=domain,
                        subject=headers.get("subject", "")[:500],
                        snippet=str(raw_msg.get("snippet") or "")[:500],
                        raw_html=raw_html,
                        body_text=body_text,
                        received_at=recv_at,
                        source_web_url=f"https://mail.google.com/mail/u/0/#inbox/{mid}",
                    )
                )

            return IncrementalSyncBatch(
                messages=normalized,
                next_cursor_type="history_id",
                next_cursor_value=latest_history_id,
            )
        except HttpError as exc:
            if exc.resp.status in (401, 403):
                raise IntegrationAuthError("Gmail access unauthorized or revoked.") from exc
            if exc.resp.status == 429:
                raise ProviderRateLimitError("Gmail API rate limit reached.") from exc
            raise

