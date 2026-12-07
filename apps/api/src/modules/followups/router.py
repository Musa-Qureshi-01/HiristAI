"""FastAPI router for Follow-up Intelligence (TASK-09C)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from src.modules.user.auth import User

from .application import followup_service as svc
from .schemas import (
    FollowupDraftGenerateRequest,
    FollowupDraftPatchRequest,
    FollowupDraftView,
    FollowupItemView,
    FollowupSnoozeRequest,
)

router = APIRouter(prefix="/followups", tags=["followups"])


@router.get("", response_model=list[FollowupItemView])
def list_followups(
    request: Request,
    user: User,
    bucket: Annotated[str | None, Query()] = None,
) -> list[FollowupItemView]:
    with request.app.state.sessions.begin() as db:
        return svc.list_followups(db, user.user_id, bucket=bucket)


@router.get("/{followup_id}", response_model=FollowupItemView)
def get_followup(request: Request, followup_id: UUID, user: User) -> FollowupItemView:
    with request.app.state.sessions.begin() as db:
        return svc.get_followup(db, user.user_id, followup_id)


@router.post("/{followup_id}/draft", response_model=FollowupDraftView)
def generate_draft(
    request: Request,
    followup_id: UUID,
    user: User,
    payload: FollowupDraftGenerateRequest | None = None,
) -> FollowupDraftView:
    with request.app.state.sessions.begin() as db:
        return svc.generate_draft(
            db, user.user_id, followup_id, payload or FollowupDraftGenerateRequest()
        )


@router.patch("/{followup_id}/draft", response_model=FollowupDraftView)
def patch_draft(
    request: Request,
    followup_id: UUID,
    payload: FollowupDraftPatchRequest,
    user: User,
) -> FollowupDraftView:
    with request.app.state.sessions.begin() as db:
        return svc.patch_draft(db, user.user_id, followup_id, payload)


@router.post("/{followup_id}/copy", response_model=FollowupDraftView)
def copy_draft(request: Request, followup_id: UUID, user: User) -> FollowupDraftView:
    with request.app.state.sessions.begin() as db:
        return svc.mark_draft_copied(db, user.user_id, followup_id)


@router.post("/{followup_id}/snooze", response_model=FollowupItemView)
def snooze(
    request: Request, followup_id: UUID, payload: FollowupSnoozeRequest, user: User
) -> FollowupItemView:
    with request.app.state.sessions.begin() as db:
        return svc.snooze_followup(db, user.user_id, followup_id, payload)


@router.post("/{followup_id}/dismiss", response_model=FollowupItemView)
def dismiss(request: Request, followup_id: UUID, user: User) -> FollowupItemView:
    with request.app.state.sessions.begin() as db:
        return svc.dismiss_followup(db, user.user_id, followup_id)


@router.post("/{followup_id}/complete", response_model=FollowupItemView)
def complete(request: Request, followup_id: UUID, user: User) -> FollowupItemView:
    with request.app.state.sessions.begin() as db:
        return svc.complete_followup(db, user.user_id, followup_id)
