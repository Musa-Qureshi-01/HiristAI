"""Application lifecycle domain events."""

from __future__ import annotations

from pydantic import Field

from . import DomainEvent
from ..enums.application import ApplicationStatus


class ApplicationCreated(DomainEvent):
    """Fired when a new application record is created (status=PENDING)."""

    event_type: str = "application.created"
    aggregate_type: str = "application"

    application_id: str
    user_id: str
    job_id: str


class ApplicationSubmitted(DomainEvent):
    """Fired when browser-automation successfully submits the application to the ATS."""

    event_type: str = "application.submitted"
    aggregate_type: str = "application"

    application_id: str
    user_id: str
    job_id: str
    ats_platform: str | None = None
    ats_application_id: str | None = Field(None, description="ID returned by the ATS after submission")


class ApplicationStatusChanged(DomainEvent):
    """
    Fired on any status transition.
    Downstream: api sends push notification; scheduler may reschedule follow-up.
    """

    event_type: str = "application.status_changed"
    aggregate_type: str = "application"

    application_id: str
    user_id: str
    previous_status: ApplicationStatus
    new_status: ApplicationStatus
    reason: str | None = Field(None, description="Human-readable reason for the transition")


class ApplicationApprovalRequested(DomainEvent):
    """Fired when materials are ready and human approval is required before submission."""

    event_type: str = "application.approval_requested"
    aggregate_type: str = "application"

    application_id: str
    user_id: str
    job_id: str
    cover_letter_preview: str | None = None
    resume_url: str | None = None
    expires_in_seconds: int = Field(3600, description="How long the user has to approve")
