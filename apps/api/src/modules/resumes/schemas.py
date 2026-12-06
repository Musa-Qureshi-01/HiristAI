"""Pydantic v2 contracts for Resume Studio, Tailoring, ATS Assessment, Cover Letters, and Exports."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ResumeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=255)
    is_master: bool = False
    template_id: str = Field(default="onyx", max_length=64)
    locked_sections: list[str] = Field(default_factory=list)
    content_json: dict[str, Any] | None = None


class ResumeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=255)
    template_id: str | None = Field(default=None, max_length=64)
    locked_sections: list[str] | None = None
    content_json: dict[str, Any] | None = None
    expected_version_lock: int = Field(ge=1)


class ResumeVersionView(BaseModel):
    id: UUID
    resume_id: UUID
    version_number: int
    parent_version_id: UUID | None
    candidate_context_version_id: UUID | None
    target_job_id: UUID | None
    job_content_hash: str | None
    template_id: str
    template_version: str
    content_json: dict[str, Any]
    is_approved: bool
    created_at: datetime


class ResumeView(BaseModel):
    id: UUID
    title: str
    is_master: bool
    locked_sections: list[str]
    template_id: str
    current_version_id: UUID | None
    version_lock: int
    current_version: ResumeVersionView | None = None
    updated_at: datetime


class ResumeListItem(BaseModel):
    id: UUID
    title: str
    is_master: bool
    template_id: str
    version_lock: int
    current_version_id: UUID | None
    updated_at: datetime


class ResumeTemplateView(BaseModel):
    id: str
    name: str
    category: str
    ats_safe: bool
    version: str


class TailorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: UUID


class SuggestionView(BaseModel):
    id: UUID
    section_key: str
    item_id: str | None
    field_path: str
    before_text: str
    after_text: str
    rationale: str
    evidence_refs: list[str]
    status: str
    edited_text: str | None


class SuggestionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(pattern="^(accepted|rejected|edited)$")
    edited_text: str | None = Field(default=None, max_length=5000)


class TailoringRunView(BaseModel):
    id: UUID
    resume_id: UUID
    master_resume_version_id: UUID
    target_job_id: UUID
    status: str
    prompt_version: str
    policy_version: str
    model_used: str | None
    error_message: str | None
    suggestions: list[SuggestionView] = Field(default_factory=list)
    created_at: datetime
    completed_at: datetime | None


class AssessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: UUID | None = None
    version_id: UUID | None = None


class AssessmentView(BaseModel):
    id: UUID
    resume_version_id: UUID
    target_job_id: UUID | None
    policy_version: str
    keyword_coverage: float | None
    skills_coverage: float | None
    title_match: float | None
    section_completeness: float | None
    date_consistency: float | None
    overall_alignment: float
    parseability_score: float | None
    readability_issues: list[str]
    matched_keywords: list[str]
    missing_keywords: list[str]
    created_at: datetime


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: str = Field(pattern="^(pdf|docx)$")
    version_id: UUID | None = None


class DocumentArtifactView(BaseModel):
    id: UUID
    document_type: str
    version_id: UUID
    format: str
    sha256_digest: str
    size_bytes: int
    docling_verified: bool
    docling_text_ratio: float | None
    created_at: datetime


class CoverLetterCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=255)
    job_id: UUID | None = None
    resume_id: UUID | None = None
    tone: str = Field(default="professional", pattern="^(professional|concise|enthusiastic)$")
    recipient_name: str = Field(default="Hiring Team", max_length=200)
    recipient_company: str = Field(default="", max_length=200)
    use_ai: bool = True


class CoverLetterPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body_text: str = Field(min_length=10, max_length=50000)
    recipient_name: str | None = Field(default=None, max_length=200)
    recipient_company: str | None = Field(default=None, max_length=200)
    approve: bool = False


class CoverLetterView(BaseModel):
    id: UUID
    title: str
    target_job_id: UUID | None
    resume_id: UUID | None
    tone: str
    recipient_name: str
    recipient_company: str
    body_text: str
    evidence_refs: list[str]
    version_number: int
    is_approved: bool
    updated_at: datetime
