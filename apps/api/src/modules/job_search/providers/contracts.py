"""Provider contracts and normalized DTOs for Job Discovery & Intelligence."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field


class RawJobPosting(BaseModel):
    """Raw job record returned by a discovery provider before normalization."""

    external_id: str
    title: str
    company_name: str
    source_url: str
    apply_url: str | None = None
    location_raw: str | None = None
    description_html_or_text: str = ""
    remote_hint: str | None = None
    employment_type_hint: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    posted_at: datetime | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class ProviderFetchResult(BaseModel):
    """Result envelope returned by a JobProvider fetch."""

    provider_type: str
    jobs: list[RawJobPosting] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    completeness: Literal["complete", "partial", "failed"] = "partial"
    observed_ids: set[str] | None = None
    pages_read: int = 0
    expected_count: int | None = None
    strategy: str | None = None
    quarantine_reason: str | None = None
    board_outcome: Literal["success", "empty", "partial", "blocked", "failed", "malformed"] | None = None
    recovery_document: tuple[str, str] | None = Field(default=None, exclude=True, repr=False)
    recovery_outcome: dict[str, Any] | None = None
    diagnostics: dict[str, Any] = Field(default_factory=dict)


class JobProvider(Protocol):
    """Port implemented by all job discovery adapters."""

    provider_type: str

    def fetch_jobs(
        self,
        board_token_or_url: str,
        *,
        config: dict[str, Any] | None = None,
    ) -> ProviderFetchResult:
        """Fetch active postings from the configured source."""
        ...
