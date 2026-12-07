"""Job Alert Intelligence service & staged evaluator (TASK-09C)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from hiristai_database.job_models import Job, OutboxEvent
from hiristai_database.matching_models import MatchEvaluation
from hiristai_database.models import Profile
from hiristai_database.notification_models import JobAlertMatch, JobAlertRule
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...notifications.application import notification_service as notif_svc
from ..domain.matching_policy import evaluate_job_against_filters
from ..schemas import (
    JobAlertCreateRequest,
    JobAlertFilters,
    JobAlertMatchView,
    JobAlertPatchRequest,
    JobAlertPreviewRequest,
    JobAlertPreviewResponse,
    JobAlertRuleView,
)

MAX_ALERTS_PER_CANDIDATE = 25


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
            aggregate_type="job_alert",
            aggregate_id=agg_id,
            event_type=event_type,
            payload=payload,
            idempotency_key=idem_key,
        )
    )


def _to_view(db: Session, rule: JobAlertRule) -> JobAlertRuleView:
    cnt = int(
        db.scalar(select(func.count(JobAlertMatch.id)).where(JobAlertMatch.alert_rule_id == rule.id))
        or 0
    )
    return JobAlertRuleView(
        id=rule.id,
        name=rule.name,
        mode=rule.mode,
        frequency=rule.frequency,
        filters=JobAlertFilters.model_validate(rule.filters_json or {}),
        min_match_score=rule.min_match_score,
        include_unknown_compensation=rule.include_unknown_compensation,
        max_posting_age_days=rule.max_posting_age_days,
        is_active=rule.is_active,
        match_count=cnt,
        last_evaluated_at=rule.last_evaluated_at,
        last_notified_at=rule.last_notified_at,
        created_at=rule.created_at,
    )


def _require_owned_rule(db: Session, profile_id: UUID, alert_id: UUID) -> JobAlertRule:
    rule = db.scalar(
        select(JobAlertRule).where(JobAlertRule.id == alert_id, JobAlertRule.profile_id == profile_id)
    )
    if rule is None:
        raise HTTPException(404, "Job alert not found.")
    return rule


def list_alerts(db: Session, clerk_id: str) -> list[JobAlertRuleView]:
    prof = _require_profile(db, clerk_id)
    rows = list(
        db.scalars(
            select(JobAlertRule)
            .where(JobAlertRule.profile_id == prof.id)
            .order_by(JobAlertRule.created_at.desc())
        )
    )
    return [_to_view(db, r) for r in rows]


def create_alert(db: Session, clerk_id: str, payload: JobAlertCreateRequest) -> JobAlertRuleView:
    prof = _require_profile(db, clerk_id)
    count = int(
        db.scalar(select(func.count(JobAlertRule.id)).where(JobAlertRule.profile_id == prof.id)) or 0
    )
    if count >= MAX_ALERTS_PER_CANDIDATE:
        raise HTTPException(429, f"Maximum of {MAX_ALERTS_PER_CANDIDATE} job alerts reached.")

    freq = payload.frequency if payload.frequency in ("immediate", "daily", "weekly", "paused") else "immediate"
    rule = JobAlertRule(
        profile_id=prof.id,
        name=payload.name.strip(),
        mode=payload.mode if payload.mode in ("search", "intelligent") else "intelligent",
        frequency=freq,
        filters_json=payload.filters.model_dump(),
        min_match_score=payload.min_match_score,
        include_unknown_compensation=payload.include_unknown_compensation,
        max_posting_age_days=payload.max_posting_age_days,
        is_active=freq != "paused",
    )
    db.add(rule)
    db.flush()
    _emit_outbox(
        db,
        agg_id=str(rule.id),
        event_type="job_alert.created",
        payload={"profile_id": str(prof.id), "alert_id": str(rule.id), "mode": rule.mode},
        idem_key=f"alert:created:{rule.id}",
    )
    return _to_view(db, rule)


def get_alert(db: Session, clerk_id: str, alert_id: UUID) -> JobAlertRuleView:
    prof = _require_profile(db, clerk_id)
    return _to_view(db, _require_owned_rule(db, prof.id, alert_id))


def patch_alert(
    db: Session, clerk_id: str, alert_id: UUID, payload: JobAlertPatchRequest
) -> JobAlertRuleView:
    prof = _require_profile(db, clerk_id)
    rule = _require_owned_rule(db, prof.id, alert_id)
    if payload.name is not None:
        rule.name = payload.name.strip()
    if payload.mode in ("search", "intelligent"):
        rule.mode = payload.mode
    if payload.frequency in ("immediate", "daily", "weekly", "paused"):
        rule.frequency = payload.frequency
        rule.is_active = payload.frequency != "paused"
    if payload.filters is not None:
        rule.filters_json = payload.filters.model_dump()
    if payload.min_match_score is not None:
        rule.min_match_score = payload.min_match_score
    if payload.include_unknown_compensation is not None:
        rule.include_unknown_compensation = payload.include_unknown_compensation
    if payload.max_posting_age_days is not None:
        rule.max_posting_age_days = payload.max_posting_age_days
    db.flush()
    return _to_view(db, rule)


def pause_alert(db: Session, clerk_id: str, alert_id: UUID) -> JobAlertRuleView:
    prof = _require_profile(db, clerk_id)
    rule = _require_owned_rule(db, prof.id, alert_id)
    rule.is_active = False
    rule.frequency = "paused"
    db.flush()
    return _to_view(db, rule)


def resume_alert(db: Session, clerk_id: str, alert_id: UUID) -> JobAlertRuleView:
    prof = _require_profile(db, clerk_id)
    rule = _require_owned_rule(db, prof.id, alert_id)
    rule.is_active = True
    if rule.frequency == "paused":
        rule.frequency = "immediate"
    db.flush()
    return _to_view(db, rule)


def delete_alert(db: Session, clerk_id: str, alert_id: UUID) -> dict[str, str]:
    prof = _require_profile(db, clerk_id)
    rule = _require_owned_rule(db, prof.id, alert_id)
    db.delete(rule)
    db.flush()
    return {"status": "deleted"}


def _cached_eval_map(db: Session, profile_id: UUID, job_ids: list[UUID]) -> dict[UUID, MatchEvaluation]:
    if not job_ids:
        return {}
    rows = list(
        db.scalars(
            select(MatchEvaluation)
            .where(MatchEvaluation.profile_id == profile_id, MatchEvaluation.job_id.in_(job_ids))
            .order_by(MatchEvaluation.created_at.desc())
        )
    )
    out: dict[UUID, MatchEvaluation] = {}
    for row in rows:
        out.setdefault(row.job_id, row)
    return out


def preview_alert(
    db: Session, clerk_id: str, payload: JobAlertPreviewRequest, *, limit: int = 20
) -> JobAlertPreviewResponse:
    prof = _require_profile(db, clerk_id)
    jobs = list(
        db.scalars(
            select(Job)
            .where(Job.status == "active")
            .order_by(Job.first_seen_at.desc())
            .limit(200)
        )
    )
    evals = _cached_eval_map(db, prof.id, [j.id for j in jobs])
    filters = payload.filters.model_dump()
    matches: list[JobAlertMatchView] = []
    seen_fp: set[str] = set()

    for job in jobs:
        if job.fingerprint in seen_fp:
            continue
        decision = evaluate_job_against_filters(
            job,
            filters=filters,
            include_unknown_compensation=payload.include_unknown_compensation,
            max_posting_age_days=payload.max_posting_age_days,
        )
        if not decision.matched:
            continue

        ev = evals.get(job.id)
        score = ev.overall_score if ev else None
        reasons = list(decision.reasons)
        if payload.mode == "intelligent":
            if ev and ev.eligibility_status == "ineligible":
                continue
            if payload.min_match_score > 0 and (score is None or score < payload.min_match_score):
                continue
            if score is not None:
                reasons.append(f"Match score {score:.0f}%")

        seen_fp.add(job.fingerprint)
        matches.append(
            JobAlertMatchView(
                job_id=job.id,
                title=job.title,
                company_name=job.company_name,
                location_raw=job.location_raw,
                remote_type=job.remote_type,
                posted_at=job.posted_at,
                first_seen_at=job.first_seen_at,
                match_score=score,
                reasons=reasons,
                compensation_unknown=decision.compensation_unknown,
                posting_age_unknown=decision.posting_age_unknown,
            )
        )
        if len(matches) >= limit:
            break

    return JobAlertPreviewResponse(total_matched=len(matches), items=matches)


def list_alert_matches(db: Session, clerk_id: str, alert_id: UUID) -> list[JobAlertMatchView]:
    prof = _require_profile(db, clerk_id)
    rule = _require_owned_rule(db, prof.id, alert_id)
    rows = db.execute(
        select(JobAlertMatch, Job)
        .join(Job, Job.id == JobAlertMatch.job_id)
        .where(JobAlertMatch.alert_rule_id == rule.id)
        .order_by(JobAlertMatch.created_at.desc())
        .limit(50)
    ).all()
    return [
        JobAlertMatchView(
            job_id=job.id,
            title=job.title,
            company_name=job.company_name,
            location_raw=job.location_raw,
            remote_type=job.remote_type,
            posted_at=job.posted_at,
            first_seen_at=job.first_seen_at,
            match_score=m.match_score,
            reasons=m.match_reasons_json or [],
            compensation_unknown=job.salary_min is None and job.salary_max is None,
            posting_age_unknown=job.posted_at is None,
            notified_at=m.notified_at,
        )
        for m, job in rows
    ]


def evaluate_jobs_for_alerts(
    db: Session, *, job_ids: list[UUID] | None = None, batch_limit: int = 100
) -> dict[str, int]:
    """Staged job-alert evaluation: indexed filter -> cached MatchEvaluation -> dedup -> notify."""
    job_stmt = select(Job).where(Job.status == "active").order_by(Job.first_seen_at.desc()).limit(batch_limit)
    if job_ids:
        job_stmt = select(Job).where(Job.status == "active", Job.id.in_(job_ids))
    jobs = list(db.scalars(job_stmt))
    if not jobs:
        return {"rules_evaluated": 0, "matches_created": 0, "notifications_created": 0}

    rules = list(
        db.scalars(
            select(JobAlertRule).where(
                JobAlertRule.is_active.is_(True),
                JobAlertRule.frequency != "paused",
            )
        )
    )
    now = datetime.now(UTC)
    matches_created = 0
    notifications_created = 0
    eval_cache: dict[UUID, dict[UUID, MatchEvaluation]] = {}
    notified_dedup_keys: set[str] = set()
    existing_pairs = set(
        db.execute(
            select(JobAlertMatch.alert_rule_id, JobAlertMatch.job_id).where(
                JobAlertMatch.job_id.in_([j.id for j in jobs])
            )
        ).all()
    )

    for rule in rules:
        if rule.profile_id not in eval_cache:
            eval_cache[rule.profile_id] = _cached_eval_map(db, rule.profile_id, [j.id for j in jobs])
        evals = eval_cache[rule.profile_id]
        rule.last_evaluated_at = now

        for job in jobs:
            decision = evaluate_job_against_filters(
                job,
                filters=rule.filters_json or {},
                include_unknown_compensation=rule.include_unknown_compensation,
                max_posting_age_days=rule.max_posting_age_days,
            )
            if not decision.matched:
                continue

            ev = evals.get(job.id)
            score = ev.overall_score if ev else None
            if rule.mode == "intelligent":
                if ev and ev.eligibility_status == "ineligible":
                    continue
                if rule.min_match_score > 0 and (score is None or score < rule.min_match_score):
                    continue

            if (rule.id, job.id) in existing_pairs:
                continue

            notif_id = None
            dedup_key = f"job_alert:{rule.profile_id}:{job.fingerprint}"
            if rule.frequency == "immediate" and dedup_key not in notified_dedup_keys:
                # Deduplicate across overlapping rules for the same canonical job fingerprint
                notif = notif_svc.create_notification(
                    db,
                    profile_id=rule.profile_id,
                    category="JOB_ALERT",
                    priority="normal",
                    title=f"New Job Match: {job.title} at {job.company_name}",
                    message="; ".join(decision.reasons[:3]),
                    dedup_key=dedup_key,
                    entity_type="job",
                    entity_id=str(job.id),
                    action_url="/jobs",
                    event_source="job_alert.match_detected",
                    send_email=True,
                )
                if notif is not None:
                    notif_id = notif.id
                    notified_dedup_keys.add(dedup_key)
                    notifications_created += 1
                    rule.last_notified_at = now

            match_row = JobAlertMatch(
                alert_rule_id=rule.id,
                job_id=job.id,
                profile_id=rule.profile_id,
                match_score=score,
                match_reasons_json=decision.reasons,
                notification_id=notif_id,
                notified_at=now if notif_id else None,
            )
            db.add(match_row)
            matches_created += 1

            _emit_outbox(
                db,
                agg_id=str(rule.id),
                event_type="job_alert.match_detected",
                payload={"profile_id": str(rule.profile_id), "alert_id": str(rule.id), "job_id": str(job.id)},
                idem_key=f"alert:match:{rule.id}:{job.id}",
            )

    db.flush()
    return {
        "rules_evaluated": len(rules),
        "matches_created": matches_created,
        "notifications_created": notifications_created,
    }
