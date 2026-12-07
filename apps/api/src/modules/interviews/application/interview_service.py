"""Interview rounds & assessments service (TASK-09B)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from hirest_integrations import is_safe_external_url
from hiristai_database.job_models import OutboxEvent
from hiristai_database.models import Profile
from hiristai_database.tracking_models import (
    ApplicationTrackingRecord,
    Assessment,
    CareerEvent,
    InterviewRound,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..schemas import (
    AssessmentCreateRequest,
    AssessmentPatchRequest,
    AssessmentView,
    InterviewCreateRequest,
    InterviewPatchRequest,
    InterviewView,
)

_VALID_INTERVIEW_STATUSES = {"PROPOSED", "SCHEDULED", "RESCHEDULED", "COMPLETED", "CANCELLED", "NO_SHOW"}
_VALID_ASSESSMENT_STATUSES = {"PENDING", "IN_PROGRESS", "COMPLETED", "EXPIRED", "CANCELLED"}


def _require_profile(db: Session, clerk_id: str) -> Profile:
    p = db.scalar(select(Profile).where(Profile.clerk_id == clerk_id))
    if p is None:
        raise HTTPException(404, "Candidate profile not found.")
    return p


def _validate_tz(tz_name: str) -> str:
    try:
        ZoneInfo(tz_name)
        return tz_name
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(422, f"Invalid IANA timezone '{tz_name}'.") from exc


def _emit(db: Session, *, agg_type: str, agg_id: str, event_type: str, payload: dict, idem_key: str) -> None:
    if db.scalar(select(OutboxEvent.id).where(OutboxEvent.idempotency_key == idem_key)) is not None:
        return
    db.add(
        OutboxEvent(
            aggregate_type=agg_type,
            aggregate_id=agg_id,
            event_type=event_type,
            payload={"schema_version": "1.0", **payload},
            idempotency_key=idem_key,
        )
    )


def _iv_to_view(db: Session, iv: InterviewRound) -> InterviewView:
    rec = db.get(ApplicationTrackingRecord, iv.tracking_id)
    return InterviewView(
        id=iv.id,
        tracking_id=iv.tracking_id,
        company_name=rec.company_name if rec else "",
        job_title=rec.job_title if rec else "",
        round_number=iv.round_number,
        interview_type=iv.interview_type,
        title=iv.title,
        starts_at=iv.starts_at,
        ends_at=iv.ends_at,
        original_timezone=iv.original_timezone,
        status=iv.status,
        meeting_platform=iv.meeting_platform,
        meeting_url=iv.meeting_url,
        location=iv.location,
        interviewer_info=iv.interviewer_info,
        prep_notes=iv.prep_notes,
        needs_confirmation=iv.needs_confirmation,
    )


def _ass_to_view(db: Session, ass: Assessment) -> AssessmentView:
    rec = db.get(ApplicationTrackingRecord, ass.tracking_id)
    return AssessmentView(
        id=ass.id,
        tracking_id=ass.tracking_id,
        company_name=rec.company_name if rec else "",
        job_title=rec.job_title if rec else "",
        assessment_type=ass.assessment_type,
        title=ass.title,
        assigned_at=ass.assigned_at,
        deadline_at=ass.deadline_at,
        original_timezone=ass.original_timezone,
        assessment_url=ass.assessment_url,
        instructions=ass.instructions,
        notes=ass.notes,
        status=ass.status,
    )


def list_interviews(db: Session, clerk_id: str) -> list[InterviewView]:
    profile = _require_profile(db, clerk_id)
    rows = list(
        db.scalars(
            select(InterviewRound)
            .where(InterviewRound.profile_id == profile.id)
            .order_by(InterviewRound.starts_at.asc())
        )
    )
    return [_iv_to_view(db, r) for r in rows]


def create_interview(db: Session, clerk_id: str, payload: InterviewCreateRequest) -> InterviewView:
    profile = _require_profile(db, clerk_id)
    rec = db.scalar(
        select(ApplicationTrackingRecord).where(
            ApplicationTrackingRecord.id == payload.tracking_id,
            ApplicationTrackingRecord.profile_id == profile.id,
        )
    )
    if rec is None:
        raise HTTPException(404, "Tracked application not found.")
    tz = _validate_tz(payload.original_timezone)
    if payload.ends_at <= payload.starts_at:
        raise HTTPException(422, "Interview end time must be after start time.")
    if payload.meeting_url.strip() and not is_safe_external_url(payload.meeting_url):
        raise HTTPException(422, "Unsafe meeting URL.")

    iv = InterviewRound(
        tracking_id=rec.id,
        profile_id=profile.id,
        round_number=payload.round_number,
        interview_type=payload.interview_type,
        title=payload.title.strip(),
        starts_at=payload.starts_at.astimezone(UTC),
        ends_at=payload.ends_at.astimezone(UTC),
        original_timezone=tz,
        status="SCHEDULED",
        meeting_platform=payload.meeting_platform,
        meeting_url=payload.meeting_url.strip(),
        location=payload.location.strip(),
        interviewer_info=payload.interviewer_info.strip(),
        prep_notes=payload.prep_notes.strip(),
        needs_confirmation=False,
    )
    db.add(iv)
    db.flush()

    db.add(
        CareerEvent(
            profile_id=profile.id,
            tracking_id=rec.id,
            interview_id=iv.id,
            event_type="interview",
            title=iv.title,
            starts_at=iv.starts_at,
            ends_at=iv.ends_at,
            original_timezone=tz,
            location=iv.location,
            meeting_url=iv.meeting_url,
            status="CONFIRMED",
        )
    )
    _emit(
        db,
        agg_type="interview",
        agg_id=str(iv.id),
        event_type="interview.scheduled",
        payload={"profile_id": str(profile.id), "interview_id": str(iv.id), "tracking_id": str(rec.id)},
        idem_key=f"iv:scheduled:{iv.id}",
    )
    from ...scheduling.application import reminder_service as rem_svc

    rem_svc.schedule_entity_reminders(
        db,
        profile_id=profile.id,
        entity_type="interview",
        entity_id=str(iv.id),
        entity_version=1,
        title=f"{rec.company_name}: {iv.title}",
        starts_at=iv.starts_at,
        action_url="/interviews",
    )
    db.flush()
    return _iv_to_view(db, iv)


def update_interview(db: Session, clerk_id: str, interview_id: UUID, payload: InterviewPatchRequest) -> InterviewView:
    profile = _require_profile(db, clerk_id)
    iv = db.scalar(
        select(InterviewRound).where(InterviewRound.id == interview_id, InterviewRound.profile_id == profile.id)
    )
    if iv is None:
        raise HTTPException(404, "Interview not found.")

    if payload.status is not None:
        if payload.status not in _VALID_INTERVIEW_STATUSES:
            raise HTTPException(422, f"Invalid interview status '{payload.status}'.")
        iv.status = payload.status
    if payload.title is not None:
        iv.title = payload.title.strip()
    if payload.original_timezone is not None:
        iv.original_timezone = _validate_tz(payload.original_timezone)
    rescheduled = payload.starts_at is not None or payload.ends_at is not None
    if payload.starts_at is not None:
        iv.starts_at = payload.starts_at.astimezone(UTC)
    if payload.ends_at is not None:
        iv.ends_at = payload.ends_at.astimezone(UTC)
    if iv.ends_at <= iv.starts_at:
        raise HTTPException(422, "Interview end time must be after start time.")
    if payload.meeting_url is not None:
        if payload.meeting_url.strip() and not is_safe_external_url(payload.meeting_url):
            raise HTTPException(422, "Unsafe meeting URL.")
        iv.meeting_url = payload.meeting_url.strip()
    if payload.location is not None:
        iv.location = payload.location.strip()
    if payload.prep_notes is not None:
        iv.prep_notes = payload.prep_notes.strip()
    if payload.needs_confirmation is not None:
        iv.needs_confirmation = payload.needs_confirmation

    ce = db.scalar(select(CareerEvent).where(CareerEvent.interview_id == iv.id))
    if ce is not None:
        ce.title = iv.title
        ce.starts_at = iv.starts_at
        ce.ends_at = iv.ends_at
        ce.original_timezone = iv.original_timezone
        ce.meeting_url = iv.meeting_url
        ce.location = iv.location
        ce.status = "CANCELLED" if iv.status == "CANCELLED" else "CONFIRMED"
        ce.version += 1

    from ...scheduling.application import reminder_service as rem_svc

    if iv.status == "CANCELLED":
        rem_svc.cancel_entity_reminders(db, entity_type="interview", entity_id=str(iv.id))
    elif rescheduled:
        rem_svc.schedule_entity_reminders(
            db,
            profile_id=profile.id,
            entity_type="interview",
            entity_id=str(iv.id),
            entity_version=ce.version if ce is not None else 2,
            title=iv.title,
            starts_at=iv.starts_at,
            action_url="/interviews",
        )

    ev_type = (
        "interview.cancelled"
        if iv.status == "CANCELLED"
        else "interview.completed"
        if iv.status == "COMPLETED"
        else "interview.rescheduled"
        if rescheduled
        else "interview.scheduled"
    )
    _emit(
        db,
        agg_type="interview",
        agg_id=str(iv.id),
        event_type=ev_type,
        payload={"profile_id": str(profile.id), "interview_id": str(iv.id), "status": iv.status},
        idem_key=f"iv:upd:{iv.id}:{int(datetime.now(UTC).timestamp() * 1000)}",
    )
    db.flush()
    return _iv_to_view(db, iv)


def list_assessments(db: Session, clerk_id: str) -> list[AssessmentView]:
    profile = _require_profile(db, clerk_id)
    rows = list(
        db.scalars(
            select(Assessment)
            .where(Assessment.profile_id == profile.id)
            .order_by(Assessment.deadline_at.asc())
        )
    )
    return [_ass_to_view(db, r) for r in rows]


def create_assessment(db: Session, clerk_id: str, payload: AssessmentCreateRequest) -> AssessmentView:
    profile = _require_profile(db, clerk_id)
    rec = db.scalar(
        select(ApplicationTrackingRecord).where(
            ApplicationTrackingRecord.id == payload.tracking_id,
            ApplicationTrackingRecord.profile_id == profile.id,
        )
    )
    if rec is None:
        raise HTTPException(404, "Tracked application not found.")
    tz = _validate_tz(payload.original_timezone)
    if payload.assessment_url.strip() and not is_safe_external_url(payload.assessment_url):
        raise HTTPException(422, "Unsafe assessment URL.")

    ass = Assessment(
        tracking_id=rec.id,
        profile_id=profile.id,
        assessment_type=payload.assessment_type,
        title=payload.title.strip(),
        deadline_at=payload.deadline_at.astimezone(UTC) if payload.deadline_at else None,
        original_timezone=tz,
        assessment_url=payload.assessment_url.strip(),
        instructions=payload.instructions.strip(),
        notes=payload.notes.strip(),
        status="PENDING",
    )
    db.add(ass)
    db.flush()

    if ass.deadline_at is not None:
        db.add(
            CareerEvent(
                profile_id=profile.id,
                tracking_id=rec.id,
                assessment_id=ass.id,
                event_type="assessment_deadline",
                title=f"Deadline: {ass.title}",
                starts_at=ass.deadline_at - timedelta(minutes=30),
                ends_at=ass.deadline_at,
                original_timezone=tz,
                meeting_url=ass.assessment_url,
                status="CONFIRMED",
            )
        )
    _emit(
        db,
        agg_type="assessment",
        agg_id=str(ass.id),
        event_type="assessment.created",
        payload={"profile_id": str(profile.id), "assessment_id": str(ass.id)},
        idem_key=f"ass:created:{ass.id}",
    )
    db.flush()
    return _ass_to_view(db, ass)


def update_assessment(db: Session, clerk_id: str, assessment_id: UUID, payload: AssessmentPatchRequest) -> AssessmentView:
    profile = _require_profile(db, clerk_id)
    ass = db.scalar(
        select(Assessment).where(Assessment.id == assessment_id, Assessment.profile_id == profile.id)
    )
    if ass is None:
        raise HTTPException(404, "Assessment not found.")
    if payload.status is not None:
        if payload.status not in _VALID_ASSESSMENT_STATUSES:
            raise HTTPException(422, f"Invalid assessment status '{payload.status}'.")
        ass.status = payload.status
    if payload.title is not None:
        ass.title = payload.title.strip()
    if payload.deadline_at is not None:
        ass.deadline_at = payload.deadline_at.astimezone(UTC)
    if payload.notes is not None:
        ass.notes = payload.notes.strip()

    ev_type = (
        "assessment.completed"
        if ass.status == "COMPLETED"
        else "assessment.deadline_changed"
        if payload.deadline_at is not None
        else "assessment.created"
    )
    _emit(
        db,
        agg_type="assessment",
        agg_id=str(ass.id),
        event_type=ev_type,
        payload={"profile_id": str(profile.id), "assessment_id": str(ass.id), "status": ass.status},
        idem_key=f"ass:upd:{ass.id}:{int(datetime.now(UTC).timestamp() * 1000)}",
    )
    db.flush()
    return _ass_to_view(db, ass)
