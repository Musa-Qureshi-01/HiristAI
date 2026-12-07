"""FastAPI router for Interviews and Assessments (TASK-09B)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Request
from src.modules.user.auth import User

from .application import interview_service as svc
from .schemas import (
    AssessmentCreateRequest,
    AssessmentPatchRequest,
    AssessmentView,
    InterviewCreateRequest,
    InterviewPatchRequest,
    InterviewView,
)

router = APIRouter(prefix="/interviews", tags=["interviews"])


@router.get("", response_model=list[InterviewView])
def list_interviews(request: Request, user: User) -> list[InterviewView]:
    with request.app.state.sessions.begin() as db:
        return svc.list_interviews(db, user.user_id)


@router.post("", response_model=InterviewView, status_code=201)
def create_interview(request: Request, payload: InterviewCreateRequest, user: User) -> InterviewView:
    with request.app.state.sessions.begin() as db:
        return svc.create_interview(db, user.user_id, payload)


@router.get("/assessments", response_model=list[AssessmentView])
def list_assessments(request: Request, user: User) -> list[AssessmentView]:
    with request.app.state.sessions.begin() as db:
        return svc.list_assessments(db, user.user_id)


@router.post("/assessments", response_model=AssessmentView, status_code=201)
def create_assessment(request: Request, payload: AssessmentCreateRequest, user: User) -> AssessmentView:
    with request.app.state.sessions.begin() as db:
        return svc.create_assessment(db, user.user_id, payload)


@router.patch("/assessments/{assessment_id}", response_model=AssessmentView)
def patch_assessment(
    request: Request, assessment_id: UUID, payload: AssessmentPatchRequest, user: User
) -> AssessmentView:
    with request.app.state.sessions.begin() as db:
        return svc.update_assessment(db, user.user_id, assessment_id, payload)


@router.patch("/{interview_id}", response_model=InterviewView)
def patch_interview(
    request: Request, interview_id: UUID, payload: InterviewPatchRequest, user: User
) -> InterviewView:
    with request.app.state.sessions.begin() as db:
        return svc.update_interview(db, user.user_id, interview_id, payload)
