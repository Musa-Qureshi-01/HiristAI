"""Career Analytics, Career Insights, CSV Export & Unified Dashboard service (TASK-09D)."""

from __future__ import annotations

import csv
import io
import logging
import statistics
from collections import Counter, defaultdict
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from hiristai_database.application_models import Application
from hiristai_database.integration_models import (
    IntegrationConnection,
    RecruitmentMessage,
    ResponseApplicationLink,
    ResponseClassification,
)
from hiristai_database.job_models import Job
from hiristai_database.matching_models import (
    CandidateEvidence,
    MatchEvaluation,
    Recommendation,
)
from hiristai_database.models import Profile
from hiristai_database.notification_models import (
    FollowupSchedule,
    JobAlertMatch,
    Notification,
)
from hiristai_database.resume_models import Resume, ResumeAssessment, ResumeVersion
from hiristai_database.tracking_models import (
    ApplicationTrackingRecord,
    Assessment,
    InterviewRound,
)
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..domain.metric_definitions import (
    METRIC_DEFINITION_VERSION,
    MIN_SAMPLE_SIZE,
    SUBSTANTIVE_RESPONSE_CATEGORIES,
    resolve_window,
    safe_csv_cell,
    safe_rate,
)
from ..infrastructure.cache import get_cached_json, make_cache_key, set_cached_json
from ..schemas import (
    ActivityBucket,
    AnalyticsOverviewResponse,
    ApplicationActivityResponse,
    ApplicationFunnelResponse,
    CareerInsightCard,
    CareerInsightsResponse,
    DimensionPerformanceItem,
    DimensionPerformanceResponse,
    FunnelStageItem,
    MetricValue,
    ResponseStatisticsResponse,
    ResumePerformanceItem,
    ResumePerformanceResponse,
    SkillInsightItem,
    SkillInsightsResponse,
    UnifiedDashboardOverview,
)

logger = logging.getLogger(__name__)


def _require_profile(db: Session, clerk_id: str) -> Profile:
    p = db.scalar(select(Profile).where(Profile.clerk_id == clerk_id))
    if p is None:
        raise HTTPException(404, "Candidate profile not found.")
    return p


def _mailbox_coverage_note(db: Session, profile_id: UUID) -> tuple[list[IntegrationConnection], str]:
    conns = list(
        db.scalars(
            select(IntegrationConnection).where(
                IntegrationConnection.profile_id == profile_id,
                IntegrationConnection.status != "disconnected",
            )
        )
    )
    if not conns:
        return [], "No external mailbox connected; response metrics reflect HiristAI-tracked updates only."
    if all(c.last_synced_at is None for c in conns):
        return conns, "Connected mailbox has not completed initial sync yet."
    return conns, ""


def _filtered_cohort(
    db: Session,
    profile_id: UUID,
    *,
    window: str = "30d",
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    source: str | None = None,
    employer: str | None = None,
    role: str | None = None,
    outcome_stage: str | None = None,
) -> tuple[list[ApplicationTrackingRecord], datetime | None, datetime, str]:
    start_dt, end_dt, label = resolve_window(window, start_date=start_date, end_date=end_date)
    stmt = select(ApplicationTrackingRecord).where(ApplicationTrackingRecord.profile_id == profile_id)
    if start_dt is not None:
        stmt = stmt.where(ApplicationTrackingRecord.applied_at >= start_dt)
    stmt = stmt.where(ApplicationTrackingRecord.applied_at <= end_dt)
    if source:
        stmt = stmt.where(ApplicationTrackingRecord.source_name.ilike(f"%{source.strip()}%"))
    if employer:
        stmt = stmt.where(ApplicationTrackingRecord.company_name.ilike(f"%{employer.strip()}%"))
    if role:
        stmt = stmt.where(ApplicationTrackingRecord.job_title.ilike(f"%{role.strip()}%"))
    if outcome_stage:
        stmt = stmt.where(ApplicationTrackingRecord.outcome_stage == outcome_stage)

    rows = list(db.scalars(stmt.order_by(ApplicationTrackingRecord.applied_at.desc())))
    return rows, start_dt, end_dt, label


