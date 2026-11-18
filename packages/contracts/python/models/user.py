"""User and CandidateProfile shared Pydantic models."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from ..enums.job import ExperienceLevel, RemoteType


class User(BaseModel):
    """Core user identity record — mirrors the Clerk user object fields we care about."""

    id: str = Field(..., description="Internal user UUID")
    clerk_id: str = Field(..., description="Clerk user ID (sub from JWT)")
    email: EmailStr
    full_name: str
    avatar_url: str | None = None
    is_active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"populate_by_name": True}


class WorkExperience(BaseModel):
    """A single work experience entry in a candidate's profile."""

    company: str
    title: str
    start_date: str = Field(..., description="YYYY-MM format")
    end_date: str | None = Field(None, description="YYYY-MM format; None means current role")
    description: str | None = None
    skills_used: list[str] = Field(default_factory=list)


class CandidateProfile(BaseModel):
    """Extended profile for job hunting — stored separately from the core User record."""

    id: str = Field(..., description="UUID")
    user_id: str = Field(..., description="Reference to User.id")

    # Professional identity
    headline: str | None = Field(None, description="One-line professional summary")
    summary: str | None = Field(None, description="Longer bio / summary paragraph")
    location: str | None = None
    portfolio_url: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None

    # Skills & experience
    skills: list[str] = Field(default_factory=list)
    experience_years: int = Field(0, ge=0)
    experience_level: ExperienceLevel | None = None
    work_history: list[WorkExperience] = Field(default_factory=list)

    # Job search preferences
    target_roles: list[str] = Field(default_factory=list, description="Job titles the user is targeting")
    target_locations: list[str] = Field(default_factory=list, description="Preferred cities/regions")
    remote_preference: RemoteType = Field(RemoteType.FLEXIBLE)
    salary_min: int | None = Field(None, description="Minimum acceptable salary in USD cents")
    salary_max: int | None = Field(None, description="Maximum expected salary in USD cents")
    open_to_contract: bool = False

    # Automation settings
    auto_apply_enabled: bool = Field(False, description="If True, skip human approval step")
    daily_application_limit: int = Field(10, ge=0, le=100)

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = {"populate_by_name": True}
