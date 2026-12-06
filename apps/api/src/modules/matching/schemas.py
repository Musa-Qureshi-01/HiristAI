"""Pydantic v2 API contracts for Candidate Intelligence & Personalization."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CandidatePreferencesView(BaseModel):
    target_roles: list[str] = Field(default_factory=list)
    industries: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    preferred_countries: list[str] = Field(default_factory=list)
    expected_salary_min: int | None = None
    expected_salary_max: int | None = None
    salary_currency: str | None = None
    preferred_seniorities: list[str] = Field(default_factory=list)
    preferred_employment_types: list[str] = Field(default_factory=list)
    work_modes: list[str] = Field(default_factory=list)
    open_to_relocation: bool = False
    work_authorization: str | None = None
    requires_sponsorship: bool | None = None
    excluded_companies: list[str] = Field(default_factory=list)


class CandidatePreferencesPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_roles: list[str] | None = None
    industries: list[str] | None = None
    preferred_locations: list[str] | None = None
    preferred_countries: list[str] | None = None
    expected_salary_min: int | None = Field(default=None, ge=0)
    expected_salary_max: int | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, max_length=8)
    preferred_seniorities: list[str] | None = None
    preferred_employment_types: list[str] | None = None
    work_modes: list[str] | None = None
    open_to_relocation: bool | None = None
    work_authorization: str | None = Field(default=None, max_length=64)
    requires_sponsorship: bool | None = None
    excluded_companies: list[str] | None = None


class CandidateEvidenceView(BaseModel):
    id: UUID
    category: str
    title: str
    canonical_key: str
    detail: str | None
    years: float | None
    source_type: str
    evidence_ref: str
    confirmed: bool
    removed: bool


class CandidateEvidencePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=255)
    detail: str | None = None
    years: float | None = Field(default=None, ge=0.0, le=50.0)
    confirmed: bool | None = None
    removed: bool | None = None


class CandidateContextView(BaseModel):
    profile_id: UUID
    context_version: int
    content_hash: str
    preferences: CandidatePreferencesView
    evidence: list[CandidateEvidenceView]
    resume_parse_status: str | None = None
    updated_at: datetime


class RecommendationItemView(BaseModel):
    job_id: UUID
    title: str
    company_name: str
    canonical_url: str
    location_raw: str | None
    region: str
    remote_type: str
    posted_at: datetime | None
    rank_score: float
    eligibility_status: str
    evidence_confidence: float
    bucket: str
    status: str
    stale: bool
    reasons: list[str]
    skills: list[str]
    skill_gaps: list[str]


class RecommendationFeedResponse(BaseModel):
    items: list[RecommendationItemView]
    total: int
    page: int
    page_size: int
    context_version: int | None = None
    stale_count: int = 0


class MatchDetailView(BaseModel):
    job_id: UUID
    title: str
    company_name: str
    canonical_url: str
    location_raw: str | None
    remote_type: str
    description_text: str
    overall_score: float
    deterministic_score: float
    semantic_score: float | None
    eligibility_status: str
    eligibility_reasons: list[str]
    evidence_confidence: float
    dimension_scores: dict[str, Any]
    matched_requirements: list[str]
    skill_gaps: list[str]
    unknown_requirements: list[str]
    ai_summary: str | None
    evidence_refs: list[str]
    evaluation_mode: str


class MatchingRunView(BaseModel):
    id: UUID
    status: str
    candidates_evaluated: int
    recommendations_written: int
    ai_used: bool
    duration_ms: float | None
    error_message: str | None


class FeedbackCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    action: str = Field(pattern="^(save|dismiss|unsave|rate)$")
    rating: int | None = Field(default=None, ge=1, le=5)
    note: str | None = Field(default=None, max_length=500)


class SkillGapItem(BaseModel):
    skill: str
    demand_count: int
