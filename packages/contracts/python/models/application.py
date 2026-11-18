"""Application shared Pydantic model — the central entity tracked by HiristAI."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from ..enums.application import ApplicationStatus
from ..enums.approval import ApprovalStatus


class ApplicationNote(BaseModel):
    """A timestamped note attached to an application (system or user-authored)."""

    content: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    author: str = Field("system", description="'system' or user ID")


class Application(BaseModel):
    """Canonical job application record shared across api, workers, and browser-automation."""

    id: str = Field(..., description="Unique application identifier (UUID)")
    user_id: str = Field(..., description="Owner's user ID")
    job_id: str = Field(..., description="Reference to JobListing.id")

    # Status tracking
    status: ApplicationStatus = Field(ApplicationStatus.PENDING)
    approval_status: ApprovalStatus | None = Field(None, description="Human-in-the-loop approval state")

    # Materials
    resume_id: str | None = Field(None, description="ID of the resume version used")
    cover_letter: str | None = Field(None, description="Generated or user-edited cover letter text")
    tailored_resume_url: str | None = Field(None, description="S3 URL of the tailored resume PDF")

    # Automation
    automation_task_id: str | None = Field(None, description="Celery task ID for submission automation")
    ats_application_id: str | None = Field(None, description="ID assigned by the ATS after submission")
    ats_platform: str | None = Field(None, description="ATS used, e.g. 'greenhouse', 'lever'")

    # Timeline
    created_at: datetime = Field(default_factory=datetime.utcnow)
    submitted_at: datetime | None = Field(None, description="When submission completed")
    last_status_changed_at: datetime = Field(default_factory=datetime.utcnow)

    # Audit
    notes: list[ApplicationNote] = Field(default_factory=list)

    model_config = {"populate_by_name": True}
