"""Pydantic schemas for Job Alert Intelligence (TASK-09C)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class JobAlertFilters(BaseModel):
    target_titles: list[str] = Field(default_factory=list)
    included_keywords: list[str] = Field(default_factory=list)
    excluded_keywords: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    preferred_companies: list[str] = Field(default_factory=list)
    excluded_companies: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    remote_types: list[str] = Field(default_factory=list)
    employment_types: list[str] = Field(default_factory=list)
    seniorities: list[str] = Field(default_factory=list)
    salary_min: int | None = None
    salary_currency: str = "USD"


class JobAlertCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    mode: str = "intelligent"  # search | intelligent
    frequency: str = "immediate"  # immediate | daily | weekly | paused
    filters: JobAlertFilters = Field(default_factory=JobAlertFilters)
    min_match_score: float = Field(default=0.0, ge=0.0, le=100.0)
    include_unknown_compensation: bool = True
    max_posting_age_days: int | None = Field(default=None, ge=1, le=180)


class JobAlertPatchRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    mode: str | None = None
    frequency: str | None = None
    filters: JobAlertFilters | None = None
    min_match_score: float | None = Field(default=None, ge=0.0, le=100.0)
    include_unknown_compensation: bool | None = None
    max_posting_age_days: int | None = None


class JobAlertPreviewRequest(BaseModel):
    mode: str = "intelligent"
    filters: JobAlertFilters = Field(default_factory=JobAlertFilters)
    min_match_score: float = Field(default=0.0, ge=0.0, le=100.0)
    include_unknown_compensation: bool = True
    max_posting_age_days: int | None = None


class JobAlertMatchView(BaseModel):
    job_id: UUID
    title: str
    company_name: str
    location_raw: str | None = None
    remote_type: str
    posted_at: datetime | None = None
    first_seen_at: datetime
    match_score: float | None = None
    reasons: list[str] = Field(default_factory=list)
    compensation_unknown: bool = False
    posting_age_unknown: bool = False
    notified_at: datetime | None = None


class JobAlertPreviewResponse(BaseModel):
    total_matched: int
    items: list[JobAlertMatchView]


class JobAlertRuleView(BaseModel):
    id: UUID
    name: str
    mode: str
    frequency: str
    filters: JobAlertFilters
    min_match_score: float
    include_unknown_compensation: bool
    max_posting_age_days: int | None = None
    is_active: bool
    match_count: int = 0
    last_evaluated_at: datetime | None = None
    last_notified_at: datetime | None = None
    created_at: datetime
