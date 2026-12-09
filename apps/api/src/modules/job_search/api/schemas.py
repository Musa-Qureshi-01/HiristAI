"""Pydantic schemas for Job Discovery & Intelligence API."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class JobSourceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    provider_type: str = Field(pattern="^(greenhouse|lever|ashby|jobspy)$")
    board_token_or_url: str = Field(min_length=1, max_length=1024)
    region: str = Field(default="global", max_length=64)
    rate_limit_rpm: int = Field(default=30, ge=1, le=300)
    enabled: bool = True
    config: dict[str, Any] | None = None


class JobSourceView(BaseModel):
    id: UUID
    name: str
    provider_type: str
    board_token_or_url: str
    region: str
    enabled: bool
    rate_limit_rpm: int
    health_status: str
    consecutive_failures: int
    last_success_at: datetime | None
    last_error: str | None


class DiscoveryRunView(BaseModel):
    id: UUID
    source_id: UUID
    status: str
    started_at: datetime
    finished_at: datetime | None
    jobs_fetched: int
    jobs_created: int
    jobs_updated: int
    jobs_deduped: int
    duration_ms: float | None
    error_message: str | None
    extraction_evidence: dict | None = None


class JobSummaryView(BaseModel):
    excerpt: str = ""
    match_score: float | None = None
    id: UUID
    title: str
    company_name: str
    canonical_url: str
    location_raw: str | None
    country: str | None
    region: str
    remote_type: str
    employment_type: str
    seniority: str
    salary_min: int | None
    salary_max: int | None
    salary_currency: str | None
    skills: list[str]
    status: str
    verification_status: str
    ghost_risk_score: float
    posted_at: datetime | None
    first_seen_at: datetime
    last_seen_at: datetime


class JobSourceProvenance(BaseModel):
    source_id: UUID
    external_id: str
    source_url: str
    first_seen_at: datetime
    last_seen_at: datetime


class JobDetailView(JobSummaryView):
    apply_url: str | None
    description_text: str
    experience_min_years: float | None
    qualifications: list[str]
    ghost_risk_signals: list[dict[str, Any]]
    last_verified_at: datetime | None
    intelligence: dict[str, Any] | None
    provenance: list[JobSourceProvenance]


class JobSearchResponse(BaseModel):
    items: list[JobSummaryView]
    total: int
    page: int
    page_size: int
