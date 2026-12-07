"""Pydantic schemas for Application Tracker (TASK-09B)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class TrackingListItem(BaseModel):
    id: UUID
    application_id: UUID | None = None
    job_id: UUID | None = None
    provenance: str
    company_name: str
    job_title: str
    location: str
    source_url: str
    source_name: str
    outcome_stage: str
    applied_at: datetime
    last_activity_at: datetime
    resume_version_id: UUID | None = None
    cover_letter_id: UUID | None = None
    version_lock: int
    is_uncertain_submission: bool
    upcoming_interview_count: int = 0
    pending_assessment_count: int = 0
    needs_attention: bool = False


class TrackingListResponse(BaseModel):
    items: list[TrackingListItem]
    total: int


class ExternalApplicationCreate(BaseModel):
    company_name: str = Field(min_length=1, max_length=255)
    job_title: str = Field(min_length=1, max_length=255)
    source_url: str = ""
    source_name: str = "External"
    location: str = ""
    outcome_stage: str = "APPLIED"
    applied_at: datetime | None = None
    notes: str = ""
    job_id: UUID | None = None
    resume_version_id: UUID | None = None
    cover_letter_id: UUID | None = None
    allow_duplicate: bool = False


class TrackingPatchRequest(BaseModel):
    company_name: str | None = None
    job_title: str | None = None
    location: str | None = None
    source_url: str | None = None
    confirm_external_completion: bool = False


class StageTransitionRequest(BaseModel):
    to_stage: str
    expected_version: int | None = None
    detail: str = ""


class NoteCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class NoteView(BaseModel):
    id: UUID
    content: str
    created_at: datetime
    updated_at: datetime


class TimelineEntryView(BaseModel):
    id: str
    event_type: str
    actor_type: str
    title: str
    detail: str
    created_at: datetime


class TrackingDetailView(TrackingListItem):
    notes: list[NoteView] = Field(default_factory=list)
    timeline: list[TimelineEntryView] = Field(default_factory=list)
    interviews: list[dict] = Field(default_factory=list)
    assessments: list[dict] = Field(default_factory=list)
    responses: list[dict] = Field(default_factory=list)
