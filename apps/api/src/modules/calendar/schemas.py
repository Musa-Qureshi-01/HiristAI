"""Pydantic schemas for Career Calendar & External Sync (TASK-09B)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class CareerEventView(BaseModel):
    id: UUID
    tracking_id: UUID | None = None
    interview_id: UUID | None = None
    assessment_id: UUID | None = None
    event_type: str
    title: str
    description: str
    starts_at: datetime
    ends_at: datetime
    all_day: bool
    original_timezone: str
    location: str
    meeting_url: str
    status: str
    version: int
    sync_policy: str
    external_sync_status: str | None = None


class CareerEventCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    event_type: str = "custom"
    starts_at: datetime
    ends_at: datetime
    all_day: bool = False
    original_timezone: str = "UTC"
    description: str = ""
    location: str = ""
    meeting_url: str = ""
    tracking_id: UUID | None = None
    sync_policy: str = "manual"


class CareerEventPatchRequest(BaseModel):
    title: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    all_day: bool | None = None
    original_timezone: str | None = None
    description: str | None = None
    location: str | None = None
    meeting_url: str | None = None
    sync_policy: str | None = None


class CalendarSyncRequest(BaseModel):
    connection_id: UUID
    calendar_id: str = "primary"
    approved: bool = True
