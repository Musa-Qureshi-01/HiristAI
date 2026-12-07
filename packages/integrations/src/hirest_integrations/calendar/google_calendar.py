"""Google Calendar adapter using calendar.app.created and syncToken incremental sync."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from hirest_integrations.contracts import (
    CursorExpiredError,
    IntegrationAuthError,
    ProviderRateLimitError,
)

GOOGLE_CALENDAR_APP_SCOPE = "https://www.googleapis.com/auth/calendar.app.created"
GOOGLE_CALENDAR_READ_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"


class GoogleCalendarAdapter:
    """Google Calendar v3 adapter for managed HiristAI career calendars."""

    def ensure_managed_calendar(self, *, access_token: str, summary: str = "HiristAI Career Calendar") -> str:
        creds = Credentials(token=access_token)
        svc = build("calendar", "v3", credentials=creds, cache_discovery=False)
        try:
            items = (svc.calendarList().list().execute()).get("items") or []
            for item in items:
                if item.get("summary") == summary:
                    return str(item["id"])
            created = svc.calendars().insert(body={"summary": summary}).execute()
            return str(created["id"])
        except HttpError as exc:
            if exc.resp.status in (401, 403):
                raise IntegrationAuthError("Google Calendar access unauthorized.") from exc
            raise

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
        creds = Credentials(token=access_token)
        svc = build("calendar", "v3", credentials=creds, cache_discovery=False)
        body: dict[str, Any] = {
            "summary": title,
            "description": description,
            "location": location,
            "start": {"dateTime": starts_at.isoformat(), "timeZone": timezone_name},
            "end": {"dateTime": ends_at.isoformat(), "timeZone": timezone_name},
            "extendedProperties": {"private": {"hirist_event_id": client_event_id}},
        }
        try:
            if external_event_id:
                res = svc.events().patch(calendarId=calendar_id, eventId=external_event_id, body=body).execute()
            else:
                res = svc.events().insert(calendarId=calendar_id, body=body).execute()
            return {"external_event_id": str(res["id"]), "etag": str(res.get("etag") or "")}
        except HttpError as exc:
            if exc.resp.status in (401, 403):
                raise IntegrationAuthError("Google Calendar write unauthorized.") from exc
            if exc.resp.status == 429:
                raise ProviderRateLimitError("Google Calendar rate limited.") from exc
            raise

    def sync_events(
        self,
        *,
        access_token: str,
        calendar_id: str = "primary",
        sync_token: str | None = None,
    ) -> tuple[list[dict[str, Any]], str]:
        creds = Credentials(token=access_token)
        svc = build("calendar", "v3", credentials=creds, cache_discovery=False)
        items: list[dict[str, Any]] = []
        page_token: str | None = None
        next_sync_token = ""
        try:
            while True:
                kwargs: dict[str, Any] = {"calendarId": calendar_id, "singleEvents": True}
                if sync_token:
                    kwargs["syncToken"] = sync_token
                if page_token:
                    kwargs["pageToken"] = page_token
                res = svc.events().list(**kwargs).execute()
                items.extend(res.get("items") or [])
                page_token = res.get("nextPageToken")
                if not page_token:
                    next_sync_token = str(res.get("nextSyncToken") or "")
                    break
            return items, next_sync_token
        except HttpError as exc:
            if exc.resp.status == 410:
                raise CursorExpiredError("Google Calendar syncToken expired.") from exc
            if exc.resp.status in (401, 403):
                raise IntegrationAuthError("Google Calendar sync unauthorized.") from exc
            raise
