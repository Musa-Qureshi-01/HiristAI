"""Microsoft Graph / Outlook OAuth2 PKCE + deltaLink incremental sync adapter."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode, urlsplit

import httpx

from .contracts import (
    CursorExpiredError,
    IncrementalSyncBatch,
    IntegrationAuthError,
    NormalizedMessage,
    OAuthTokens,
    ProviderName,
    ProviderRateLimitError,
)

MICROSOFT_OUTLOOK_SCOPES = ["offline_access", "User.Read", "Mail.Read"]


def _validate_graph_next_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != "graph.microsoft.com":
        raise IntegrationAuthError(f"Rejected untrusted Graph pagination/delta URL: {url}")
    return url


class MicrosoftOutlookAdapter:
    """Microsoft Graph adapter using OAuth2 PKCE and /messages/delta incremental sync."""

    provider_name: ProviderName = "microsoft_outlook"

    def __init__(
        self,
        *,
        client_id: str | None = None,
        client_secret: str | None = None,
        tenant_id: str | None = None,
        scopes: list[str] | None = None,
        provider_name: ProviderName = "microsoft_outlook",
    ) -> None:
        self.client_id = client_id or os.getenv("MICROSOFT_CLIENT_ID", "")
        self.client_secret = client_secret or os.getenv("MICROSOFT_CLIENT_SECRET", "")
        self.tenant_id = tenant_id or os.getenv("MICROSOFT_TENANT_ID", "common")
        self.scopes = scopes or MICROSOFT_OUTLOOK_SCOPES
        self.provider_name = provider_name

    def _require_configured(self) -> None:
        if not self.client_id or not self.client_secret:
            raise IntegrationAuthError("MICROSOFT_CLIENT_ID and MICROSOFT_CLIENT_SECRET are not configured.")

    def build_auth_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        self._require_configured()
        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "response_mode": "query",
            "scope": " ".join(self.scopes),
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/authorize?{urlencode(params)}"

    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> OAuthTokens:
        self._require_configured()
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token",
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                    "code_verifier": code_verifier,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                    "scope": " ".join(MICROSOFT_OUTLOOK_SCOPES),
                },
            )
            if resp.status_code >= 400:
                raise IntegrationAuthError(f"Microsoft token exchange failed ({resp.status_code}).")
            tok = resp.json()
            access = tok["access_token"]
            me = client.get(
                "https://graph.microsoft.com/v1.0/me?$select=id,mail,userPrincipalName",
                headers={"Authorization": f"Bearer {access}"},
            )
            if me.status_code >= 400:
                raise IntegrationAuthError("Failed to identify Microsoft Outlook account.")
            info = me.json()

        expires_in = int(tok.get("expires_in", 3600))
        email_addr = str(info.get("mail") or info.get("userPrincipalName") or "")
        return OAuthTokens(
            access_token=access,
            refresh_token=tok.get("refresh_token"),
            expires_at=datetime.now(UTC) + timedelta(seconds=expires_in),
            scopes=str(tok.get("scope", "")).split(),
            external_account_id=str(info.get("id") or email_addr),
            account_email=email_addr,
        )

    def refresh_access_token(self, *, refresh_token: str) -> OAuthTokens:
        self._require_configured()
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token",
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                    "scope": " ".join(MICROSOFT_OUTLOOK_SCOPES),
                },
            )
            if resp.status_code >= 400:
                raise IntegrationAuthError(f"Microsoft token refresh failed ({resp.status_code}).")
            tok = resp.json()
        expires_in = int(tok.get("expires_in", 3600))
        return OAuthTokens(
            access_token=tok["access_token"],
            refresh_token=tok.get("refresh_token") or refresh_token,
            expires_at=datetime.now(UTC) + timedelta(seconds=expires_in),
            scopes=str(tok.get("scope", "")).split(),
            external_account_id="",
            account_email="",
        )

    def revoke_token(self, *, token: str) -> None:
        # Microsoft Graph revokes sessions via /me/revokeSignInSessions when desired;
        # disconnecting removes encrypted credentials locally.
        return None

    def sync_messages(
        self,
        *,
        access_token: str,
        cursor_value: str | None,
        lookback_days: int = 30,
        max_messages: int = 50,
    ) -> IncrementalSyncBatch:
        if cursor_value:
            url = _validate_graph_next_url(cursor_value)
        else:
            since = (datetime.now(UTC) - timedelta(days=max(1, lookback_days))).strftime("%Y-%m-%dT%H:%M:%SZ")
            url = (
                "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages/delta"
                f"?$select=id,conversationId,subject,bodyPreview,body,from,receivedDateTime,webLink"
                f"&$filter=receivedDateTime ge {since}&$top={min(max_messages, 50)}"
            )

        messages: list[NormalizedMessage] = []
        delta_link = ""

        with httpx.Client(timeout=20.0) as client:
            while url and len(messages) < max_messages:
                resp = client.get(url, headers={"Authorization": f"Bearer {access_token}"})
                if resp.status_code == 410:
                    raise CursorExpiredError("Outlook deltaLink expired; bounded resync required.")
                if resp.status_code in (401, 403):
                    raise IntegrationAuthError("Outlook access unauthorized or revoked.")
                if resp.status_code == 429:
                    retry_s = float(resp.headers.get("Retry-After", "5") or 5)
                    raise ProviderRateLimitError("Microsoft Graph rate limit reached.", retry_after_s=retry_s)
                resp.raise_for_status()
                payload = resp.json()

                for item in payload.get("value") or []:
                    if item.get("@removed"):
                        continue
                    sender = ((item.get("from") or {}).get("emailAddress") or {})
                    addr = str(sender.get("address") or "")
                    domain = addr.split("@")[-1].lower() if "@" in addr else ""
                    body = item.get("body") or {}
                    ctype = (body.get("contentType") or "").lower()
                    content = str(body.get("content") or "")
                    recv_str = str(item.get("receivedDateTime") or "")
                    recv_at = (
                        datetime.fromisoformat(recv_str.replace("Z", "+00:00"))
                        if recv_str
                        else datetime.now(UTC)
                    )
                    messages.append(
                        NormalizedMessage(
                            provider_message_id=str(item["id"]),
                            thread_id=str(item.get("conversationId") or ""),
                            sender_email=addr,
                            sender_name=str(sender.get("name") or ""),
                            sender_domain=domain,
                            subject=str(item.get("subject") or "")[:500],
                            snippet=str(item.get("bodyPreview") or "")[:500],
                            raw_html=content if ctype == "html" else "",
                            body_text=content if ctype != "html" else "",
                            received_at=recv_at,
                            source_web_url=str(item.get("webLink") or ""),
                        )
                    )

                next_link = payload.get("@odata.nextLink")
                delta_link = str(payload.get("@odata.deltaLink") or delta_link)
                url = _validate_graph_next_url(next_link) if next_link else ""

        return IncrementalSyncBatch(
            messages=messages,
            next_cursor_type="delta_link",
            next_cursor_value=delta_link,
        )

