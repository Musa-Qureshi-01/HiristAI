"""Thin FastAPI router for Application Preparation & Automation (Gateway strips /api/v1/applications)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from src.modules.applications.application import application_service as service
from src.modules.applications.infrastructure import repository as repo
from src.modules.applications.schemas import (
    AnswerBankItemView,
    AnswerBankPatchRequest,
    AnswersPatchRequest,
    ApplicationCreate,
    ApplicationEventView,
    ApplicationListItem,
    ApplicationRunView,
    ApplicationView,
    ApproveRequest,
    SubmitRequest,
)
from src.modules.user.auth import User

router = APIRouter()


@router.get("/applications", response_model=list[ApplicationListItem])
def list_applications(request: Request, user: User):
    with request.app.state.sessions.begin() as db:
        return service.list_applications(db, user.user_id)


@router.post("/applications", response_model=ApplicationView, status_code=201)
def create_application(request: Request, payload: ApplicationCreate, user: User):
    with request.app.state.sessions.begin() as db:
        return service.create_application_draft(db, user.user_id, payload)


@router.get("/answer-bank", response_model=list[AnswerBankItemView])
def get_answer_bank(request: Request, user: User):
    with request.app.state.sessions.begin() as db:
        return service.list_answer_bank(db, user.user_id)


@router.patch("/answer-bank", response_model=AnswerBankItemView)
def patch_answer_bank(request: Request, payload: AnswerBankPatchRequest, user: User):
    with request.app.state.sessions.begin() as db:
        return service.upsert_answer_bank(db, user.user_id, payload)


@router.get("/application-runs/{run_id}", response_model=ApplicationRunView)
def get_application_run(request: Request, run_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        profile = repo.get_active_profile(db, user.user_id)
        if profile is None:
            raise HTTPException(404, "Profile not found.")
        run = repo.get_owned_run(db, run_id, profile.id)
        if run is None:
            raise HTTPException(404, "Application run not found.")
        return ApplicationRunView(
            id=run.id,
            run_type=run.run_type,
            status=run.status,
            blocker_code=run.blocker_code,
            error_message=run.error_message,
            duration_ms=run.duration_ms,
            started_at=run.started_at,
            completed_at=run.completed_at,
        )


@router.get("/applications/{app_id}", response_model=ApplicationView)
def get_application(request: Request, app_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        return service.get_application(db, user.user_id, app_id)


@router.post("/applications/{app_id}/prepare")
def prepare_application(request: Request, app_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        app_view, run_view = service.prepare_application(db, user.user_id, app_id)
        return {"application": app_view, "run": run_view}


@router.patch("/applications/{app_id}/answers", response_model=ApplicationView)
def patch_application_answers(
    request: Request, app_id: UUID, payload: AnswersPatchRequest, user: User
):
    with request.app.state.sessions.begin() as db:
        return service.patch_answers(db, user.user_id, app_id, payload)


@router.post("/applications/{app_id}/approve", response_model=ApplicationView)
def approve_application(
    request: Request, app_id: UUID, payload: ApproveRequest, user: User
):
    with request.app.state.sessions.begin() as db:
        return service.approve_application(db, user.user_id, app_id, payload)


@router.post("/applications/{app_id}/submit")
def submit_application(
    request: Request, app_id: UUID, payload: SubmitRequest, user: User
):
    with request.app.state.sessions.begin() as db:
        app_view, run_view = service.submit_application(db, user.user_id, app_id, payload)
        return {"application": app_view, "run": run_view}


@router.post("/applications/{app_id}/cancel", response_model=ApplicationView)
def cancel_application(request: Request, app_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        return service.cancel_application(db, user.user_id, app_id)


@router.get("/applications/{app_id}/events", response_model=list[ApplicationEventView])
def get_application_events(request: Request, app_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        return service.list_events(db, user.user_id, app_id)
