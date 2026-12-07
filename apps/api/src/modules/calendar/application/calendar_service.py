"""Career Calendar service: internal events, ICS export, and explicit sync authorization."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from hirest_integrations import is_safe_external_url
from hiristai_database.integration_models import IntegrationConnection
from hiristai_database.job_models import OutboxEvent
from hiristai_database.models import Profile
from hiristai_database.tracking_models import CalendarEventBinding, CareerEvent
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..infrastructure.ics_exporter import export_career_event_ics
from ..schemas import CareerEventCreateRequest, CareerEventPatchRequest, CareerEventView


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


def _emit(db: Session, *, agg_id: str, event_type: str, payload: dict, idem_key: str) -> None:
    if db.scalar(select(OutboxEvent.id).where(OutboxEvent.idempotency_key == idem_key)) is not None:
        return
    db.add(
        OutboxEvent(
            aggregate_type="career_event",
            aggregate_id=agg_id,
            event_type=event_type,
            payload={"schema_version": "1.0", **payload},
            idempotency_key=idem_key,
        )
    )


def _to_view(db: Session, ev: CareerEvent) -> CareerEventView:
    binding = db.scalar(select(CalendarEventBinding).where(CalendarEventBinding.career_event_id == ev.id))
    return CareerEventView(
        id=ev.id,
        tracking_id=ev.tracking_id,
        interview_id=ev.interview_id,
        assessment_id=ev.assessment_id,
        event_type=ev.event_type,
        title=ev.title,
        description=ev.description,
        starts_at=ev.starts_at,
        ends_at=ev.ends_at,
        all_day=ev.all_day,
        original_timezone=ev.original_timezone,
        location=ev.location,
        meeting_url=ev.meeting_url,
        status=ev.status,
        version=ev.version,
        sync_policy=ev.sync_policy,
        external_sync_status=binding.sync_status if binding else None,
    )


def list_events(
    db: Session,
    clerk_id: str,
    *,
    start: datetime | None = None,
    end: datetime | None = None,
    event_type: str | None = None,
) -> list[CareerEventView]:
    profile = _require_profile(db, clerk_id)
    stmt = select(CareerEvent).where(CareerEvent.profile_id == profile.id)
    if start is not None:
        stmt = stmt.where(CareerEvent.ends_at >= start.astimezone(UTC))
    if end is not None:
        stmt = stmt.where(CareerEvent.starts_at <= end.astimezone(UTC))
    if event_type:
        stmt = stmt.where(CareerEvent.event_type == event_type)
    rows = list(db.scalars(stmt.order_by(CareerEvent.starts_at.asc())))
    return [_to_view(db, r) for r in rows]


def create_event(db: Session, clerk_id: str, payload: CareerEventCreateRequest) -> CareerEventView:
    profile = _require_profile(db, clerk_id)
    tz = _validate_tz(payload.original_timezone)
    if payload.ends_at <= payload.starts_at:
        raise HTTPException(422, "Event end time must be after start time.")
    if payload.meeting_url.strip() and not is_safe_external_url(payload.meeting_url):
        raise HTTPException(422, "Unsafe meeting URL.")

    ev = CareerEvent(
        profile_id=profile.id,
        tracking_id=payload.tracking_id,
        event_type=payload.event_type,
        title=payload.title.strip(),
        description=payload.description.strip(),
        starts_at=payload.starts_at.astimezone(UTC),
        ends_at=payload.ends_at.astimezone(UTC),
        all_day=payload.all_day,
        original_timezone=tz,
        location=payload.location.strip(),
        meeting_url=payload.meeting_url.strip(),
        status="CONFIRMED",
        sync_policy=payload.sync_policy if payload.sync_policy in ("manual", "auto") else "manual",
    )
    db.add(ev)
    db.flush()
    _emit(
        db,
        agg_id=str(ev.id),
        event_type="career_event.created",
        payload={"profile_id": str(profile.id), "career_event_id": str(ev.id), "event_type": ev.event_type},
        idem_key=f"ce:created:{ev.id}",
    )
    db.flush()
    return _to_view(db, ev)


def get_event(db: Session, clerk_id: str, event_id: UUID) -> CareerEventView:
    profile = _require_profile(db, clerk_id)
    ev = db.scalar(select(CareerEvent).where(CareerEvent.id == event_id, CareerEvent.profile_id == profile.id))
    if ev is None:
        raise HTTPException(404, "Career event not found.")
    return _to_view(db, ev)


def update_event(db: Session, clerk_id: str, event_id: UUID, payload: CareerEventPatchRequest) -> CareerEventView:
    profile = _require_profile(db, clerk_id)
    ev = db.scalar(select(CareerEvent).where(CareerEvent.id == event_id, CareerEvent.profile_id == profile.id))
    if ev is None:
        raise HTTPException(404, "Career event not found.")

    if payload.title is not None:
        ev.title = payload.title.strip()
    if payload.original_timezone is not None:
        ev.original_timezone = _validate_tz(payload.original_timezone)
    if payload.starts_at is not None:
        ev.starts_at = payload.starts_at.astimezone(UTC)
    if payload.ends_at is not None:
        ev.ends_at = payload.ends_at.astimezone(UTC)
    if ev.ends_at <= ev.starts_at:
        raise HTTPException(422, "Event end time must be after start time.")
    if payload.all_day is not None:
        ev.all_day = payload.all_day
    if payload.description is not None:
        ev.description = payload.description.strip()
    if payload.location is not None:
        ev.location = payload.location.strip()
    if payload.meeting_url is not None:
        if payload.meeting_url.strip() and not is_safe_external_url(payload.meeting_url):
            raise HTTPException(422, "Unsafe meeting URL.")
        ev.meeting_url = payload.meeting_url.strip()
    if payload.sync_policy in ("manual", "auto"):
        ev.sync_policy = payload.sync_policy
    ev.version += 1

    _emit(
        db,
        agg_type=str(ev.id),
        event_type="career_event.updated",
        payload={"profile_id": str(profile.id), "career_event_id": str(ev.id), "version": ev.version},
        idem_key=f"ce:updated:{ev.id}:v{ev.version}",
    )
    db.flush()
    return _to_view(db, ev)


def cancel_event(db: Session, clerk_id: str, event_id: UUID) -> CareerEventView:
    profile = _require_profile(db, clerk_id)
    ev = db.scalar(select(CareerEvent).where(CareerEvent.id == event_id, CareerEvent.profile_id == profile.id))
    if ev is None:
        raise HTTPException(404, "Career event not found.")
    ev.status = "CANCELLED"
    ev.version += 1
    _emit(
        db,
        agg_id=str(ev.id),
        event_type="career_event.cancelled",
        payload={"profile_id": str(profile.id), "career_event_id": str(ev.id)},
        idem_key=f"ce:cancelled:{ev.id}:v{ev.version}",
    )
    db.flush()
    return _to_view(db, ev)


def export_ics(db: Session, clerk_id: str, event_id: UUID) -> tuple[str, bytes]:
    profile = _require_profile(db, clerk_id)
    ev = db.scalar(select(CareerEvent).where(CareerEvent.id == event_id, CareerEvent.profile_id == profile.id))
    if ev is None:
        raise HTTPException(404, "Career event not found.")
    ics_bytes = export_career_event_ics(
        event_id=str(ev.id),
        title=ev.title,
        starts_at=ev.starts_at,
        ends_at=ev.ends_at,
        timezone_name=ev.original_timezone,
        all_day=ev.all_day,
        description=ev.description,
        location=ev.location,
        meeting_url=ev.meeting_url,
        sequence=ev.version,
    )
    return f"hirist-event-{ev.id}.ics", ics_bytes


def sync_event_to_connection(
    db: Session,
    clerk_id: str,
    event_id: UUID,
    *,
    connection_id: UUID,
    calendar_id: str = "primary",
    approved: bool = False,
    calendar_adapter=None,
) -> dict:
    """Enforce candidate write authorization before syncing to Google/Outlook Calendar."""
    profile = _require_profile(db, clerk_id)
    ev = db.scalar(select(CareerEvent).where(CareerEvent.id == event_id, CareerEvent.profile_id == profile.id))
    if ev is None:
        raise HTTPException(404, "Career event not found.")
    if not approved and ev.sync_policy != "auto":
        raise HTTPException(403, "External calendar write requires candidate approval or auto-sync policy.")

    conn = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.id == connection_id,
            IntegrationConnection.profile_id == profile.id,
        )
    )
    if conn is None or conn.status == "disconnected":
        raise HTTPException(404, "Active calendar integration connection not found.")

    binding = db.scalar(
        select(CalendarEventBinding).where(
            CalendarEventBinding.career_event_id == ev.id,
            CalendarEventBinding.connection_id == conn.id,
        )
    )
    if calendar_adapter is None:
        # Enqueue/mark pending when no synchronous adapter override is provided
        if binding is None:
            binding = CalendarEventBinding(
                career_event_id=ev.id,
                connection_id=conn.id,
                calendar_id=calendar_id,
                external_event_id=f"pending:{ev.id}",
                synced_version=ev.version,
                sync_status="pending",
            )
            db.add(binding)
        else:
            binding.sync_status = "pending"
        db.flush()
        return {"status": "queued", "career_event_id": str(ev.id), "connection_id": str(conn.id)}

    result = calendar_adapter.upsert_event(
        calendar_id=calendar_id,
        client_event_id=str(ev.id),
        title=ev.title,
        starts_at=ev.starts_at,
        ends_at=ev.ends_at,
        timezone_name=ev.original_timezone,
        location=ev.location,
        description=ev.description,
        external_event_id=binding.external_event_id if binding and not binding.external_event_id.startswith("pending:") else None,
        etag=binding.etag_or_change_key if binding else "",
    )
    if binding is None:
        db.add(
            CalendarEventBinding(
                career_event_id=ev.id,
                connection_id=conn.id,
                calendar_id=calendar_id,
                external_event_id=result["external_event_id"],
                etag_or_change_key=result.get("etag", ""),
                synced_version=ev.version,
                sync_status="synced",
            )
        )
    else:
        binding.external_event_id = result["external_event_id"]
        binding.etag_or_change_key = result.get("etag", "")
        binding.synced_version = ev.version
        binding.sync_status = "synced"
        binding.last_synced_at = datetime.now(UTC)

    _emit(
        db,
        agg_id=str(ev.id),
        event_type="calendar.sync_succeeded",
        payload={"profile_id": str(profile.id), "career_event_id": str(ev.id), "connection_id": str(conn.id)},
        idem_key=f"cal:synced:{ev.id}:v{ev.version}",
    )
    db.flush()
    return {"status": "synced", "external_event_id": result["external_event_id"]}
