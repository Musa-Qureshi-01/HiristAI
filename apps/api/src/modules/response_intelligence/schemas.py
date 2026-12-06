"""Schemas for Email Intelligence & Response Intelligence APIs (TASK-09A)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class RecruitmentMessageSummary(BaseModel):
    id: UUID
    connection_id: UUID
    provider: str
    sender_email: str
    sender_name: str
    sender_domain: str
    subject: str
    snippet: str
    source_web_url: str
    received_at: datetime
    category: str | None = None
    confidence: float | None = None
    needs_review: bool = False
    linked_application_id: UUID | None = None


class RecruitmentMessageDetail(RecruitmentMessageSummary):
    sanitized_html: str
    body_text: str
    extracted_links: list[str] = Field(default_factory=list)
    employer_name: str = ""
    job_title: str = ""
    requisition_id: str = ""
    confirmation_id: str = ""
    meeting_url: str = ""
    requested_action: str = ""
    evidence_refs: list[str] = Field(default_factory=list)


class MessageListResponse(BaseModel):
    items: list[RecruitmentMessageSummary]
    next_cursor: str | None = None


class ResponseClassificationView(BaseModel):
    id: UUID
    message_id: UUID
    subject: str
    sender_email: str
    received_at: datetime
    category: str
    classification_source: str
    classifier_version: str
    employer_name: str
    job_title: str
    requisition_id: str
    confirmation_id: str
    deadline_at: datetime | None = None
    interview_at: datetime | None = None
    interview_timezone: str
    meeting_url: str
    requested_action: str
    evidence_refs: list[str]
    confidence: float
    needs_review: bool
    reviewed_at: datetime | None = None
    linked_application_id: UUID | None = None
    linked_application_title: str | None = None


class ResponseListResponse(BaseModel):
    items: list[ResponseClassificationView]
    next_cursor: str | None = None


class LinkApplicationRequest(BaseModel):
    application_id: UUID
    notes: str = ""


class CorrectClassificationRequest(BaseModel):
    category: str | None = None
    employer_name: str | None = None
    job_title: str | None = None
    requested_action: str | None = None
    mark_reviewed: bool = True