def _cohort_signals(
    db: Session, cohort: list[ApplicationTrackingRecord]
) -> tuple[set[UUID], set[UUID], set[UUID]]:
    """Return distinct tracking IDs with (substantive_response, interview, assessment)."""
    if not cohort:
        return set(), set(), set()
    tids = [r.id for r in cohort]
    app_to_tid = {r.application_id: r.id for r in cohort if r.application_id is not None}

    iv_tids = set(db.scalars(select(InterviewRound.tracking_id).where(InterviewRound.tracking_id.in_(tids))).all())
    ass_tids = set(db.scalars(select(Assessment.tracking_id).where(Assessment.tracking_id.in_(tids))).all())

    resp_tids: set[UUID] = set()
    if app_to_tid:
        links = db.execute(
            select(ResponseApplicationLink.application_id, ResponseClassification.category)
            .join(ResponseClassification, ResponseClassification.id == ResponseApplicationLink.classification_id)
            .where(
                ResponseApplicationLink.application_id.in_(list(app_to_tid.keys())),
                ResponseApplicationLink.is_active.is_(True),
            )
        ).all()
        for app_id, cat in links:
            if cat in SUBSTANTIVE_RESPONSE_CATEGORIES and app_id in app_to_tid:
                resp_tids.add(app_to_tid[app_id])

    for r in cohort:
        if r.outcome_stage in ("UNDER_REVIEW", "SHORTLISTED", "ASSESSMENT", "INTERVIEW", "OFFER", "ACCEPTED", "DECLINED", "REJECTED"):
            resp_tids.add(r.id)
        if r.outcome_stage in ("INTERVIEW", "OFFER", "ACCEPTED", "DECLINED"):
            iv_tids.add(r.id)
        if r.outcome_stage == "ASSESSMENT":
            ass_tids.add(r.id)

    return resp_tids, iv_tids, ass_tids


def get_analytics_overview(
    db: Session,
    clerk_id: str,
    *,
    window: str = "30d",
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    source: str | None = None,
    employer: str | None = None,
    role: str | None = None,
    outcome_stage: str | None = None,
) -> AnalyticsOverviewResponse:
    prof = _require_profile(db, clerk_id)
    cache_key = make_cache_key(
        prof.id,
        "overview",
        {"w": window, "s": start_date, "e": end_date, "src": source, "emp": employer, "r": role, "o": outcome_stage},
        METRIC_DEFINITION_VERSION,
    )
    cached = get_cached_json(cache_key)
    if cached:
        return AnalyticsOverviewResponse.model_validate(cached)

    cohort, _, _, label = _filtered_cohort(
        db, prof.id, window=window, start_date=start_date, end_date=end_date, source=source, employer=employer, role=role, outcome_stage=outcome_stage
    )
    confirmed = [r for r in cohort if not r.is_uncertain_submission]
    uncertain_count = len(cohort) - len(confirmed)
    resp_tids, iv_tids, ass_tids = _cohort_signals(db, confirmed)

    verified_hirist = sum(1 for r in confirmed if r.provenance == "hirist_submitted")
    external = sum(1 for r in confirmed if r.provenance != "hirist_submitted")
    total_confirmed = len(confirmed)

    resp_num = sum(1 for r in confirmed if r.id in resp_tids)
    iv_num = sum(1 for r in confirmed if r.id in iv_tids)
    offer_num = sum(1 for r in confirmed if r.outcome_stage in ("OFFER", "ACCEPTED", "DECLINED"))

    r_val, r_insuff = safe_rate(resp_num, total_confirmed)
    i_val, i_insuff = safe_rate(iv_num, total_confirmed)
    o_val, o_insuff = safe_rate(offer_num, total_confirmed)

    _, sync_note = _mailbox_coverage_note(db, prof.id)
    out = AnalyticsOverviewResponse(
        metric_version=METRIC_DEFINITION_VERSION,
        window_label=label,
        generated_at=datetime.now(UTC),
        total_tracked_applications=total_confirmed,
        verified_hirist_submissions=verified_hirist,
        external_applications=external,
        uncertain_submissions_excluded=uncertain_count,
        awaiting_response=sum(1 for r in confirmed if r.outcome_stage == "APPLIED"),
        under_review=sum(1 for r in confirmed if r.outcome_stage == "UNDER_REVIEW"),
        shortlisted=sum(1 for r in confirmed if r.outcome_stage == "SHORTLISTED"),
        with_assessments=sum(1 for r in confirmed if r.id in ass_tids),
        with_interviews=iv_num,
        offers=offer_num,
        accepted_offers=sum(1 for r in confirmed if r.outcome_stage == "ACCEPTED"),
        rejections=sum(1 for r in confirmed if r.outcome_stage == "REJECTED"),
        withdrawals=sum(1 for r in confirmed if r.outcome_stage == "WITHDRAWN"),
        response_rate=MetricValue(value=r_val, numerator=resp_num, denominator=total_confirmed, insufficient_data=r_insuff),
        interview_rate=MetricValue(value=i_val, numerator=iv_num, denominator=total_confirmed, insufficient_data=i_insuff),
        offer_rate=MetricValue(value=o_val, numerator=offer_num, denominator=total_confirmed, insufficient_data=o_insuff),
        mailbox_sync_coverage_note=sync_note,
    )
    set_cached_json(cache_key, out.model_dump(mode="json"))
    return out


