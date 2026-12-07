"""FastAPI router for Application Tracker (TASK-09B)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Query, Request
from src.modules.user.auth import User

from .application import tracking_service as svc
from .schemas import (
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

router = APIRouter(prefix="/tracker", tags=["tracker"])


@router.get("/applications", response_model=TrackingListResponse)
def list_tracked(
    request: Request,
    user: User,
    stage: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> TrackingListResponse:
    with request.app.state.sessions.begin() as db:
        return svc.list_tracked_applications(db, user.user_id, stage=stage, q=q, limit=limit, offset=offset)


@router.post("/applications", response_model=TrackingListItem, status_code=201)
def create_external(
    request: Request, payload: ExternalApplicationCreate, user: User
) -> TrackingListItem:
    with request.app.state.sessions.begin() as db:
        return svc.create_external_application(db, user.user_id, payload)


@router.get("/applications/{tracking_id}", response_model=TrackingDetailView)
def get_detail(request: Request, tracking_id: UUID, user: User) -> TrackingDetailView:
    with request.app.state.sessions.begin() as db:
        return svc.get_tracking_detail(db, user.user_id, tracking_id)


@router.patch("/applications/{tracking_id}", response_model=TrackingListItem)
def patch_tracked(
    request: Request, tracking_id: UUID, payload: TrackingPatchRequest, user: User
) -> TrackingListItem:
    with request.app.state.sessions.begin() as db:
        return svc.patch_tracked_application(db, user.user_id, tracking_id, payload)


@router.post("/applications/{tracking_id}/transition", response_model=TrackingListItem)
def transition_tracked(
    request: Request, tracking_id: UUID, payload: StageTransitionRequest, user: User
) -> TrackingListItem:
    with request.app.state.sessions.begin() as db:
        return svc.transition_stage(db, user.user_id, tracking_id, payload)


@router.get("/applications/{tracking_id}/timeline", response_model=list[TimelineEntryView])
def get_timeline(request: Request, tracking_id: UUID, user: User) -> list[TimelineEntryView]:
    with request.app.state.sessions.begin() as db:
        return svc.get_tracking_detail(db, user.user_id, tracking_id).timeline


@router.get("/applications/{tracking_id}/notes", response_model=list[NoteView])
def list_notes(request: Request, tracking_id: UUID, user: User) -> list[NoteView]:
    with request.app.state.sessions.begin() as db:
        return svc.get_tracking_detail(db, user.user_id, tracking_id).notes


@router.post("/applications/{tracking_id}/notes", response_model=NoteView, status_code=201)
def create_note(
    request: Request, tracking_id: UUID, payload: NoteCreateRequest, user: User
) -> NoteView:
    with request.app.state.sessions.begin() as db:
        return svc.add_note(db, user.user_id, tracking_id, payload)
