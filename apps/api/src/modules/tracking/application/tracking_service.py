"""Application Tracker service & TASK-09A Response Intelligence consumer."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from hirest_integrations import is_safe_external_url
from hiristai_database.application_models import (
    Application,
    ApplicationDocument,
    ApplicationEvent,
)
from hiristai_database.integration_models import (
    RecruitmentMessage,
    ResponseApplicationLink,
    ResponseClassification,
)
from hiristai_database.job_models import Job, OutboxEvent
from hiristai_database.models import Profile
from hiristai_database.tracking_models import (
    ApplicationNote,
    ApplicationTrackingRecord,
    Assessment,
    CareerEvent,
    InterviewRound,
    RecruitmentOutcomeEvent,
)
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..domain.transition_policy import (
    RESPONSE_CATEGORY_TO_STAGE,
    assert_candidate_transition,
    can_auto_transition,
)
from ..schemas import (
    ExternalApplicationCreate,
    NoteCreateRequest,
    NoteView,
    StageTransitionRequest,
    TimelineEntryView,
    TrackingDetailView,
    TrackingListItem,
    TrackingListResponse,
    TrackingPatchRequest,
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
            aggregate_type="application_tracking",
            aggregate_id=agg_id,
            event_type=event_type,
            payload={"schema_version": "1.0", **payload},
            idempotency_key=idem_key,
        )
    )


def sync_hirist_applications_into_tracker(db: Session, profile_id: UUID) -> None:
    """Ensure SUBMITTED and SUBMISSION_UNCERTAIN TASK-08 applications have tracking records."""
    apps = list(
        db.scalars(
            select(Application).where(
                Application.profile_id == profile_id,
                Application.status.in_(("SUBMITTED", "SUBMISSION_UNCERTAIN")),
            )
        )
    )
    for app in apps:
        existing = db.scalar(
            select(ApplicationTrackingRecord).where(ApplicationTrackingRecord.application_id == app.id)
        )
        if existing is not None:
            existing.is_uncertain_submission = app.status == "SUBMISSION_UNCERTAIN"
            continue

        job = db.get(Job, app.job_id)
        resume_ver_id = None
        cl_id = None
        if app.current_version_id:
            docs = list(
                db.scalars(
                    select(ApplicationDocument).where(
                        ApplicationDocument.application_version_id == app.current_version_id
                    )
                )
            )
            for d in docs:
                if d.document_type == "resume":
                    resume_ver_id = d.resume_version_id
                elif d.document_type == "cover_letter":
                    cl_id = d.resume_version_id

        rec = ApplicationTrackingRecord(
            profile_id=profile_id,
            application_id=app.id,
            job_id=app.job_id,
            provenance="hirist_submitted",
            company_name=job.company_name if job else "Employer",
            job_title=job.title if job else "Role",
            location=job.location if job and hasattr(job, "location") and job.location else "",
            source_url=app.destination_url,
            source_name=f"HiristAI ({app.ats_platform})",
            outcome_stage="APPLIED",
            applied_at=app.updated_at or app.created_at,
            last_activity_at=app.updated_at or app.created_at,
            resume_version_id=resume_ver_id,
            cover_letter_id=cl_id,
            is_uncertain_submission=(app.status == "SUBMISSION_UNCERTAIN"),
        )
        db.add(rec)
        db.flush()
        db.add(
            RecruitmentOutcomeEvent(
                tracking_id=rec.id,
                from_stage=None,
                to_stage="APPLIED",
                actor_type="system",
                detail=(
                    "Tracked from HiristAI (submission unconfirmed — candidate confirmation recommended)."
                    if rec.is_uncertain_submission
                    else "Tracked automatically from verified HiristAI submission."
                ),
            )
        )
        _emit_outbox(
            db,
            agg_id=str(rec.id),
            event_type="application.tracking_created",
            payload={"profile_id": str(profile_id), "tracking_id": str(rec.id), "provenance": rec.provenance},
            idem_key=f"track:created:{rec.id}",
        )
    db.flush()


def _to_item(db: Session, rec: ApplicationTrackingRecord) -> TrackingListItem:
    int_cnt = int(
        db.scalar(
            select(func.count(InterviewRound.id)).where(
                InterviewRound.tracking_id == rec.id,
                InterviewRound.status.in_(("PROPOSED", "SCHEDULED", "RESCHEDULED")),
            )
        )
        or 0
    )
    ass_cnt = int(
        db.scalar(
            select(func.count(Assessment.id)).where(
                Assessment.tracking_id == rec.id,
                Assessment.status.in_(("PENDING", "IN_PROGRESS")),
            )
        )
        or 0
    )
    needs_conf = bool(
        db.scalar(
            select(InterviewRound.id).where(
                InterviewRound.tracking_id == rec.id,
                InterviewRound.needs_confirmation.is_(True),
            )
        )
    )
    return TrackingListItem(
        id=rec.id,
        application_id=rec.application_id,
        job_id=rec.job_id,
        provenance=rec.provenance,
        company_name=rec.company_name,
        job_title=rec.job_title,
        location=rec.location,
        source_url=rec.source_url,
        source_name=rec.source_name,
        outcome_stage=rec.outcome_stage,
        applied_at=rec.applied_at,
        last_activity_at=rec.last_activity_at,
        resume_version_id=rec.resume_version_id,
        cover_letter_id=rec.cover_letter_id,
        version_lock=rec.version_lock,
        is_uncertain_submission=rec.is_uncertain_submission,
        upcoming_interview_count=int_cnt,
        pending_assessment_count=ass_cnt,
        needs_attention=rec.is_uncertain_submission or needs_conf,
    )


def list_tracked_applications(
    db: Session,
    clerk_id: str,
    *,
    stage: str | None = None,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> TrackingListResponse:
    profile = _require_profile(db, clerk_id)
    sync_hirist_applications_into_tracker(db, profile.id)

    stmt = select(ApplicationTrackingRecord).where(ApplicationTrackingRecord.profile_id == profile.id)
    if stage:
        stmt = stmt.where(ApplicationTrackingRecord.outcome_stage == stage)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                ApplicationTrackingRecord.company_name.ilike(like),
                ApplicationTrackingRecord.job_title.ilike(like),
            )
        )
    rows = list(
        db.scalars(
            stmt.order_by(ApplicationTrackingRecord.last_activity_at.desc())
            .offset(offset)
            .limit(min(limit, 100))
        )
    )
    total = int(
        db.scalar(
            select(func.count(ApplicationTrackingRecord.id)).where(
                ApplicationTrackingRecord.profile_id == profile.id
            )
        )
        or 0
    )
    return TrackingListResponse(items=[_to_item(db, r) for r in rows], total=total)


def create_external_application(
    db: Session, clerk_id: str, payload: ExternalApplicationCreate
) -> TrackingListItem:
    profile = _require_profile(db, clerk_id)
    assert_candidate_transition("APPLIED", payload.outcome_stage)

    if payload.source_url.strip() and not is_safe_external_url(payload.source_url):
        raise HTTPException(422, "Invalid or unsafe external job URL.")

    if not payload.allow_duplicate:
        dup = db.scalar(
            select(ApplicationTrackingRecord).where(
                ApplicationTrackingRecord.profile_id == profile.id,
                or_(
                    (
                        func.lower(ApplicationTrackingRecord.company_name) == payload.company_name.strip().lower()
                    )
                    & (func.lower(ApplicationTrackingRecord.job_title) == payload.job_title.strip().lower()),
                    (ApplicationTrackingRecord.source_url == payload.source_url.strip())
                    if payload.source_url.strip()
                    else False,
                ),
            )
        )
        if dup is not None:
            raise HTTPException(
                409,
                f"Potential duplicate tracked application found for {dup.company_name} — {dup.job_title} ({dup.id}). Pass allow_duplicate=true to track separately.",
            )

    now = datetime.now(UTC)
    rec = ApplicationTrackingRecord(
        profile_id=profile.id,
        application_id=None,
        job_id=payload.job_id,
        provenance="candidate_external",
        company_name=payload.company_name.strip(),
        job_title=payload.job_title.strip(),
        location=payload.location.strip(),
        source_url=payload.source_url.strip(),
        source_name=payload.source_name.strip() or "External",
        outcome_stage=payload.outcome_stage,
        applied_at=payload.applied_at or now,
        last_activity_at=now,
        resume_version_id=payload.resume_version_id,
        cover_letter_id=payload.cover_letter_id,
    )
    db.add(rec)
    db.flush()
    db.add(
        RecruitmentOutcomeEvent(
            tracking_id=rec.id,
            from_stage=None,
            to_stage=rec.outcome_stage,
            actor_type="candidate",
            detail="Candidate added external application record.",
        )
    )
    if payload.notes.strip():
        db.add(ApplicationNote(tracking_id=rec.id, profile_id=profile.id, content=payload.notes.strip()))
    _emit_outbox(
        db,
        agg_id=str(rec.id),
        event_type="application.tracking_created",
        payload={"profile_id": str(profile.id), "tracking_id": str(rec.id), "provenance": "candidate_external"},
        idem_key=f"track:created:{rec.id}",
    )
    db.flush()
    return _to_item(db, rec)


def _require_owned_record(db: Session, profile_id: UUID, tracking_id: UUID) -> ApplicationTrackingRecord:
    rec = db.scalar(
        select(ApplicationTrackingRecord).where(
            ApplicationTrackingRecord.id == tracking_id,
            ApplicationTrackingRecord.profile_id == profile_id,
        )
    )
    if rec is None:
        raise HTTPException(404, "Tracked application not found.")
    return rec


def patch_tracked_application(
    db: Session, clerk_id: str, tracking_id: UUID, payload: TrackingPatchRequest
) -> TrackingListItem:
    profile = _require_profile(db, clerk_id)
    rec = _require_owned_record(db, profile.id, tracking_id)
    if payload.company_name is not None:
        rec.company_name = payload.company_name.strip()
    if payload.job_title is not None:
        rec.job_title = payload.job_title.strip()
    if payload.location is not None:
        rec.location = payload.location.strip()
    if payload.source_url is not None:
        if payload.source_url.strip() and not is_safe_external_url(payload.source_url):
            raise HTTPException(422, "Invalid or unsafe URL.")
        rec.source_url = payload.source_url.strip()
    if payload.confirm_external_completion and rec.is_uncertain_submission:
        rec.is_uncertain_submission = False
        db.add(
            RecruitmentOutcomeEvent(
                tracking_id=rec.id,
                from_stage=rec.outcome_stage,
                to_stage=rec.outcome_stage,
                actor_type="candidate",
                detail="Candidate confirmed external submission completion (original execution remained unconfirmed).",
            )
        )
    rec.version_lock += 1
    rec.last_activity_at = datetime.now(UTC)
    db.flush()
    return _to_item(db, rec)


def transition_stage(
    db: Session, clerk_id: str, tracking_id: UUID, payload: StageTransitionRequest
) -> TrackingListItem:
    profile = _require_profile(db, clerk_id)
    rec = _require_owned_record(db, profile.id, tracking_id)
    if payload.expected_version is not None and rec.version_lock != payload.expected_version:
        raise HTTPException(409, "Version conflict: application was updated concurrently.")
    assert_candidate_transition(rec.outcome_stage, payload.to_stage)

    prev = rec.outcome_stage
    rec.outcome_stage = payload.to_stage
    rec.version_lock += 1
    rec.last_activity_at = datetime.now(UTC)

    db.add(
        RecruitmentOutcomeEvent(
            tracking_id=rec.id,
            from_stage=prev,
            to_stage=payload.to_stage,
            actor_type="candidate",
            detail=payload.detail or f"Candidate moved stage from {prev} to {payload.to_stage}.",
        )
    )
    _emit_outbox(
        db,
        agg_id=str(rec.id),
        event_type="application.outcome_changed",
        payload={
            "profile_id": str(profile.id),
            "tracking_id": str(rec.id),
            "from_stage": prev,
            "to_stage": payload.to_stage,
        },
        idem_key=f"track:outcome:{rec.id}:v{rec.version_lock}",
    )
    db.flush()
    return _to_item(db, rec)


def add_note(db: Session, clerk_id: str, tracking_id: UUID, payload: NoteCreateRequest) -> NoteView:
    profile = _require_profile(db, clerk_id)
    rec = _require_owned_record(db, profile.id, tracking_id)
    note = ApplicationNote(tracking_id=rec.id, profile_id=profile.id, content=payload.content.strip())
    db.add(note)
    rec.last_activity_at = datetime.now(UTC)
    db.flush()
    return NoteView(id=note.id, content=note.content, created_at=note.created_at, updated_at=note.updated_at)


def get_tracking_detail(db: Session, clerk_id: str, tracking_id: UUID) -> TrackingDetailView:
    profile = _require_profile(db, clerk_id)
    rec = _require_owned_record(db, profile.id, tracking_id)
    base = _to_item(db, rec)

    notes = [
        NoteView(id=n.id, content=n.content, created_at=n.created_at, updated_at=n.updated_at)
        for n in db.scalars(
            select(ApplicationNote)
            .where(ApplicationNote.tracking_id == rec.id)
            .order_by(ApplicationNote.created_at.desc())
        )
    ]

    interviews = [
        {
            "id": str(iv.id),
            "round_number": iv.round_number,
            "interview_type": iv.interview_type,
            "title": iv.title,
            "starts_at": iv.starts_at.isoformat(),
            "ends_at": iv.ends_at.isoformat(),
            "original_timezone": iv.original_timezone,
            "status": iv.status,
            "meeting_url": iv.meeting_url,
            "needs_confirmation": iv.needs_confirmation,
        }
        for iv in db.scalars(
            select(InterviewRound).where(InterviewRound.tracking_id == rec.id).order_by(InterviewRound.starts_at.asc())
        )
    ]

    assessments = [
        {
            "id": str(a.id),
            "assessment_type": a.assessment_type,
            "title": a.title,
            "deadline_at": a.deadline_at.isoformat() if a.deadline_at else None,
            "status": a.status,
            "assessment_url": a.assessment_url,
        }
        for a in db.scalars(
            select(Assessment).where(Assessment.tracking_id == rec.id).order_by(Assessment.created_at.desc())
        )
    ]

    responses: list[dict] = []
    if rec.application_id is not None:
        links = list(
            db.scalars(
                select(ResponseApplicationLink).where(
                    ResponseApplicationLink.application_id == rec.application_id,
                    ResponseApplicationLink.is_active.is_(True),
                )
            )
        )
        for lk in links:
            cls_row = db.get(ResponseClassification, lk.classification_id)
            msg = db.get(RecruitmentMessage, cls_row.message_id) if cls_row else None
            if cls_row and msg:
                responses.append(
                    {
                        "classification_id": str(cls_row.id),
                        "category": cls_row.category,
                        "subject": msg.subject,
                        "sender_email": msg.sender_email,
                        "received_at": msg.received_at.isoformat(),
                        "confidence": cls_row.confidence,
                    }
                )

    timeline: list[TimelineEntryView] = []
    for ev in db.scalars(
        select(RecruitmentOutcomeEvent)
        .where(RecruitmentOutcomeEvent.tracking_id == rec.id)
        .order_by(RecruitmentOutcomeEvent.created_at.desc())
    ):
        timeline.append(
            TimelineEntryView(
                id=f"out-{ev.id}",
                event_type="outcome_change",
                actor_type=ev.actor_type,
                title=f"Stage: {ev.to_stage}",
                detail=ev.detail,
                created_at=ev.created_at,
            )
        )
    if rec.application_id is not None:
        for aev in db.scalars(
            select(ApplicationEvent)
            .where(ApplicationEvent.application_id == rec.application_id)
            .order_by(ApplicationEvent.created_at.desc())
        ):
            timeline.append(
                TimelineEntryView(
                    id=f"app-{aev.id}",
                    event_type="execution_event",
                    actor_type="system",
                    title=f"Execution: {aev.to_status}",
                    detail=aev.detail,
                    created_at=aev.created_at,
                )
            )
    timeline.sort(key=lambda t: t.created_at, reverse=True)

    return TrackingDetailView(
        **base.model_dump(),
        notes=notes,
        timeline=timeline,
        interviews=interviews,
        assessments=assessments,
        responses=responses,
    )


def consume_linked_response(db: Session, *, classification_id: UUID) -> str:
    """Idempotently update tracker & propose interview/assessment from TASK-09A response."""
    cls_row = db.get(ResponseClassification, classification_id)
    if cls_row is None:
        return "missing_classification"
    link = db.scalar(
        select(ResponseApplicationLink).where(
            ResponseApplicationLink.classification_id == cls_row.id,
            ResponseApplicationLink.is_active.is_(True),
        )
    )
    if link is None:
        return "unlinked"

    app = db.get(Application, link.application_id)
    if app is None:
        return "missing_application"

    sync_hirist_applications_into_tracker(db, app.profile_id)
    rec = db.scalar(select(ApplicationTrackingRecord).where(ApplicationTrackingRecord.application_id == app.id))
    if rec is None:
        return "missing_tracking_record"

    # Idempotency check
    already = db.scalar(
        select(RecruitmentOutcomeEvent.id).where(
            RecruitmentOutcomeEvent.tracking_id == rec.id,
            RecruitmentOutcomeEvent.source_classification_id == cls_row.id,
        )
    )
    if already is not None:
        return "already_processed"

    proposed = RESPONSE_CATEGORY_TO_STAGE.get(cls_row.category)
    if proposed:
        allowed, reason = can_auto_transition(rec.outcome_stage, proposed)
        if allowed and cls_row.confidence >= 0.78:
            prev = rec.outcome_stage
            rec.outcome_stage = proposed
            rec.version_lock += 1
            rec.last_activity_at = datetime.now(UTC)
            db.add(
                RecruitmentOutcomeEvent(
                    tracking_id=rec.id,
                    from_stage=prev,
                    to_stage=proposed,
                    actor_type="employer_response",
                    source_classification_id=cls_row.id,
                    detail=f"Updated from {cls_row.category} email ({int(cls_row.confidence * 100)}% confidence).",
                )
            )
            _emit_outbox(
                db,
                agg_id=str(rec.id),
                event_type="application.outcome_changed",
                payload={"profile_id": str(rec.profile_id), "tracking_id": str(rec.id), "to_stage": proposed},
                idem_key=f"track:resp_outcome:{rec.id}:{cls_row.id}",
            )
        elif reason and cls_row.category in ("offer", "rejection", "interview_invite"):
            _emit_outbox(
                db,
                agg_id=str(rec.id),
                event_type="application.outcome_review_required",
                payload={"profile_id": str(rec.profile_id), "tracking_id": str(rec.id), "reason": reason},
                idem_key=f"track:review:{rec.id}:{cls_row.id}",
            )

    # Propose interview or assessment from genuine classified invitations/deadlines
    if cls_row.category in ("interview_invite", "interview_reschedule"):
        existing_iv = db.scalar(
            select(InterviewRound).where(InterviewRound.source_classification_id == cls_row.id)
        )
        if existing_iv is None:
            start = cls_row.interview_at or (datetime.now(UTC) + timedelta(days=2))
            needs_conf = cls_row.interview_at is None or not cls_row.interview_timezone
            iv = InterviewRound(
                tracking_id=rec.id,
                profile_id=rec.profile_id,
                round_number=1,
                interview_type="interview",
                title=f"Interview — {rec.company_name} ({rec.job_title})",
                starts_at=start,
                ends_at=start + timedelta(minutes=45),
                original_timezone=cls_row.interview_timezone or "UTC",
                status="PROPOSED",
                meeting_url=cls_row.meeting_url if is_safe_external_url(cls_row.meeting_url) else "",
                source_classification_id=cls_row.id,
                needs_confirmation=needs_conf,
            )
            db.add(iv)
            db.flush()
            db.add(
                CareerEvent(
                    profile_id=rec.profile_id,
                    tracking_id=rec.id,
                    interview_id=iv.id,
                    event_type="interview",
                    title=iv.title,
                    starts_at=iv.starts_at,
                    ends_at=iv.ends_at,
                    original_timezone=iv.original_timezone,
                    meeting_url=iv.meeting_url,
                    status="PROPOSED",
                )
            )
            _emit_outbox(
                db,
                agg_id=str(iv.id),
                event_type="interview.proposed",
                payload={"profile_id": str(rec.profile_id), "interview_id": str(iv.id)},
                idem_key=f"iv:proposed:{iv.id}",
            )
    elif cls_row.category == "assessment":
        existing_ass = db.scalar(
            select(Assessment).where(Assessment.source_message_id == cls_row.message_id)
        )
        if existing_ass is None:
            ass = Assessment(
                tracking_id=rec.id,
                profile_id=rec.profile_id,
                assessment_type="technical",
                title=f"Assessment — {rec.company_name} ({rec.job_title})",
                deadline_at=cls_row.deadline_at,
                original_timezone=cls_row.interview_timezone or "UTC",
                instructions=cls_row.requested_action,
                status="PENDING",
                source_message_id=cls_row.message_id,
            )
            db.add(ass)
            db.flush()
            _emit_outbox(
                db,
                agg_id=str(ass.id),
                event_type="assessment.created",
                payload={"profile_id": str(rec.profile_id), "assessment_id": str(ass.id)},
                idem_key=f"ass:created:{ass.id}",
            )

    db.flush()
    return "processed"
