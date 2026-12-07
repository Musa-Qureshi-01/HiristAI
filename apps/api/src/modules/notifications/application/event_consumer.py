"""Idempotent domain OutboxEvent consumer for centralized notifications (TASK-09C)."""

from __future__ import annotations

from uuid import UUID

from hiristai_database.notification_models import NotificationConsumerReceipt
from sqlalchemy import select
from sqlalchemy.orm import Session

from .notification_service import create_notification

_EVENT_SPECS: dict[str, tuple[str, str, str, str, bool]] = {
    # event_type -> (category, priority, default_title, action_url, send_email)
    "job.updated": ("JOB_ALERT", "normal", "Tracked Job Updated", "/jobs", False),
    "job.closed": ("JOB_ALERT", "normal", "Job Listing Closed", "/tracker", False),
    "matching.recommendation_created": (
        "RECOMMENDATION",
        "normal",
        "New High-Fit Job Match",
        "/jobs",
        False,
    ),
    "resume.tailored": ("DOCUMENT", "normal", "Tailored Resume Ready", "/resumes", False),
    "resume.export_completed": ("DOCUMENT", "normal", "Resume Export Completed", "/resumes", False),
    "resume.export_failed": ("DOCUMENT", "high", "Resume Export Needs Attention", "/resumes", False),
    "application.approval_required": (
        "APPLICATION",
        "high",
        "Application Ready for Approval",
        "/applications",
        True,
    ),
    "application.submitted": ("APPLICATION", "normal", "Application Submitted", "/tracker", False),
    "application.submission_uncertain": (
        "APPLICATION",
        "high",
        "Confirm Your Application Submission",
        "/tracker",
        True,
    ),
    "application.failed": ("APPLICATION", "high", "Application Action Required", "/applications", False),
    "recruitment.response_classified": (
        "EMPLOYER_RESPONSE",
        "high",
        "Employer Response Detected",
        "/responses",
        True,
    ),
    "recruitment.response_needs_review": (
        "EMPLOYER_RESPONSE",
        "normal",
        "Response Needs Your Review",
        "/responses",
        False,
    ),
    "integration.reauth_required": (
        "INTEGRATION",
        "urgent",
        "Reconnect Your Account",
        "/settings/integrations",
        True,
    ),
    "application.outcome_changed": (
        "APPLICATION",
        "normal",
        "Application Stage Updated",
        "/tracker",
        False,
    ),
    "interview.scheduled": ("INTERVIEW", "high", "Interview Scheduled", "/interviews", True),
    "interview.rescheduled": ("INTERVIEW", "high", "Interview Rescheduled", "/calendar", True),
    "interview.cancelled": ("INTERVIEW", "normal", "Interview Cancelled", "/interviews", False),
    "assessment.created": ("ASSESSMENT", "high", "Assessment Deadline Added", "/interviews", True),
}


def consume_outbox_event(
    db: Session,
    *,
    event_id: str,
    event_type: str,
    payload: dict | None,
) -> str:
    """Idempotently convert a domain OutboxEvent into a candidate notification."""
    if (
        db.scalar(
            select(NotificationConsumerReceipt.id).where(
                NotificationConsumerReceipt.event_id == event_id
            )
        )
        is not None
    ):
        return "already_processed"

    spec = _EVENT_SPECS.get(event_type)
    data = payload or {}
    profile_raw = data.get("profile_id")
    profile_uuid: UUID | None = None
    if profile_raw:
        try:
            profile_uuid = UUID(str(profile_raw))
        except ValueError:
            profile_uuid = None

    db.add(
        NotificationConsumerReceipt(
            event_id=event_id,
            event_type=event_type,
            profile_id=profile_uuid,
        )
    )

    if spec is None or profile_uuid is None:
        db.flush()
        return "ignored"

    category, priority, default_title, default_url, send_email = spec
    title = str(data.get("title") or default_title)
    message = str(
        data.get("message")
        or data.get("detail")
        or f"Update recorded for {event_type.replace('.', ' ')}."
    )
    action_url = str(data.get("action_url") or default_url)

    create_notification(
        db,
        profile_id=profile_uuid,
        category=category,
        priority=priority,
        title=title,
        message=message,
        dedup_key=f"outbox:{event_id}",
        entity_type=str(data.get("entity_type") or event_type.split(".", 1)[0]),
        entity_id=str(
            data.get("entity_id")
            or data.get("application_id")
            or data.get("tracking_id")
            or data.get("interview_id")
            or data.get("job_id")
            or ""
        ),
        action_url=action_url,
        event_source=event_type,
        send_email=send_email,
    )
    return "processed"
