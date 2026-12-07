"""Microsoft Graph v1.0 Calendar adapter with transactionId & delta/calendarView polling."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

import httpx

from hirest_integrations.contracts import (
    CursorExpiredError,
    IntegrationAuthError,
    ProviderRateLimitError,
)

MICROSOFT_CALENDAR_READ_SCOPE = "Calendars.Read"
MICROSOFT_CALENDAR_WRITE_SCOPE = "Calendars.ReadWrite"


def _validate_graph_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != "graph.microsoft.com":
        raise IntegrationAuthError(f"Rejected untrusted Graph calendar URL: {url}")
    return url


class MicrosoftCalendarAdapter:
    """Microsoft Graph v1.0 calendar adapter."""

    def upsert_event(
        self,
        *,
        access_token: str,
        calendar_id: str = "primary",
        client_event_id: str,
        title: str,
        starts_at: datetime,
        ends_at: datetime,
        timezone_name: str = "UTC",
        location: str = "",
        description: str = "",
        external_event_id: str | None = None,
        etag: str = "",
    ) -> dict[str, str]:
        base = (
            "https://graph.microsoft.com/v1.0/me/events"
            if calendar_id == "primary"
            else f"https://graph.microsoft.com/v1.0/me/calendars/{calendar_id}/events"
        )
        body: dict[str, Any] = {
            "subject": title,
            "body": {"contentType": "text", "content": description},
            "start": {"dateTime": starts_at.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": timezone_name},
            "end": {"dateTime": ends_at.strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": timezone_name},
            "location": {"displayName": location} if location else None,
            "transactionId": f"hirist-{client_event_id}",
        }
        body = {k: v for k, v in body.items() if v is not None}

        with httpx.Client(timeout=15.0) as client:
            headers = {"Authorization": f"Bearer {access_token}"}
            if external_event_id:
                resp = client.patch(f"{base}/{external_event_id}", json=body, headers=headers)
            else:
                resp = client.post(base, json=body, headers=headers)
            if resp.status_code in (401, 403):
                raise IntegrationAuthError("Microsoft Calendar access unauthorized.")
            if resp.status_code == 429:
                raise ProviderRateLimitError("Microsoft Calendar rate limited.")
            resp.raise_for_status()
            data = resp.json()
            return {"external_event_id": str(data["id"]), "etag": str(data.get("changeKey") or "")}

    def sync_calendar_view(
        self,
        *,
        access_token: str,
        start_iso: str,
        end_iso: str,
        delta_link: str | None = None,
    ) -> tuple[list[dict[str, Any]], str]:
        url = (
            _validate_graph_url(delta_link)
            if delta_link
            else f"https://graph.microsoft.com/v1.0/me/calendarView/delta?startDateTime={start_iso}&endDateTime={end_iso}"
        )
        items: list[dict[str, Any]] = []
        next_delta = ""
        with httpx.Client(timeout=20.0) as client:
            while url:
                resp = client.get(url, headers={"Authorization": f"Bearer {access_token}"})
                if resp.status_code == 410:
                    raise CursorExpiredError("Microsoft Calendar deltaLink expired.")
                if resp.status_code in (401, 403):
                    raise IntegrationAuthError("Microsoft Calendar sync unauthorized.")
                resp.raise_for_status()
                payload = resp.json()
                items.extend(payload.get("value") or [])
                nxt = payload.get("@odata.nextLink")
                next_delta = str(payload.get("@odata.deltaLink") or next_delta)
                url = _validate_graph_url(nxt) if nxt else ""
        return items, next_delta
