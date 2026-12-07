"""Pydantic schemas for Interviews and Assessments (TASK-09B)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class InterviewView(BaseModel):
    id: UUID
    tracking_id: UUID
    company_name: str
    job_title: str
    round_number: int
    interview_type: str
    title: str
    starts_at: datetime
    ends_at: datetime
    original_timezone: str
    status: str
    meeting_platform: str
    meeting_url: str
    location: str
    interviewer_info: str
    prep_notes: str
    needs_confirmation: bool


class InterviewCreateRequest(BaseModel):
    tracking_id: UUID
    round_number: int = Field(default=1, ge=1, le=20)
    interview_type: str = "technical"
    title: str = Field(min_length=1, max_length=255)
    starts_at: datetime
    ends_at: datetime
    original_timezone: str = "UTC"
    meeting_platform: str = ""
    meeting_url: str = ""
    location: str = ""
    interviewer_info: str = ""
    prep_notes: str = ""


class InterviewPatchRequest(BaseModel):
    title: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    original_timezone: str | None = None
    status: str | None = None
    meeting_url: str | None = None
    location: str | None = None
    prep_notes: str | None = None
    needs_confirmation: bool | None = None


class AssessmentView(BaseModel):
    id: UUID
    tracking_id: UUID
    company_name: str
    job_title: str
    assessment_type: str
    title: str
    assigned_at: datetime
    deadline_at: datetime | None = None
    original_timezone: str
    assessment_url: str
    instructions: str
    notes: str
    status: str


class AssessmentCreateRequest(BaseModel):
    tracking_id: UUID
    assessment_type: str = "coding"
    title: str = Field(min_length=1, max_length=255)
    deadline_at: datetime | None = None
    original_timezone: str = "UTC"
    assessment_url: str = ""
    instructions: str = ""
    notes: str = ""


class AssessmentPatchRequest(BaseModel):
    title: str | None = None
    deadline_at: datetime | None = None
    status: str | None = None
    notes: str | None = None
