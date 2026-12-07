"""Durable PostgreSQL reminder scheduling, claiming, and reconciliation (TASK-09C)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from hiristai_database.job_models import OutboxEvent
from hiristai_database.models import Profile
from hiristai_database.notification_models import NotificationSchedule
from hiristai_database.tracking_models import Assessment, InterviewRound
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ...notifications.application import notification_service as notif_svc
from ..schemas import ReminderCreateRequest, ReminderPatchRequest, ReminderView


def _require_profile(db: Session, clerk_id: str) -> Profile:
    p = db.scalar(select(Profile).where(Profile.clerk_id == clerk_id))
    if p is None:
        raise HTTPException(404, "Candidate profile not found.")
    return p


def _to_view(s: NotificationSchedule) -> ReminderView:
    return ReminderView(
        id=s.id,
        schedule_type=s.schedule_type,
        entity_type=s.entity_type,
        entity_id=s.entity_id,
        entity_version=s.entity_version,
        title=s.title,
        due_at=s.due_at,
        status=s.status,
        created_at=s.created_at,
    )


def list_reminders(db: Session, clerk_id: str, *, include_completed: bool = False) -> list[ReminderView]:
    prof = _require_profile(db, clerk_id)
    stmt = select(NotificationSchedule).where(NotificationSchedule.profile_id == prof.id)
    if not include_completed:
        stmt = stmt.where(NotificationSchedule.status.in_(("PENDING", "CLAIMED")))
    rows = list(db.scalars(stmt.order_by(NotificationSchedule.due_at.asc()).limit(100)))
    return [_to_view(r) for r in rows]


def create_reminder(db: Session, clerk_id: str, payload: ReminderCreateRequest) -> ReminderView:
    prof = _require_profile(db, clerk_id)
    due = payload.due_at if payload.due_at.tzinfo else payload.due_at.replace(tzinfo=UTC)
    row = NotificationSchedule(
        profile_id=prof.id,
        schedule_type="custom_reminder",
        entity_type=payload.entity_type[:48],
        entity_id=payload.entity_id[:128],
        entity_version=1,
        title=payload.title.strip(),
        due_at=due,
        status="PENDING",
        idempotency_key=f"custom:{prof.id}:{int(due.timestamp())}:{payload.title[:40]}",
        payload_json={"action_url": payload.action_url},
    )
    db.add(row)
    db.flush()
    return _to_view(row)


def patch_reminder(
    db: Session, clerk_id: str, reminder_id: UUID, payload: ReminderPatchRequest
) -> ReminderView:
    prof = _require_profile(db, clerk_id)
    row = db.scalar(
        select(NotificationSchedule).where(
            NotificationSchedule.id == reminder_id,
            NotificationSchedule.profile_id == prof.id,
        )
    )
    if row is None:
        raise HTTPException(404, "Reminder not found.")
    if payload.title is not None:
        row.title = payload.title.strip()
    if payload.due_at is not None:
        row.due_at = payload.due_at if payload.due_at.tzinfo else payload.due_at.replace(tzinfo=UTC)
        row.entity_version += 1
    if payload.status in ("PENDING", "CANCELLED"):
        row.status = payload.status
    db.flush()
    return _to_view(row)


def delete_reminder(db: Session, clerk_id: str, reminder_id: UUID) -> dict[str, str]:
    prof = _require_profile(db, clerk_id)
    row = db.scalar(
        select(NotificationSchedule).where(
            NotificationSchedule.id == reminder_id,
            NotificationSchedule.profile_id == prof.id,
        )
    )
    if row is None:
        raise HTTPException(404, "Reminder not found.")
    row.status = "CANCELLED"
    db.flush()
    return {"status": "cancelled"}


def schedule_entity_reminders(
    db: Session,
    *,
    profile_id: UUID,
    entity_type: str,
    entity_id: str,
    entity_version: int,
    title: str,
    starts_at: datetime,
    action_url: str,
) -> int:
    """Cancel prior version PENDING reminders and create durable reminders for current version."""
    db.execute(
        update(NotificationSchedule)
        .where(
            NotificationSchedule.entity_type == entity_type,
            NotificationSchedule.entity_id == entity_id,
            NotificationSchedule.status == "PENDING",
            NotificationSchedule.entity_version < entity_version,
        )
        .values(status="CANCELLED")
    )
    pref = notif_svc.ensure_preferences(db, profile_id)
    intervals = pref.reminder_intervals_json or [1440, 120]
    now = datetime.now(UTC)
    start_utc = starts_at if starts_at.tzinfo else starts_at.replace(tzinfo=UTC)
    created = 0
    for mins in intervals:
        due = start_utc - timedelta(minutes=int(mins))
        if due <= now - timedelta(minutes=5):
            continue
        idem = f"sched:{entity_type}:{entity_id}:v{entity_version}:m{int(mins)}"
        if db.scalar(select(NotificationSchedule.id).where(NotificationSchedule.idempotency_key == idem)):
            continue
        db.add(
            NotificationSchedule(
                profile_id=profile_id,
                schedule_type=f"{entity_type}_reminder",
                entity_type=entity_type,
                entity_id=entity_id,
                entity_version=entity_version,
                title=f"Reminder: {title}",
                due_at=due,
                status="PENDING",
                idempotency_key=idem,
                payload_json={"action_url": action_url, "lead_minutes": int(mins)},
            )
        )
        created += 1
    db.flush()
    return created


def cancel_entity_reminders(db: Session, *, entity_type: str, entity_id: str) -> int:
    res = db.execute(
        update(NotificationSchedule)
        .where(
            NotificationSchedule.entity_type == entity_type,
            NotificationSchedule.entity_id == entity_id,
            NotificationSchedule.status.in_(("PENDING", "CLAIMED")),
        )
        .values(status="CANCELLED")
    )
    db.flush()
    return int(res.rowcount or 0)


def _entity_still_active(db: Session, sched: NotificationSchedule) -> bool:
    if sched.entity_type == "interview" and sched.entity_id:
        try:
            iv = db.get(InterviewRound, UUID(sched.entity_id))
            return iv is not None and iv.status != "cancelled"
        except ValueError:
            return False
    if sched.entity_type == "assessment" and sched.entity_id:
        try:
            ass = db.get(Assessment, UUID(sched.entity_id))
            return ass is not None and ass.status not in ("completed", "cancelled")
        except ValueError:
            return False
    return True


def claim_and_dispatch_due_schedules(db: Session, *, batch_size: int = 50) -> dict[str, int]:
    """Reclaim expired claims and dispatch due reminders safely with SKIP LOCKED."""
    now = datetime.now(UTC)
    reclaimed_res = db.execute(
        update(NotificationSchedule)
        .where(
            NotificationSchedule.status == "CLAIMED",
            NotificationSchedule.claim_expires_at < now,
        )
        .values(status="PENDING", claimed_at=None, claim_expires_at=None)
    )
    reclaimed = int(reclaimed_res.rowcount or 0)

    stmt = (
        select(NotificationSchedule)
        .where(
            NotificationSchedule.status == "PENDING",
            NotificationSchedule.due_at <= now,
        )
        .order_by(NotificationSchedule.due_at.asc())
        .limit(batch_size)
    )
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    due_rows = list(db.scalars(stmt))
    dispatched = 0
    cancelled = 0

    for sched in due_rows:
        sched.status = "CLAIMED"
        sched.claimed_at = now
        sched.claim_expires_at = now + timedelta(minutes=5)
        db.flush()

        if not _entity_still_active(db, sched):
            sched.status = "CANCELLED"
            cancelled += 1
            continue

        category = "INTERVIEW" if "interview" in sched.schedule_type else "ASSESSMENT" if "assessment" in sched.schedule_type else "FOLLOW_UP"
        action_url = str((sched.payload_json or {}).get("action_url") or "/calendar")
        notif = notif_svc.create_notification(
            db,
            profile_id=sched.profile_id,
            category=category,
            priority="high",
            title=sched.title or "Upcoming Career Reminder",
            message=f"Scheduled reminder due at {sched.due_at.strftime('%Y-%m-%d %H:%M UTC')}.",
            dedup_key=f"sched_notif:{sched.id}",
            entity_type=sched.entity_type,
            entity_id=sched.entity_id,
            action_url=action_url,
            event_source=sched.schedule_type,
            send_email=True,
        )
        sched.status = "DELIVERED"
        db.add(
            OutboxEvent(
                aggregate_type="reminder",
                aggregate_id=str(sched.id),
                event_type="reminder.delivered",
                payload={"profile_id": str(sched.profile_id), "schedule_id": str(sched.id), "notification_id": str(notif.id) if notif else ""},
                idempotency_key=f"rem:deliv:{sched.id}",
            )
        )
        dispatched += 1

    db.flush()
    return {"reclaimed": reclaimed, "dispatched": dispatched, "cancelled": cancelled}
