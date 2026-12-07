"""Follow-up Intelligence service & grounded AI draft generator (TASK-09C)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from hiristai_database.integration_models import IntegrationConnection
from hiristai_database.job_models import OutboxEvent
from hiristai_database.models import Profile
from hiristai_database.notification_models import FollowupDraft, FollowupSchedule
from hiristai_database.tracking_models import ApplicationTrackingRecord
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...notifications.application import notification_service as notif_svc
from ..domain.followup_policy import compute_followup_due_at, is_followup_suppressed
from ..schemas import (
    FollowupDraftGenerateRequest,
    FollowupDraftPatchRequest,
    FollowupDraftView,
    FollowupItemView,
    FollowupSnoozeRequest,
)


def _require_profile(db: Session, clerk_id: str) -> Profile:
    p = db.scalar(select(Profile).where(Profile.clerk_id == clerk_id))
    if p is None:
        raise HTTPException(404, "Candidate profile not found.")
    return p


def _emit_outbox(db: Session, *, agg_id: str, event_type: str, payload: dict, idem_key: str) -> None:
    if db.scalar(select(OutboxEvent.id).where(OutboxEvent.idempotency_key == idem_key)) is not None:
        return
    db.add(
        OutboxEvent(
            aggregate_type="followup",
            aggregate_id=agg_id,
            event_type=event_type,
            payload=payload,
            idempotency_key=idem_key,
        )
    )


def _mailbox_sync_status(db: Session, profile_id: UUID) -> tuple[bool, str]:
    conns = list(
        db.scalars(
            select(IntegrationConnection).where(
                IntegrationConnection.profile_id == profile_id,
                IntegrationConnection.status == "active",
            )
        )
    )
    if not conns:
        return True, "No mailbox connected; follow-up recommendations cannot check recent employer replies."
    latest = max((c.last_synced_at for c in conns if c.last_synced_at is not None), default=None)
    if latest is None:
        return True, "Connected mailbox has not synced yet; recent correspondence may not be reflected."
    latest_utc = latest if latest.tzinfo else latest.replace(tzinfo=UTC)
    if latest_utc < datetime.now(UTC) - timedelta(hours=24):
        return True, "Mailbox sync is over 24 hours old; refresh Integrations to check for recent replies."
    return False, ""


def _draft_to_view(d: FollowupDraft) -> FollowupDraftView:
    return FollowupDraftView(
        id=d.id,
        subject=d.subject,
        body_text=d.body_text,
        grounding_facts=d.grounding_facts_json or {},
        model_used=d.model_used,
        cost_usd=d.cost_usd,
        edited_by_user=d.edited_by_user,
        copied_at=d.copied_at,
        updated_at=d.updated_at,
    )


def _to_view(
    db: Session,
    f: FollowupSchedule,
    rec: ApplicationTrackingRecord,
    *,
    stale: bool,
    sync_notice: str,
) -> FollowupItemView:
    latest_draft = db.scalar(
        select(FollowupDraft)
        .where(FollowupDraft.followup_id == f.id)
        .order_by(FollowupDraft.updated_at.desc())
    )
    now = datetime.now(UTC)
    due_utc = f.due_at if f.due_at.tzinfo else f.due_at.replace(tzinfo=UTC)
    eff_status = f.status
    if eff_status == "upcoming" and due_utc <= now:
        eff_status = "due"
    return FollowupItemView(
        id=f.id,
        tracking_id=f.tracking_id,
        company_name=rec.company_name,
        job_title=rec.job_title,
        applied_at=rec.applied_at,
        outcome_stage=rec.outcome_stage,
        status=eff_status,
        due_at=f.due_at,
        snoozed_until=f.snoozed_until,
        reason=f.reason,
        has_draft=latest_draft is not None,
        latest_draft=_draft_to_view(latest_draft) if latest_draft else None,
        mailbox_sync_stale=stale,
        sync_notice=sync_notice,
    )


def sync_followups_for_profile(db: Session, profile_id: UUID) -> int:
    """Reconcile FollowupSchedule rows against ApplicationTrackingRecords."""
    pref = notif_svc.ensure_preferences(db, profile_id)
    records = list(
        db.scalars(
            select(ApplicationTrackingRecord).where(ApplicationTrackingRecord.profile_id == profile_id)
        )
    )
    now = datetime.now(UTC)
    changed = 0
    for rec in records:
        suppressed, reason = is_followup_suppressed(
            outcome_stage=rec.outcome_stage,
            is_uncertain_submission=rec.is_uncertain_submission,
        )
        existing = db.scalar(
            select(FollowupSchedule).where(FollowupSchedule.tracking_id == rec.id)
        )
        if existing is None:
            due = compute_followup_due_at(
                applied_at=rec.applied_at,
                last_activity_at=rec.last_activity_at,
                default_followup_days=pref.default_followup_days,
            )
            status = "suppressed" if suppressed else ("due" if due <= now else "upcoming")
            row = FollowupSchedule(
                profile_id=profile_id,
                tracking_id=rec.id,
                status=status,
                due_at=due,
                reason=reason or f"No employer update since {rec.last_activity_at.strftime('%Y-%m-%d')} ({rec.outcome_stage}).",
            )
            db.add(row)
            changed += 1
        elif suppressed and existing.status not in ("completed", "dismissed", "suppressed"):
            existing.status = "suppressed"
            existing.reason = reason
            changed += 1
        elif not suppressed and existing.status == "upcoming":
            due_utc = existing.due_at if existing.due_at.tzinfo else existing.due_at.replace(tzinfo=UTC)
            if due_utc <= now:
                existing.status = "due"
                changed += 1
    db.flush()
    return changed


def list_followups(db: Session, clerk_id: str, *, bucket: str | None = None) -> list[FollowupItemView]:
    prof = _require_profile(db, clerk_id)
    sync_followups_for_profile(db, prof.id)
    stale, notice = _mailbox_sync_status(db, prof.id)
    rows = db.execute(
        select(FollowupSchedule, ApplicationTrackingRecord)
        .join(ApplicationTrackingRecord, ApplicationTrackingRecord.id == FollowupSchedule.tracking_id)
        .where(FollowupSchedule.profile_id == prof.id)
        .order_by(FollowupSchedule.due_at.asc())
    ).all()
    now = datetime.now(UTC)
    items: list[FollowupItemView] = []
    for f, rec in rows:
        item = _to_view(db, f, rec, stale=stale, sync_notice=notice)
        if bucket == "overdue":
            due_utc = f.due_at if f.due_at.tzinfo else f.due_at.replace(tzinfo=UTC)
            if item.status != "due" or due_utc >= now - timedelta(days=1):
                continue
        elif bucket and item.status != bucket:
            continue
        items.append(item)
    return items


def _require_owned_followup(
    db: Session, profile_id: UUID, followup_id: UUID
) -> tuple[FollowupSchedule, ApplicationTrackingRecord]:
    row = db.execute(
        select(FollowupSchedule, ApplicationTrackingRecord)
        .join(ApplicationTrackingRecord, ApplicationTrackingRecord.id == FollowupSchedule.tracking_id)
        .where(FollowupSchedule.id == followup_id, FollowupSchedule.profile_id == profile_id)
    ).first()
    if row is None:
        raise HTTPException(404, "Follow-up item not found.")
    return row[0], row[1]


def get_followup(db: Session, clerk_id: str, followup_id: UUID) -> FollowupItemView:
    prof = _require_profile(db, clerk_id)
    f, rec = _require_owned_followup(db, prof.id, followup_id)
    stale, notice = _mailbox_sync_status(db, prof.id)
    return _to_view(db, f, rec, stale=stale, sync_notice=notice)


def generate_draft(
    db: Session, clerk_id: str, followup_id: UUID, payload: FollowupDraftGenerateRequest
) -> FollowupDraftView:
    prof = _require_profile(db, clerk_id)
    f, rec = _require_owned_followup(db, prof.id, followup_id)
    suppressed, reason = is_followup_suppressed(
        outcome_stage=rec.outcome_stage,
        is_uncertain_submission=rec.is_uncertain_submission,
    )
    if suppressed:
        raise HTTPException(422, reason)

    facts = {
        "company_name": rec.company_name,
        "job_title": rec.job_title,
        "applied_date": rec.applied_at.strftime("%Y-%m-%d"),
        "stage": rec.outcome_stage,
    }
    subject = f"Following up: {rec.job_title} application at {rec.company_name}"
    body_text = (
        f"Hello {rec.company_name} Hiring Team,\n\n"
        f"I hope you are doing well. I am writing to follow up on my application for the "
        f"{rec.job_title} position submitted on {facts['applied_date']}. "
        f"I remain very interested in the role and would welcome the opportunity to share any "
        f"additional details that could support your review.\n\n"
        f"Thank you for your time and consideration.\n\nBest regards"
    )
    model_used = "deterministic-grounded"
    cost_usd: float | None = None

    try:
        from hirest_ai import LiteLLMAdapter, PromptRegistry

        tmpl = PromptRegistry.default().get("followup_draft", "v1")
        user_msg = tmpl.render(
            company_name=rec.company_name,
            job_title=rec.job_title,
            applied_date=facts["applied_date"],
            stage=rec.outcome_stage,
            note_context=(payload.extra_context or "").strip()[:300] or "None",
        )
        adapter = LiteLLMAdapter()
        res = adapter.complete(
            system_prompt=tmpl.system_prompt,
            user_prompt=user_msg,
            tier=tmpl.recommended_tier,
            max_tokens=320,
        )
        parsed = json.loads(res.text)
        if isinstance(parsed, dict) and parsed.get("subject") and parsed.get("body_text"):
            subject = str(parsed["subject"])[:255]
            body_text = str(parsed["body_text"])[:4000]
            model_used = res.model
            cost_usd = res.cost_usd
    except Exception as exc:  # noqa: BLE001 — fall back cleanly to grounded deterministic draft
        logging.getLogger(__name__).warning("Falling back to deterministic follow-up draft: %s", type(exc).__name__)

    draft = FollowupDraft(
        followup_id=f.id,
        profile_id=prof.id,
        subject=subject,
        body_text=body_text,
        grounding_facts_json=facts,
        model_used=model_used,
        cost_usd=cost_usd,
    )
    db.add(draft)
    db.flush()
    _emit_outbox(
        db,
        agg_id=str(f.id),
        event_type="followup.draft_created",
        payload={"profile_id": str(prof.id), "followup_id": str(f.id), "draft_id": str(draft.id)},
        idem_key=f"fu:draft:{draft.id}",
    )
    return _draft_to_view(draft)


def patch_draft(
    db: Session, clerk_id: str, followup_id: UUID, payload: FollowupDraftPatchRequest
) -> FollowupDraftView:
    prof = _require_profile(db, clerk_id)
    f, _ = _require_owned_followup(db, prof.id, followup_id)
    draft = db.scalar(
        select(FollowupDraft)
        .where(FollowupDraft.followup_id == f.id)
        .order_by(FollowupDraft.updated_at.desc())
    )
    if draft is None:
        draft = FollowupDraft(
            followup_id=f.id,
            profile_id=prof.id,
            subject=payload.subject.strip(),
            body_text=payload.body_text.strip(),
            model_used="manual",
            edited_by_user=True,
        )
        db.add(draft)
    else:
        draft.subject = payload.subject.strip()
        draft.body_text = payload.body_text.strip()
        draft.edited_by_user = True
    db.flush()
    return _draft_to_view(draft)


def mark_draft_copied(db: Session, clerk_id: str, followup_id: UUID) -> FollowupDraftView:
    """Record clipboard copy timestamp; never marks an email as sent."""
    prof = _require_profile(db, clerk_id)
    f, _ = _require_owned_followup(db, prof.id, followup_id)
    draft = db.scalar(
        select(FollowupDraft)
        .where(FollowupDraft.followup_id == f.id)
        .order_by(FollowupDraft.updated_at.desc())
    )
    if draft is None:
        raise HTTPException(404, "No draft available to copy.")
    draft.copied_at = datetime.now(UTC)
    db.flush()
    return _draft_to_view(draft)


def snooze_followup(
    db: Session, clerk_id: str, followup_id: UUID, payload: FollowupSnoozeRequest
) -> FollowupItemView:
    prof = _require_profile(db, clerk_id)
    f, rec = _require_owned_followup(db, prof.id, followup_id)
    until = datetime.now(UTC) + timedelta(days=payload.days)
    f.status = "snoozed"
    f.snoozed_until = until
    f.due_at = until
    db.flush()
    stale, notice = _mailbox_sync_status(db, prof.id)
    return _to_view(db, f, rec, stale=stale, sync_notice=notice)


def dismiss_followup(db: Session, clerk_id: str, followup_id: UUID) -> FollowupItemView:
    prof = _require_profile(db, clerk_id)
    f, rec = _require_owned_followup(db, prof.id, followup_id)
    f.status = "dismissed"
    db.flush()
    stale, notice = _mailbox_sync_status(db, prof.id)
    return _to_view(db, f, rec, stale=stale, sync_notice=notice)


def complete_followup(db: Session, clerk_id: str, followup_id: UUID) -> FollowupItemView:
    prof = _require_profile(db, clerk_id)
    f, rec = _require_owned_followup(db, prof.id, followup_id)
    f.status = "completed"
    f.completed_at = datetime.now(UTC)
    _emit_outbox(
        db,
        agg_id=str(f.id),
        event_type="followup.completed",
        payload={"profile_id": str(prof.id), "followup_id": str(f.id), "tracking_id": str(rec.id)},
        idem_key=f"fu:done:{f.id}:{int(f.completed_at.timestamp())}",
    )
    db.flush()
    stale, notice = _mailbox_sync_status(db, prof.id)
    return _to_view(db, f, rec, stale=stale, sync_notice=notice)
