"""FastAPI router for Job Alert Intelligence (TASK-09C)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Request
from src.modules.user.auth import User

from .application import alert_service as svc
from .schemas import (
    JobAlertCreateRequest,
    JobAlertMatchView,
    JobAlertPatchRequest,
    JobAlertPreviewRequest,
    JobAlertPreviewResponse,
    JobAlertRuleView,
)

router = APIRouter(prefix="/job-alerts", tags=["job_alerts"])


@router.get("", response_model=list[JobAlertRuleView])
def list_alerts(request: Request, user: User) -> list[JobAlertRuleView]:
    with request.app.state.sessions.begin() as db:
        return svc.list_alerts(db, user.user_id)


@router.post("", response_model=JobAlertRuleView, status_code=201)
def create_alert(request: Request, payload: JobAlertCreateRequest, user: User) -> JobAlertRuleView:
    with request.app.state.sessions.begin() as db:
        return svc.create_alert(db, user.user_id, payload)


@router.post("/preview", response_model=JobAlertPreviewResponse)
def preview_alert(request: Request, payload: JobAlertPreviewRequest, user: User) -> JobAlertPreviewResponse:
    with request.app.state.sessions.begin() as db:
        return svc.preview_alert(db, user.user_id, payload)


@router.get("/{alert_id}", response_model=JobAlertRuleView)
def get_alert(request: Request, alert_id: UUID, user: User) -> JobAlertRuleView:
    with request.app.state.sessions.begin() as db:
        return svc.get_alert(db, user.user_id, alert_id)


@router.patch("/{alert_id}", response_model=JobAlertRuleView)
def patch_alert(
    request: Request, alert_id: UUID, payload: JobAlertPatchRequest, user: User
) -> JobAlertRuleView:
    with request.app.state.sessions.begin() as db:
        return svc.patch_alert(db, user.user_id, alert_id, payload)


@router.delete("/{alert_id}")
def delete_alert(request: Request, alert_id: UUID, user: User) -> dict[str, str]:
    with request.app.state.sessions.begin() as db:
        return svc.delete_alert(db, user.user_id, alert_id)


@router.post("/{alert_id}/pause", response_model=JobAlertRuleView)
def pause_alert(request: Request, alert_id: UUID, user: User) -> JobAlertRuleView:
    with request.app.state.sessions.begin() as db:
        return svc.pause_alert(db, user.user_id, alert_id)


@router.post("/{alert_id}/resume", response_model=JobAlertRuleView)
def resume_alert(request: Request, alert_id: UUID, user: User) -> JobAlertRuleView:
    with request.app.state.sessions.begin() as db:
        return svc.resume_alert(db, user.user_id, alert_id)


@router.get("/{alert_id}/matches", response_model=list[JobAlertMatchView])
def get_matches(request: Request, alert_id: UUID, user: User) -> list[JobAlertMatchView]:
    with request.app.state.sessions.begin() as db:
        return svc.list_alert_matches(db, user.user_id, alert_id)
