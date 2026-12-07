"""Pydantic schemas for Follow-up Intelligence (TASK-09C)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class FollowupDraftView(BaseModel):
    id: UUID
    subject: str
    body_text: str
    grounding_facts: dict = Field(default_factory=dict)
    model_used: str
    cost_usd: float | None = None
    edited_by_user: bool
    copied_at: datetime | None = None
    updated_at: datetime


class FollowupItemView(BaseModel):
    id: UUID
    tracking_id: UUID
    company_name: str
    job_title: str
    applied_at: datetime
    outcome_stage: str
    status: str
    due_at: datetime
    snoozed_until: datetime | None = None
    reason: str
    has_draft: bool = False
    latest_draft: FollowupDraftView | None = None
    mailbox_sync_stale: bool = False
    sync_notice: str = ""


class FollowupSnoozeRequest(BaseModel):
    days: int = Field(default=3, ge=1, le=30)


class FollowupDraftGenerateRequest(BaseModel):
    tone: str = "professional"
    extra_context: str = Field(default="", max_length=500)


class FollowupDraftPatchRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=255)
    body_text: str = Field(min_length=1, max_length=4000)
