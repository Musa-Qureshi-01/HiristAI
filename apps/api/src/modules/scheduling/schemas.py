"""Pydantic schemas for Durable Reminders & Scheduling (TASK-09C)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ReminderView(BaseModel):
    id: UUID
    schedule_type: str
    entity_type: str
    entity_id: str
    entity_version: int
    title: str
    due_at: datetime
    status: str
    created_at: datetime


class ReminderCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    due_at: datetime
    entity_type: str = "custom"
    entity_id: str = ""
    action_url: str = "/calendar"


class ReminderPatchRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    due_at: datetime | None = None
    status: str | None = None
