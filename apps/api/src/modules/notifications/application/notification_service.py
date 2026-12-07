"""Notification Engine application services (TASK-09C)."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from hiristai_database.job_models import OutboxEvent
from hiristai_database.models import Profile
from hiristai_database.notification_models import (
    Notification,
    NotificationDelivery,
    NotificationPreference,
)
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from ..domain.preference_policy import (
    ESSENTIAL_CATEGORIES,
    is_channel_enabled_for_category,
    is_in_quiet_hours,
    next_quiet_end_utc,
    safe_zone,
    validate_safe_action_url,
)
from ..infrastructure.channels.email import EmailDeliveryAdapter, get_email_adapter
from ..infrastructure.templates import render_notification_email
from ..schemas import (
    NotificationListResponse,
    NotificationPreferencePatch,
    NotificationPreferenceView,
    NotificationView,
)


def _require_profile(db: Session, clerk_id: str) -> Profile:
    p = db.scalar(select(Profile).where(Profile.clerk_id == clerk_id))
    if p is None:
        raise HTTPException(404, "Candidate profile not found.")
    return p


def _emit_outbox(
    db: Session,
    *,
    agg_id: str,
    event_type: str,
    payload: dict,
    idem_key: str,
) -> None:
    if db.scalar(select(OutboxEvent.id).where(OutboxEvent.idempotency_key == idem_key)) is not None:
        return
    db.add(
        OutboxEvent(
            aggregate_type="notification",
            aggregate_id=agg_id,
            event_type=event_type,
            payload=payload,
            idempotency_key=idem_key,
        )
    )


def _to_view(n: Notification) -> NotificationView:
    return NotificationView(
        id=n.id,
        category=n.category,
        priority=n.priority,
        title=n.title,
        message=n.message,
        entity_type=n.entity_type,
        entity_id=n.entity_id,
        action_url=n.action_url,
        event_source=n.event_source,
        read_at=n.read_at,
        archived_at=n.archived_at,
        created_at=n.created_at,
    )


def ensure_preferences(db: Session, profile_id: UUID) -> NotificationPreference:
    pref = db.get(NotificationPreference, profile_id)
    if pref is None:
        pref = NotificationPreference(profile_id=profile_id)
        db.add(pref)
        db.flush()
    return pref


def _pref_to_view(pref: NotificationPreference) -> NotificationPreferenceView:
    return NotificationPreferenceView(
        timezone=pref.timezone,
        quiet_hours_enabled=pref.quiet_hours_enabled,
        quiet_start_local=pref.quiet_start_local,
        quiet_end_local=pref.quiet_end_local,
        quiet_hours_policy=pref.quiet_hours_policy,
        email_enabled=pref.email_enabled,
        email_provider_configured=bool(os.getenv("RESEND_API_KEY", "").strip()),
        digest_frequency=pref.digest_frequency,
        category_settings=pref.category_settings_json or {},
        reminder_intervals=pref.reminder_intervals_json or [1440, 120],
        default_followup_days=pref.default_followup_days,
    )


def get_preferences(db: Session, clerk_id: str) -> NotificationPreferenceView:
    prof = _require_profile(db, clerk_id)
    return _pref_to_view(ensure_preferences(db, prof.id))


def update_preferences(
    db: Session, clerk_id: str, payload: NotificationPreferencePatch
) -> NotificationPreferenceView:
    prof = _require_profile(db, clerk_id)
    pref = ensure_preferences(db, prof.id)
    if payload.timezone is not None:
        pref.timezone = safe_zone(payload.timezone).key
    if payload.quiet_hours_enabled is not None:
        pref.quiet_hours_enabled = payload.quiet_hours_enabled
    if payload.quiet_start_local is not None:
        pref.quiet_start_local = payload.quiet_start_local[:8]
    if payload.quiet_end_local is not None:
        pref.quiet_end_local = payload.quiet_end_local[:8]
    if payload.quiet_hours_policy in ("defer_optional", "allow_urgent"):
        pref.quiet_hours_policy = payload.quiet_hours_policy
    if payload.email_enabled is not None:
        pref.email_enabled = payload.email_enabled
    if payload.digest_frequency in ("none", "daily", "weekly"):
        pref.digest_frequency = payload.digest_frequency
    if payload.category_settings is not None:
        pref.category_settings_json = payload.category_settings
    if payload.reminder_intervals is not None:
        cleaned = sorted({max(5, min(10080, int(x))) for x in payload.reminder_intervals}, reverse=True)
        pref.reminder_intervals_json = cleaned[:6]
    if payload.default_followup_days is not None:
        pref.default_followup_days = payload.default_followup_days
    db.flush()
    return _pref_to_view(pref)


def create_notification(
    db: Session,
    *,
    profile_id: UUID,
    category: str,
    title: str,
    message: str,
    dedup_key: str,
    priority: str = "normal",
    entity_type: str = "",
    entity_id: str = "",
    action_url: str = "",
    event_source: str = "",
    metadata: dict | None = None,
    send_email: bool = False,
    email_adapter: EmailDeliveryAdapter | None = None,
) -> Notification | None:
    """Create a persistent notification idempotently, respecting preferences & quiet hours."""
    existing = db.scalar(
        select(Notification).where(
            Notification.profile_id == profile_id,
            Notification.dedup_key == dedup_key,
        )
    )
    if existing is not None:
        return existing

    pref = ensure_preferences(db, profile_id)
    in_app_allowed = is_channel_enabled_for_category(
        category=category,
        channel="in_app",
        priority=priority,
        email_enabled=pref.email_enabled,
        category_settings=pref.category_settings_json,
    )
    if not in_app_allowed and category not in ESSENTIAL_CATEGORIES:
        return None

    safe_url = validate_safe_action_url(action_url)
    notif = Notification(
        profile_id=profile_id,
        category=category,
        priority=priority,
        title=title[:255],
        message=message[:2000],
        entity_type=entity_type[:64],
        entity_id=entity_id[:128],
        action_url=safe_url,
        event_source=event_source[:96],
        dedup_key=dedup_key[:255],
        metadata_json=metadata or {},
    )
    db.add(notif)
    db.flush()

    now = datetime.now(UTC)
    db.add(
        NotificationDelivery(
            notification_id=notif.id,
            profile_id=profile_id,
            channel="in_app",
            status="DELIVERED",
            provider="in_app",
            idempotency_key=f"in_app:{notif.id}",
            attempts=1,
            delivered_at=now,
        )
    )
    _emit_outbox(
        db,
        agg_id=str(notif.id),
        event_type="notification.created",
        payload={"profile_id": str(profile_id), "notification_id": str(notif.id), "category": category},
        idem_key=f"notif:created:{notif.id}",
    )

    if send_email:
        email_allowed = is_channel_enabled_for_category(
            category=category,
            channel="email",
            priority=priority,
            email_enabled=pref.email_enabled,
            category_settings=pref.category_settings_json,
        )
        if email_allowed:
            quiet = is_in_quiet_hours(
                now_utc=now,
                timezone_name=pref.timezone,
                quiet_enabled=pref.quiet_hours_enabled,
                quiet_start_local=pref.quiet_start_local,
                quiet_end_local=pref.quiet_end_local,
            )
            bypass_quiet = category in ESSENTIAL_CATEGORIES or (
                priority == "urgent" and pref.quiet_hours_policy == "allow_urgent"
            )
            if quiet and not bypass_quiet:
                due_at = next_quiet_end_utc(
                    now_utc=now, timezone_name=pref.timezone, quiet_end_local=pref.quiet_end_local
                )
                db.add(
                    NotificationDelivery(
                        notification_id=notif.id,
                        profile_id=profile_id,
                        channel="email",
                        status="SCHEDULED",
                        provider="deferred_quiet_hours",
                        idempotency_key=f"email:{notif.id}",
                        next_attempt_at=due_at,
                    )
                )
            else:
                prof = db.get(Profile, profile_id)
                if prof and prof.email:
                    adapter = email_adapter or get_email_adapter()
                    html_body, text_body = render_notification_email(
                        title=notif.title, message=notif.message, action_url=notif.action_url
                    )
                    idem = f"email:{notif.id}"
                    res = adapter.send(
                        to_email=prof.email,
                        subject=notif.title,
                        html_body=html_body,
                        text_body=text_body,
                        idempotency_key=idem,
                    )
                    db.add(
                        NotificationDelivery(
                            notification_id=notif.id,
                            profile_id=profile_id,
                            channel="email",
                            status=res.status,
                            provider=res.provider,
                            provider_message_id=res.provider_message_id,
                            idempotency_key=idem,
                            attempts=1,
                            last_error=res.error_message,
                            next_attempt_at=(
                                now + timedelta(seconds=res.retry_after_seconds or 60)
                                if res.status == "RETRY_PENDING"
                                else None
                            ),
                            delivered_at=now if res.status == "DELIVERED" else None,
                        )
                    )
    db.flush()
    return notif


def list_notifications(
    db: Session,
    clerk_id: str,
    *,
    unread_only: bool = False,
    include_archived: bool = False,
    category: str | None = None,
    q: str | None = None,
    limit: int = 30,
    offset: int = 0,
) -> NotificationListResponse:
    prof = _require_profile(db, clerk_id)
    base = select(Notification).where(Notification.profile_id == prof.id)
    if not include_archived:
        base = base.where(Notification.archived_at.is_(None))
    if unread_only:
        base = base.where(Notification.read_at.is_(None))
    if category:
        base = base.where(Notification.category == category)
    if q and q.strip():
        like = f"%{q.strip()}%"
        base = base.where(or_(Notification.title.ilike(like), Notification.message.ilike(like)))

    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    rows = list(
        db.scalars(
            base.order_by(Notification.created_at.desc()).offset(max(0, offset)).limit(min(limit, 100))
        )
    )
    unread_count = get_unread_count(db, clerk_id)
    return NotificationListResponse(
        items=[_to_view(r) for r in rows],
        unread_count=unread_count,
        total=total,
    )


def get_unread_count(db: Session, clerk_id: str) -> int:
    prof = _require_profile(db, clerk_id)
    return int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.profile_id == prof.id,
                Notification.archived_at.is_(None),
                Notification.read_at.is_(None),
            )
        )
        or 0
    )


def _require_owned_notification(db: Session, profile_id: UUID, notification_id: UUID) -> Notification:
    n = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.profile_id == profile_id,
        )
    )
    if n is None:
        raise HTTPException(404, "Notification not found.")
    return n


def get_notification(db: Session, clerk_id: str, notification_id: UUID) -> NotificationView:
    prof = _require_profile(db, clerk_id)
    return _to_view(_require_owned_notification(db, prof.id, notification_id))


def mark_read(db: Session, clerk_id: str, notification_id: UUID) -> NotificationView:
    prof = _require_profile(db, clerk_id)
    n = _require_owned_notification(db, prof.id, notification_id)
    if n.read_at is None:
        n.read_at = datetime.now(UTC)
        _emit_outbox(
            db,
            agg_id=str(n.id),
            event_type="notification.read",
            payload={"profile_id": str(prof.id), "notification_id": str(n.id)},
            idem_key=f"notif:read:{n.id}:{uuid4().hex[:8]}",
        )
        db.flush()
    return _to_view(n)


def mark_unread(db: Session, clerk_id: str, notification_id: UUID) -> NotificationView:
    prof = _require_profile(db, clerk_id)
    n = _require_owned_notification(db, prof.id, notification_id)
    n.read_at = None
    db.flush()
    return _to_view(n)


def mark_all_read(db: Session, clerk_id: str) -> dict[str, int]:
    prof = _require_profile(db, clerk_id)
    now = datetime.now(UTC)
    res = db.execute(
        update(Notification)
        .where(
            Notification.profile_id == prof.id,
            Notification.archived_at.is_(None),
            Notification.read_at.is_(None),
        )
        .values(read_at=now)
    )
    db.flush()
    return {"updated": int(res.rowcount or 0)}


def archive_notification(db: Session, clerk_id: str, notification_id: UUID) -> NotificationView:
    prof = _require_profile(db, clerk_id)
    n = _require_owned_notification(db, prof.id, notification_id)
    n.archived_at = datetime.now(UTC)
    if n.read_at is None:
        n.read_at = n.archived_at
    db.flush()
    return _to_view(n)


def process_pending_email_deliveries(
    db: Session,
    *,
    batch_size: int = 25,
    adapter: EmailDeliveryAdapter | None = None,
) -> dict[str, int]:
    """Process SCHEDULED (quiet-hours deferred) & RETRY_PENDING email deliveries."""
    now = datetime.now(UTC)
    rows = list(
        db.scalars(
            select(NotificationDelivery)
            .where(
                NotificationDelivery.channel == "email",
                NotificationDelivery.status.in_(("SCHEDULED", "RETRY_PENDING")),
                NotificationDelivery.next_attempt_at <= now,
            )
            .limit(batch_size)
        )
    )
    delivered = 0
    failed = 0
    retried = 0
    email_adapter = adapter or get_email_adapter()

    for d in rows:
        if d.attempts >= 5:
            d.status = "FAILED"
            failed += 1
            continue
        notif = db.get(Notification, d.notification_id) if d.notification_id else None
        prof = db.get(Profile, d.profile_id)
        if notif is None or prof is None or not prof.email:
            d.status = "SUPPRESSED"
            continue
        d.attempts += 1
        html_body, text_body = render_notification_email(
            title=notif.title, message=notif.message, action_url=notif.action_url
        )
        res = email_adapter.send(
            to_email=prof.email,
            subject=notif.title,
            html_body=html_body,
            text_body=text_body,
            idempotency_key=d.idempotency_key,
        )
        d.status = res.status
        d.provider = res.provider
        d.provider_message_id = res.provider_message_id
        d.last_error = res.error_message
        if res.status == "DELIVERED":
            d.delivered_at = now
            delivered += 1
        elif res.status == "RETRY_PENDING":
            delay = res.retry_after_seconds or min(600, 30 * (2 ** d.attempts))
            d.next_attempt_at = now + timedelta(seconds=delay)
            retried += 1
        elif res.status == "FAILED":
            failed += 1

    db.flush()
    return {"delivered": delivered, "retried": retried, "failed": failed}
