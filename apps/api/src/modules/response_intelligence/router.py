"""FastAPI routers for Email Intelligence and Response Intelligence (TASK-09A)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Query, Request
from src.modules.user.auth import User

from .application import response_service as svc
from .schemas import (
    CorrectClassificationRequest,
    LinkApplicationRequest,
    MessageListResponse,
    RecruitmentMessageDetail,
    ResponseClassificationView,
    ResponseListResponse,
)

email_router = APIRouter(prefix="/email-intelligence", tags=["email-intelligence"])
responses_router = APIRouter(prefix="/responses", tags=["responses"])


@email_router.get("/messages", response_model=MessageListResponse)
def list_recruitment_messages(
    request: Request,
    user: User,
    connection_id: UUID | None = Query(default=None),
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
) -> MessageListResponse:
    with request.app.state.sessions.begin() as db:
        return svc.list_messages(
            db, user.user_id, connection_id=connection_id, category=category, query=q, limit=limit
        )


@email_router.get("/messages/{message_id}", response_model=RecruitmentMessageDetail)
def get_recruitment_message(
    request: Request,
    message_id: UUID,
    user: User,
) -> RecruitmentMessageDetail:
    with request.app.state.sessions.begin() as db:
        return svc.get_message_detail(db, user.user_id, message_id)


@responses_router.get("", response_model=ResponseListResponse)
def list_classified_responses(
    request: Request,
    user: User,
    category: str | None = Query(default=None),
    needs_review: bool | None = Query(default=None),
    application_id: UUID | None = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
) -> ResponseListResponse:
    with request.app.state.sessions.begin() as db:
        return svc.list_responses(
            db,
            user.user_id,
            category=category,
            needs_review=needs_review,
            application_id=application_id,
            limit=limit,
        )


@responses_router.post("/{classification_id}/correct", response_model=ResponseClassificationView)
def correct_response(
    request: Request,
    classification_id: UUID,
    payload: CorrectClassificationRequest,
    user: User,
) -> ResponseClassificationView:
    with request.app.state.sessions.begin() as db:
        return svc.correct_classification(db, user.user_id, classification_id, payload)


@responses_router.post("/{classification_id}/link", response_model=ResponseClassificationView)
def link_response(
    request: Request,
    classification_id: UUID,
    payload: LinkApplicationRequest,
    user: User,
) -> ResponseClassificationView:
    with request.app.state.sessions.begin() as db:
        return svc.link_response_to_application(db, user.user_id, classification_id, payload)


@responses_router.post("/{classification_id}/unlink", response_model=ResponseClassificationView)
def unlink_response(
    request: Request,
    classification_id: UUID,
    user: User,
) -> ResponseClassificationView:
    with request.app.state.sessions.begin() as db:
        return svc.unlink_response(db, user.user_id, classification_id)
