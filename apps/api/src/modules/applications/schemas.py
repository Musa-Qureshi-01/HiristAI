"""Pydantic v2 contracts for Application Preparation & Automation."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    resume_id: UUID | None = None
    resume_version_id: UUID | None = None
    cover_letter_id: UUID | None = None
    destination_url: str | None = Field(default=None, max_length=1024)


class ApplicationQuestionView(BaseModel):
    id: UUID
    field_key: str
    label: str
    field_type: str
    required: bool
    options: list[str]
    sensitive_category: str | None
    proposed_answer: str
    confirmed_answer: str | None
    answer_source: str
    evidence_refs: list[str]
    confidence: float
    requires_confirmation: bool
    is_confirmed: bool


class ApplicationDocumentView(BaseModel):
    document_type: str
    resume_version_id: UUID | None
    artifact_id: UUID | None
    sha256_digest: str


class ApplicationApprovalView(BaseModel):
    id: UUID
    approval_hash: str
    declarations_accepted: bool
    approved_at: datetime
    expires_at: datetime
    revoked_at: datetime | None


class ApplicationRunView(BaseModel):
    id: UUID
    run_type: str
    status: str
    blocker_code: str | None
    error_message: str | None
    duration_ms: float | None
    started_at: datetime
    completed_at: datetime | None


class ApplicationEventView(BaseModel):
    id: UUID
    from_status: str | None
    to_status: str
    actor: str
    detail: str
    created_at: datetime


class ApplicationView(BaseModel):
    id: UUID
    job_id: UUID
    job_title: str
    company_name: str
    destination_url: str
    ats_platform: str
    status: str
    version_lock: int
    form_schema_hash: str
    field_values: dict[str, Any]
    questions: list[ApplicationQuestionView]
    documents: list[ApplicationDocumentView]
    active_approval: ApplicationApprovalView | None = None
    confirmation_url: str | None = None
    confirmation_text: str | None = None
    created_at: datetime
    updated_at: datetime


class ApplicationListItem(BaseModel):
    id: UUID
    job_id: UUID
    job_title: str
    company_name: str
    ats_platform: str
    status: str
    destination_url: str
    updated_at: datetime


class AnswerPatchItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: UUID
    confirmed_answer: str = Field(max_length=5000)
    save_to_bank: bool = False
    canonical_key: str | None = Field(default=None, max_length=128)


class AnswersPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answers: list[AnswerPatchItem] = Field(min_length=1)


class ApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    declarations_accepted: bool = True


class SubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dry_run: bool = False


class AnswerBankItemView(BaseModel):
    id: UUID
    canonical_key: str
    question_pattern: str
    answer_text: str
    consent_reusable: bool
    updated_at: datetime


class AnswerBankPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical_key: str = Field(min_length=1, max_length=128)
    question_pattern: str = Field(min_length=1, max_length=512)
    answer_text: str = Field(min_length=1, max_length=5000)
    consent_reusable: bool = True
