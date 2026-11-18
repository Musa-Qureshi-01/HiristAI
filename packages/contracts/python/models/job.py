"""JobListing shared Pydantic model — used by api, workers, and browser-automation."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl

from ..enums.job import ExperienceLevel, JobType, RemoteType


class JobListing(BaseModel):
    """Canonical representation of a job listing across all HiristAI services."""

    id: str = Field(..., description="Unique job identifier (UUID)")
    title: str = Field(..., description="Job title as posted by the employer")
    company: str = Field(..., description="Employer / company name")
    location: str | None = Field(None, description="City, state or country; None if fully remote")
    description: str = Field(..., description="Full job description text (may contain HTML)")
    url: str = Field(..., description="Canonical URL to the original job posting")

    # Compensation
    salary_min: int | None = Field(None, description="Minimum annual salary in USD cents")
    salary_max: int | None = Field(None, description="Maximum annual salary in USD cents")
    currency: str = Field("USD", description="ISO 4217 currency code for salary figures")

    # Classification
    remote_type: RemoteType = Field(RemoteType.ONSITE, description="Remote work arrangement")
    job_type: JobType = Field(JobType.FULL_TIME, description="Employment type")
    experience_level: ExperienceLevel | None = Field(None, description="Required seniority level")

    # Skills
    skills_required: list[str] = Field(default_factory=list, description="Must-have skills/technologies")
    skills_preferred: list[str] = Field(default_factory=list, description="Nice-to-have skills")

    # Metadata
    source_platform: str | None = Field(None, description="Platform where job was discovered, e.g. 'linkedin'")
    external_id: str | None = Field(None, description="ID on the source platform")
    posted_at: datetime | None = Field(None, description="When the job was first published")
    expires_at: datetime | None = Field(None, description="When the listing expires, if known")
    is_active: bool = Field(True, description="Whether the listing is still open")
    discovered_at: datetime = Field(default_factory=datetime.utcnow, description="When HiristAI first saw this listing")

    model_config = {"populate_by_name": True}
