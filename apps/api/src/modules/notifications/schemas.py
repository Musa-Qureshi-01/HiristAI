"""Pydantic schemas for Notification Engine & Preferences (TASK-09C)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class NotificationView(BaseModel):
    id: UUID
    category: str
    priority: str
    title: str
    message: str
    entity_type: str
    entity_id: str
    action_url: str
    event_source: str
    read_at: datetime | None = None
    archived_at: datetime | None = None
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationView]
    unread_count: int
    total: int


class UnreadCountResponse(BaseModel):
    unread_count: int


class NotificationPreferenceView(BaseModel):
    timezone: str
    quiet_hours_enabled: bool
    quiet_start_local: str
    quiet_end_local: str
    quiet_hours_policy: str
    email_enabled: bool
    email_provider_configured: bool
    digest_frequency: str
    category_settings: dict[str, dict[str, bool]] = Field(default_factory=dict)
    reminder_intervals: list[int] = Field(default_factory=lambda: [1440, 120])
    default_followup_days: int


class NotificationPreferencePatch(BaseModel):
    timezone: str | None = None
    quiet_hours_enabled: bool | None = None
    quiet_start_local: str | None = None
    quiet_end_local: str | None = None
    quiet_hours_policy: str | None = None
    email_enabled: bool | None = None
    digest_frequency: str | None = None
    category_settings: dict[str, dict[str, bool]] | None = None
    reminder_intervals: list[int] | None = None
    default_followup_days: int | None = Field(default=None, ge=1, le=60)
