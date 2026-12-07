"""Deterministic Daily & Weekly Digest aggregation & delivery (TASK-09C)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from hiristai_database.integration_models import ResponseClassification
from hiristai_database.job_models import OutboxEvent
from hiristai_database.models import Profile
from hiristai_database.notification_models import (
    DigestRun,
    FollowupSchedule,
    JobAlertMatch,
    NotificationDelivery,
    NotificationPreference,
)
from hiristai_database.tracking_models import Assessment, InterviewRound
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..infrastructure.channels.email import EmailDeliveryAdapter, get_email_adapter
from ..infrastructure.templates import render_digest_email


def generate_and_deliver_digest(
    db: Session,
    *,
    profile_id: UUID,
    frequency: str = "daily",
    window_end: datetime | None = None,
    adapter: EmailDeliveryAdapter | None = None,
) -> DigestRun | None:
    if frequency not in ("daily", "weekly"):
        return None

    end_dt = (window_end or datetime.now(UTC)).replace(minute=0, second=0, microsecond=0)
    existing = db.scalar(
        select(DigestRun).where(
            DigestRun.profile_id == profile_id,
            DigestRun.frequency == frequency,
            DigestRun.window_end == end_dt,
        )
    )
    if existing is not None:
        return existing

    start_dt = end_dt - timedelta(days=7 if frequency == "weekly" else 1)

    job_matches = int(
        db.scalar(
            select(func.count(JobAlertMatch.id)).where(
                JobAlertMatch.profile_id == profile_id,
                JobAlertMatch.created_at >= start_dt,
                JobAlertMatch.created_at <= end_dt,
            )
        )
        or 0
    )
    responses = int(
        db.scalar(
            select(func.count(ResponseClassification.id)).where(
                ResponseClassification.profile_id == profile_id,
                ResponseClassification.created_at >= start_dt,
                ResponseClassification.created_at <= end_dt,
            )
        )
        or 0
    )
    upcoming_iv = int(
        db.scalar(
            select(func.count(InterviewRound.id)).where(
                InterviewRound.profile_id == profile_id,
                InterviewRound.status == "scheduled",
                InterviewRound.starts_at >= end_dt,
                InterviewRound.starts_at <= end_dt + timedelta(days=7),
            )
        )
        or 0
    )
    pending_ass = int(
        db.scalar(
            select(func.count(Assessment.id)).where(
                Assessment.profile_id == profile_id,
                Assessment.status.in_(("pending", "in_progress")),
            )
        )
        or 0
    )
    followups_due = int(
        db.scalar(
            select(func.count(FollowupSchedule.id)).where(
                FollowupSchedule.profile_id == profile_id,
                FollowupSchedule.status.in_(("due", "upcoming")),
                FollowupSchedule.due_at <= end_dt + timedelta(days=1),
            )
        )
        or 0
    )

    summary = {
        "job_alert_matches": job_matches,
        "employer_responses": responses,
        "upcoming_interviews": upcoming_iv,
        "pending_assessments": pending_ass,
        "followups_due": followups_due,
    }
    total_items = sum(summary.values())
    run = DigestRun(
        profile_id=profile_id,
        frequency=frequency,
        window_start=start_dt,
        window_end=end_dt,
        summary_json=summary,
        status="skipped" if total_items == 0 else "generated",
    )
    db.add(run)
    db.flush()

    pref = db.get(NotificationPreference, profile_id)
    prof = db.get(Profile, profile_id)
    if total_items > 0 and prof and prof.email and (pref is None or pref.email_enabled):
        email_adapter = adapter or get_email_adapter()
        html_body, text_body = render_digest_email(frequency=frequency, summary=summary)
        idem = f"digest:{profile_id}:{frequency}:{int(end_dt.timestamp())}"
        res = email_adapter.send(
            to_email=prof.email,
            subject=f"Your HiristAI {frequency.title()} Career Digest",
            html_body=html_body,
            text_body=text_body,
            idempotency_key=idem,
        )
        delivery = NotificationDelivery(
            profile_id=profile_id,
            channel="email",
            status=res.status,
            provider=res.provider,
            provider_message_id=res.provider_message_id,
            idempotency_key=idem,
            attempts=1,
            last_error=res.error_message,
            delivered_at=datetime.now(UTC) if res.status == "DELIVERED" else None,
        )
        db.add(delivery)
        db.flush()
        run.delivery_id = delivery.id
        run.status = "delivered" if res.status == "DELIVERED" else "failed"

    db.add(
        OutboxEvent(
            aggregate_type="digest",
            aggregate_id=str(run.id),
            event_type="digest.generated",
            payload={"profile_id": str(profile_id), "frequency": frequency, "status": run.status},
            idempotency_key=f"digest:gen:{run.id}",
        )
    )
    db.flush()
    return run
