"""Application status enumeration shared across all HiristAI services."""

from enum import StrEnum


class ApplicationStatus(StrEnum):
    """Lifecycle states of a job application."""

    PENDING = "pending"
    """Application created but not yet being processed."""

    PREPARING = "preparing"
    """AI is tailoring resume/cover letter for this application."""

    AWAITING_APPROVAL = "awaiting_approval"
    """Materials prepared; waiting for user to review and approve."""

    APPROVED = "approved"
    """User approved; ready to submit."""

    SUBMITTING = "submitting"
    """Browser automation is actively submitting the application."""

    SUBMITTED = "submitted"
    """Application successfully submitted to the job board / ATS."""

    REJECTED = "rejected"
    """Application was rejected by the employer."""

    WITHDRAWN = "withdrawn"
    """User manually withdrew the application."""

    INTERVIEWING = "interviewing"
    """Employer moved candidate to interview stage."""

    OFFERED = "offered"
    """Job offer extended to the candidate."""

    ACCEPTED = "accepted"
    """Candidate accepted the offer."""

    DECLINED = "declined"
    """Candidate declined the offer."""
