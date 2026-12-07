"""FastAPI router for Career Calendar (TASK-09B)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from hiristai_database.integration_models import IntegrationConnection
from hiristai_database.models import Profile
from sqlalchemy import select
from src.modules.user.auth import User

from .application import calendar_service as svc
from .schemas import (
    CalendarSyncRequest,
    CareerEventCreateRequest,
    CareerEventPatchRequest,
    CareerEventView,
)

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("/events", response_model=list[CareerEventView])
def list_events(
    request: Request,
    user: User,
    start: Annotated[datetime | None, Query()] = None,
    end: Annotated[datetime | None, Query()] = None,
    event_type: Annotated[str | None, Query()] = None,
) -> list[CareerEventView]:
    with request.app.state.sessions.begin() as db:
        return svc.list_events(db, user.user_id, start=start, end=end, event_type=event_type)


@router.post("/events", response_model=CareerEventView, status_code=201)
def create_event(request: Request, payload: CareerEventCreateRequest, user: User) -> CareerEventView:
    with request.app.state.sessions.begin() as db:
        return svc.create_event(db, user.user_id, payload)


@router.get("/connections")
def list_calendar_connections(request: Request, user: User) -> list[dict]:
    with request.app.state.sessions.begin() as db:
        prof = db.scalar(select(Profile).where(Profile.clerk_id == user.user_id))
        if prof is None:
            return []
        conns = list(
            db.scalars(
                select(IntegrationConnection).where(
                    IntegrationConnection.profile_id == prof.id,
                    IntegrationConnection.status != "disconnected",
                )
            )
        )
        return [
            {
                "id": str(c.id),
                "provider": c.provider,
                "account_email": c.account_email,
                "status": c.status,
                "health_status": c.health_status,
            }
            for c in conns
        ]


@router.get("/events/{event_id}", response_model=CareerEventView)
def get_event(request: Request, event_id: UUID, user: User) -> CareerEventView:
    with request.app.state.sessions.begin() as db:
        return svc.get_event(db, user.user_id, event_id)


@router.patch("/events/{event_id}", response_model=CareerEventView)
def patch_event(
    request: Request, event_id: UUID, payload: CareerEventPatchRequest, user: User
) -> CareerEventView:
    with request.app.state.sessions.begin() as db:
        return svc.update_event(db, user.user_id, event_id, payload)


@router.post("/events/{event_id}/cancel", response_model=CareerEventView)
def cancel_event(request: Request, event_id: UUID, user: User) -> CareerEventView:
    with request.app.state.sessions.begin() as db:
        return svc.cancel_event(db, user.user_id, event_id)


@router.post("/events/{event_id}/sync")
def sync_event(request: Request, event_id: UUID, payload: CalendarSyncRequest, user: User) -> dict:
    with request.app.state.sessions.begin() as db:
        return svc.sync_event_to_connection(
            db,
            user.user_id,
            event_id,
            connection_id=payload.connection_id,
            calendar_id=payload.calendar_id,
            approved=payload.approved,
        )


@router.get("/events/{event_id}/export.ics")
def export_event_ics(request: Request, event_id: UUID, user: User) -> Response:
    with request.app.state.sessions.begin() as db:
        filename, data = svc.export_ics(db, user.user_id, event_id)
        return Response(
            content=data,
            media_type="text/calendar; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