def get_application_funnel(
    db: Session,
    clerk_id: str,
    *,
    window: str = "30d",
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> ApplicationFunnelResponse:
    prof = _require_profile(db, clerk_id)
    cohort, _, _, label = _filtered_cohort(db, prof.id, window=window, start_date=start_date, end_date=end_date)
    confirmed = [r for r in cohort if not r.is_uncertain_submission]
    total = len(confirmed)
    resp_tids, iv_tids, _ = _cohort_signals(db, confirmed)

    stage_counts = [
        ("APPLIED", "Submitted Applications", total),
        ("RESPONDED", "Substantive Response", sum(1 for r in confirmed if r.id in resp_tids)),
        ("SHORTLISTED", "Shortlisted / Assessment", sum(1 for r in confirmed if r.outcome_stage in ("SHORTLISTED", "ASSESSMENT", "INTERVIEW", "OFFER", "ACCEPTED", "DECLINED"))),
        ("INTERVIEW", "Interviewed", sum(1 for r in confirmed if r.id in iv_tids)),
        ("OFFER", "Offers", sum(1 for r in confirmed if r.outcome_stage in ("OFFER", "ACCEPTED", "DECLINED"))),
    ]
    items = []
    for st, lbl, cnt in stage_counts:
        pct, _ = safe_rate(cnt, total)
        items.append(FunnelStageItem(stage=st, label=lbl, count=cnt, conversion_from_applied_pct=pct))

    return ApplicationFunnelResponse(
        metric_version=METRIC_DEFINITION_VERSION,
        window_label=label,
        total_cohort=total,
        stages=items,
        note="Counts distinct confirmed applications; applications skipping intermediate stages are not fabricated.",
    )


def get_application_activity(
    db: Session,
    clerk_id: str,
    *,
    window: str = "30d",
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> ApplicationActivityResponse:
    prof = _require_profile(db, clerk_id)
    cohort, start_dt, end_dt, label = _filtered_cohort(db, prof.id, window=window, start_date=start_date, end_date=end_date)
    confirmed = [r for r in cohort if not r.is_uncertain_submission]

    day_apps: Counter[str] = Counter()
    day_resps: Counter[str] = Counter()
    day_ivs: Counter[str] = Counter()

    for r in confirmed:
        day_apps[r.applied_at.astimezone(UTC).date().isoformat()] += 1

    msg_stmt = select(RecruitmentMessage.received_at).where(
        RecruitmentMessage.profile_id == prof.id,
        RecruitmentMessage.received_at <= end_dt,
    )
    if start_dt is not None:
        msg_stmt = msg_stmt.where(RecruitmentMessage.received_at >= start_dt)
    for dt in db.scalars(msg_stmt):
        day_resps[dt.astimezone(UTC).date().isoformat()] += 1

    iv_stmt = select(InterviewRound.starts_at).where(
        InterviewRound.profile_id == prof.id,
        InterviewRound.status != "cancelled",
        InterviewRound.starts_at <= end_dt,
    )
    if start_dt is not None:
        iv_stmt = iv_stmt.where(InterviewRound.starts_at >= start_dt)
    for dt in db.scalars(iv_stmt):
        day_ivs[dt.astimezone(UTC).date().isoformat()] += 1

    all_days = sorted(set(day_apps.keys()) | set(day_resps.keys()) | set(day_ivs.keys()))
    return ApplicationActivityResponse(
        window_label=label,
        buckets=[
            ActivityBucket(
                date=d,
                applications=day_apps[d],
                responses=day_resps[d],
                interviews=day_ivs[d],
            )
            for d in all_days
        ],
    )


def get_response_statistics(
    db: Session,
    clerk_id: str,
    *,
    window: str = "30d",
) -> ResponseStatisticsResponse:
    prof = _require_profile(db, clerk_id)
    start_dt, end_dt, label = resolve_window(window)

    stmt = (
        select(ResponseClassification, RecruitmentMessage.received_at, Application.created_at)
        .join(RecruitmentMessage, RecruitmentMessage.id == ResponseClassification.message_id)
        .outerjoin(
            ResponseApplicationLink,
            (ResponseApplicationLink.classification_id == ResponseClassification.id)
            & ResponseApplicationLink.is_active.is_(True),
        )
        .outerjoin(Application, Application.id == ResponseApplicationLink.application_id)
        .where(ResponseClassification.profile_id == prof.id, RecruitmentMessage.received_at <= end_dt)
    )
    if start_dt is not None:
        stmt = stmt.where(RecruitmentMessage.received_at >= start_dt)

    rows = db.execute(stmt).all()
    substantive = 0
    automated = 0
    cat_counts: Counter[str] = Counter()
    hours_list: list[float] = []
    buckets = {"<24h": 0, "1-3d": 0, "4-7d": 0, ">7d": 0}

    for cls_row, recv_at, app_created in rows:
        cat_counts[cls_row.category] += 1
        if cls_row.category in SUBSTANTIVE_RESPONSE_CATEGORIES:
            substantive += 1
            if app_created is not None:
                r_utc = recv_at if recv_at.tzinfo else recv_at.replace(tzinfo=UTC)
                a_utc = app_created if app_created.tzinfo else app_created.replace(tzinfo=UTC)
                hrs = max(0.0, (r_utc - a_utc).total_seconds() / 3600.0)
                hours_list.append(hrs)
                if hrs < 24:
                    buckets["<24h"] += 1
                elif hrs <= 72:
                    buckets["1-3d"] += 1
                elif hrs <= 168:
                    buckets["4-7d"] += 1
                else:
                    buckets[">7d"] += 1
        else:
            automated += 1

    _, sync_note = _mailbox_coverage_note(db, prof.id)
    return ResponseStatisticsResponse(
        window_label=label,
        substantive_responses=substantive,
        automated_acknowledgements=automated,
        avg_hours_to_first_response=round(statistics.mean(hours_list), 1) if hours_list else None,
        median_hours_to_first_response=round(statistics.median(hours_list), 1) if hours_list else None,
        distribution_buckets=buckets,
        category_counts=dict(cat_counts),
        sync_limitation_note=sync_note,
    )


def get_dimension_performance(
    db: Session,
    clerk_id: str,
    *,
    dimension: str,
    window: str = "30d",
) -> DimensionPerformanceResponse:
    prof = _require_profile(db, clerk_id)
    cohort, _, _, label = _filtered_cohort(db, prof.id, window=window)
    confirmed = [r for r in cohort if not r.is_uncertain_submission]
    resp_tids, iv_tids, _ = _cohort_signals(db, confirmed)

    groups: dict[str, list[ApplicationTrackingRecord]] = defaultdict(list)
    for r in confirmed:
        if dimension == "source":
            key = r.source_name or "Direct / Unknown"
        elif dimension == "role":
            key = r.job_title or "Unspecified Role"
        else:
            key = r.company_name or "Unknown Employer"
        groups[key].append(r)

    items: list[DimensionPerformanceItem] = []
    for key, recs in sorted(groups.items(), key=lambda kv: len(kv[1]), reverse=True)[:20]:
        n = len(recs)
        resps = sum(1 for r in recs if r.id in resp_tids)
        ivs = sum(1 for r in recs if r.id in iv_tids)
        offs = sum(1 for r in recs if r.outcome_stage in ("OFFER", "ACCEPTED", "DECLINED"))
        rr, insuff_r = safe_rate(resps, n, min_sample=MIN_SAMPLE_SIZE)
        ir, _ = safe_rate(ivs, n, min_sample=MIN_SAMPLE_SIZE)
        items.append(
            DimensionPerformanceItem(
                dimension_value=key,
                applications=n,
                responses=resps,
                interviews=ivs,
                offers=offs,
                response_rate_pct=rr,
                interview_rate_pct=ir,
                insufficient_sample=insuff_r,
            )
        )
    return DimensionPerformanceResponse(
        dimension=dimension,
        window_label=label,
        min_sample_size=MIN_SAMPLE_SIZE,
        items=items,
    )


def get_resume_performance(
    db: Session, clerk_id: str, *, window: str = "all"
) -> ResumePerformanceResponse:
    prof = _require_profile(db, clerk_id)
    cohort, _, _, label = _filtered_cohort(db, prof.id, window=window)
    confirmed = [r for r in cohort if not r.is_uncertain_submission and r.resume_version_id is not None]
    resp_tids, iv_tids, _ = _cohort_signals(db, confirmed)

    by_ver: dict[UUID, list[ApplicationTrackingRecord]] = defaultdict(list)
    for r in confirmed:
        if r.resume_version_id:
            by_ver[r.resume_version_id].append(r)

    items: list[ResumePerformanceItem] = []
    for rv_id, recs in by_ver.items():
        rv = db.get(ResumeVersion, rv_id)
        if rv is None:
            continue
        res_obj = db.get(Resume, rv.resume_id)
        assess = db.scalar(
            select(ResumeAssessment)
            .where(ResumeAssessment.resume_version_id == rv.id)
            .order_by(ResumeAssessment.created_at.desc())
        )
        n = len(recs)
        resps = sum(1 for r in recs if r.id in resp_tids)
        ivs = sum(1 for r in recs if r.id in iv_tids)
        offs = sum(1 for r in recs if r.outcome_stage in ("OFFER", "ACCEPTED", "DECLINED"))
        rr, insuff = safe_rate(resps, n, min_sample=MIN_SAMPLE_SIZE)
        items.append(
            ResumePerformanceItem(
                resume_version_id=rv.id,
                resume_title=res_obj.title if res_obj else "Resume",
                version_number=rv.version_number,
                applications_count=n,
                responses_count=resps,
                interviews_count=ivs,
                offers_count=offs,
                response_rate_pct=rr,
                ats_alignment_score=round(assess.overall_alignment, 1) if assess else None,
                parseability_score=round(assess.parseability_score, 1) if assess and assess.parseability_score is not None else None,
                insufficient_sample=insuff,
            )
        )
    items.sort(key=lambda x: x.applications_count, reverse=True)
    return ResumePerformanceResponse(window_label=label, items=items)


def get_skill_insights(db: Session, clerk_id: str) -> SkillInsightsResponse:
    prof = _require_profile(db, clerk_id)
    ev_rows = list(
        db.scalars(
            select(CandidateEvidence.canonical_key).where(
                CandidateEvidence.profile_id == prof.id,
                CandidateEvidence.removed.is_(False),
            )
        )
    )
    supported = {s.lower() for s in ev_rows if s}

    # Deduplicate jobs by canonical fingerprint
    jobs = list(db.scalars(select(Job).where(Job.status == "active").order_by(Job.first_seen_at.desc()).limit(250)))
    seen_fp: set[str] = set()
    demand: Counter[str] = Counter()
    for j in jobs:
        if j.fingerprint in seen_fp:
            continue
        seen_fp.add(j.fingerprint)
        for s in j.skills or []:
            if s:
                demand[str(s).strip()] += 1

    gaps_counter: Counter[str] = Counter()
    evals = list(db.scalars(select(MatchEvaluation).where(MatchEvaluation.profile_id == prof.id).limit(100)))
    for ev in evals:
        for g in ev.skill_gaps or []:
            if g:
                gaps_counter[str(g).strip()] += 1

    top_req = [
        SkillInsightItem(
            skill=sk,
            demand_count=cnt,
            supported_by_candidate=sk.lower() in supported,
            gap_count=gaps_counter.get(sk, 0),
        )
        for sk, cnt in demand.most_common(15)
    ]
    top_gaps = [
        SkillInsightItem(
            skill=sk,
            demand_count=demand.get(sk, 0),
            supported_by_candidate=sk.lower() in supported,
            gap_count=cnt,
        )
        for sk, cnt in gaps_counter.most_common(12)
    ]
    return SkillInsightsResponse(
        jobs_sampled=len(seen_fp),
        top_requested_skills=top_req,
        recurring_gaps=top_gaps,
        limitation_note="Aggregated from deduplicated HiristAI-discovered active jobs, not a global labor-market census.",
    )


def get_career_insights(
    db: Session, clerk_id: str, *, window: str = "30d", force_refresh: bool = False
) -> CareerInsightsResponse:
    prof = _require_profile(db, clerk_id)
    cache_key = make_cache_key(prof.id, "insights", {"w": window}, METRIC_DEFINITION_VERSION)
    if not force_refresh:
        cached = get_cached_json(cache_key)
        if cached:
            return CareerInsightsResponse.model_validate(cached)

    ov = get_analytics_overview(db, clerk_id, window=window)
    skills = get_skill_insights(db, clerk_id)

    deterministic_cards: list[CareerInsightCard] = []
    if ov.total_tracked_applications == 0:
        deterministic_cards.append(
            CareerInsightCard(
                category="activity",
                finding="No confirmed applications recorded in this period yet.",
                metric_reference="total_tracked_applications=0",
                observation_period=ov.window_label,
                sample_size=0,
                limitation="Requires confirmed applications to compute conversion rates.",
                suggested_action="Browse matched roles or log an external application in Tracker.",
                action_url="/jobs",
            )
        )
    else:
        rr_text = f"{ov.response_rate.value}%" if ov.response_rate.value is not None else "insufficient data"
        deterministic_cards.append(
            CareerInsightCard(
                category="conversion",
                finding=f"{ov.total_tracked_applications} confirmed applications with {rr_text} observed response rate ({ov.with_interviews} interviews).",
                metric_reference=f"response_rate={ov.response_rate.numerator}/{ov.response_rate.denominator}",
                observation_period=ov.window_label,
                sample_size=ov.total_tracked_applications,
                limitation=ov.mailbox_sync_coverage_note or "Correlation only; does not imply causation.",
                suggested_action="Review pending applications and follow-up queue.",
                action_url="/follow-ups",
            )
        )

    if ov.uncertain_submissions_excluded > 0:
        deterministic_cards.append(
            CareerInsightCard(
                category="attention",
                finding=f"{ov.uncertain_submissions_excluded} submission(s) have uncertain completion status and were excluded from verified metrics.",
                metric_reference=f"uncertain_submissions_excluded={ov.uncertain_submissions_excluded}",
                observation_period=ov.window_label,
                sample_size=ov.uncertain_submissions_excluded,
                limitation="External ATS receipt was not confirmed automatically.",
                suggested_action="Confirm or update submission status in Application Tracker.",
                action_url="/tracker",
            )
        )

    if skills.recurring_gaps:
        top_gap = skills.recurring_gaps[0]
        deterministic_cards.append(
            CareerInsightCard(
                category="skills",
                finding=f"'{top_gap.skill}' appears as a recurring skill gap across {top_gap.gap_count} evaluated matches.",
                metric_reference=f"skill_gap:{top_gap.skill}={top_gap.gap_count}",
                observation_period=ov.window_label,
                sample_size=top_gap.gap_count,
                limitation=skills.limitation_note,
                suggested_action="Add verified project/experience evidence in Resume Studio if applicable.",
                action_url="/resumes",
            )
        )

    ai_generated = False
    model_used = "deterministic"
    provider_status = "deterministic_summary"
    cards = deterministic_cards

    if force_refresh and ov.total_tracked_applications > 0:
        try:
            from hirest_ai import AIGateway

            class _AIInsightsOut(BaseModel):
                insights: list[CareerInsightCard]

            gw = AIGateway.from_env()
            res = gw.run_prompt(
                prompt_id="career_insight",
                version="v1",
                variables={
                    "window_label": ov.window_label,
                    "metrics_json": ov.model_dump_json(),
                },
                response_schema=_AIInsightsOut,
            )
            if res.parsed.insights:
                cards = res.parsed.insights[:5]
                ai_generated = True
                model_used = res.model
                provider_status = "ok"
        except Exception as exc:  # noqa: BLE001
            logger.warning("Career insights AI unavailable, keeping deterministic summary: %s", type(exc).__name__)
            provider_status = f"unavailable:{type(exc).__name__}"

    out = CareerInsightsResponse(
        generated_at=datetime.now(UTC),
        ai_generated=ai_generated,
        model_used=model_used,
        provider_status=provider_status,
        insights=cards,
    )
    set_cached_json(cache_key, out.model_dump(mode="json"), ttl_seconds=300)
    return out


def export_analytics_csv(
    db: Session,
    clerk_id: str,
    *,
    export_type: str = "applications",
    window: str = "30d",
) -> tuple[str, bytes]:
    prof = _require_profile(db, clerk_id)
    buf = io.StringIO()
    writer = csv.writer(buf)

    if export_type == "sources":
        res = get_dimension_performance(db, clerk_id, dimension="source", window=window)
        writer.writerow(["Source", "Applications", "Responses", "Interviews", "Offers", "ResponseRatePct", "InsufficientSample"])
        for it in res.items:
            writer.writerow([
                safe_csv_cell(it.dimension_value),
                it.applications,
                it.responses,
                it.interviews,
                it.offers,
                it.response_rate_pct if it.response_rate_pct is not None else "",
                it.insufficient_sample,
            ])
        return "hiristai-source-performance.csv", buf.getvalue().encode("utf-8")

    if export_type == "resumes":
        res = get_resume_performance(db, clerk_id, window=window)
        writer.writerow(["ResumeTitle", "Version", "Applications", "Responses", "Interviews", "Offers", "ResponseRatePct", "ATSAlignment"])
        for it in res.items:
            writer.writerow([
                safe_csv_cell(it.resume_title),
                it.version_number,
                it.applications_count,
                it.responses_count,
                it.interviews_count,
                it.offers_count,
                it.response_rate_pct if it.response_rate_pct is not None else "",
                it.ats_alignment_score if it.ats_alignment_score is not None else "",
            ])
        return "hiristai-resume-performance.csv", buf.getvalue().encode("utf-8")

    cohort, _, _, _ = _filtered_cohort(db, prof.id, window=window)
    writer.writerow(["Company", "JobTitle", "Provenance", "Source", "OutcomeStage", "AppliedAtUTC", "UncertainSubmission"])
    for r in cohort[:1000]:
        writer.writerow([
            safe_csv_cell(r.company_name),
            safe_csv_cell(r.job_title),
            safe_csv_cell(r.provenance),
            safe_csv_cell(r.source_name),
            safe_csv_cell(r.outcome_stage),
            r.applied_at.astimezone(UTC).isoformat(),
            r.is_uncertain_submission,
        ])
    return "hiristai-applications-analytics.csv", buf.getvalue().encode("utf-8")


def get_dashboard_overview(db: Session, clerk_id: str) -> UnifiedDashboardOverview:
    prof = _require_profile(db, clerk_id)
    now = datetime.now(UTC)

    recent_apps = list(
        db.scalars(
            select(ApplicationTrackingRecord)
            .where(ApplicationTrackingRecord.profile_id == prof.id)
            .order_by(ApplicationTrackingRecord.last_activity_at.desc())
            .limit(5)
        )
    )
    approvals_pending = int(
        db.scalar(
            select(func.count(Application.id)).where(
                Application.profile_id == prof.id,
                Application.status == "READY_FOR_REVIEW",
            )
        )
        or 0
    )
    unread_notifs = int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.profile_id == prof.id,
                Notification.archived_at.is_(None),
                Notification.read_at.is_(None),
            )
        )
        or 0
    )
    upcoming_ivs = list(
        db.scalars(
            select(InterviewRound)
            .where(
                InterviewRound.profile_id == prof.id,
                InterviewRound.status != "CANCELLED",
                InterviewRound.starts_at >= now,
            )
            .order_by(InterviewRound.starts_at.asc())
            .limit(4)
        )
    )
    pending_ass = list(
        db.scalars(
            select(Assessment)
            .where(
                Assessment.profile_id == prof.id,
                Assessment.status.in_(("pending", "in_progress", "PENDING", "IN_PROGRESS")),
            )
            .order_by(Assessment.deadline_at.asc())
            .limit(4)
        )
    )
    due_fu = int(
        db.scalar(
            select(func.count(FollowupSchedule.id)).where(
                FollowupSchedule.profile_id == prof.id,
                FollowupSchedule.status == "due",
            )
        )
        or 0
    )
    alert_matches = int(
        db.scalar(
            select(func.count(JobAlertMatch.id)).where(JobAlertMatch.profile_id == prof.id)
        )
        or 0
    )
    recs_count = int(
        db.scalar(
            select(func.count(Recommendation.id)).where(
                Recommendation.profile_id == prof.id,
                Recommendation.status == "active",
            )
        )
        or 0
    )
    conns, sync_note = _mailbox_coverage_note(db, prof.id)
    warnings: list[str] = []
    if sync_note:
        warnings.append(sync_note)
    for c in conns:
        if c.health_status in ("reauth_required", "error", "failed"):
            warnings.append(f"{c.provider} ({c.account_email}) requires attention: {c.health_status}.")

    ov = get_analytics_overview(db, clerk_id, window="30d")

    return UnifiedDashboardOverview(
        generated_at=now,
        recent_applications=[
            {
                "id": str(a.id),
                "company_name": a.company_name,
                "job_title": a.job_title,
                "outcome_stage": a.outcome_stage,
                "is_uncertain_submission": a.is_uncertain_submission,
            }
            for a in recent_apps
        ],
        approvals_pending_count=approvals_pending,
        unread_notifications_count=unread_notifs,
        upcoming_interviews=[
            {"id": str(i.id), "title": i.title, "starts_at": i.starts_at.isoformat()}
            for i in upcoming_ivs
        ],
        pending_assessments=[
            {
                "id": str(a.id),
                "title": a.title,
                "deadline_at": a.deadline_at.isoformat() if a.deadline_at else None,
            }
            for a in pending_ass
        ],
        due_followups_count=due_fu,
        recent_job_alerts_count=alert_matches,
        recommendations_count=recs_count,
        integration_health=[
            {
                "provider": c.provider,
                "account_email": c.account_email,
                "health_status": c.health_status,
            }
            for c in conns
        ],
        sync_warnings=warnings,
        career_summary={
            "total_30d": ov.total_tracked_applications,
            "response_rate_pct": ov.response_rate.value,
            "interview_rate_pct": ov.interview_rate.value,
            "offers_30d": ov.offers,
        },
    )
