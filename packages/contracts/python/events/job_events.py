"""Job domain events published by the job discovery and matching services."""

from __future__ import annotations

from pydantic import Field

from . import DomainEvent
from ..models.job import JobListing


class JobDiscovered(DomainEvent):
    """
    Fired when the browser-automation or scraper service finds a new job listing.
    Downstream: workers/job_processor picks this up to deduplicate, enrich, and store.
    """

    event_type: str = "job.discovered"
    aggregate_type: str = "job"

    listing: JobListing = Field(..., description="The raw listing as discovered")
    source_query: str | None = Field(None, description="Search query that surfaced this listing")
    source_platform: str = Field(..., description="Platform name, e.g. 'linkedin', 'indeed'")


class JobMatched(DomainEvent):
    """
    Fired when a job listing is matched against a candidate profile with a sufficient score.
    Downstream: api notifies the user; workers may queue an application.
    """

    event_type: str = "job.matched"
    aggregate_type: str = "job"

    job_id: str = Field(..., description="Reference to JobListing.id")
    user_id: str = Field(..., description="Candidate who was matched")
    match_score: float = Field(..., ge=0.0, le=1.0, description="Semantic similarity / match score")
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    reasoning: str | None = Field(None, description="LLM-generated explanation of the match")


class JobExpired(DomainEvent):
    """Fired when a previously active job listing is detected as closed/removed."""

    event_type: str = "job.expired"
    aggregate_type: str = "job"

    job_id: str
    detected_via: str = Field("scraper", description="How expiry was detected")
