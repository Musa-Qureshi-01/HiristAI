"""FastAPI router for Candidate Reminders & Schedules (TASK-09C)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Request
from src.modules.user.auth import User

from .application import reminder_service as svc
from .schemas import ReminderCreateRequest, ReminderPatchRequest, ReminderView

router = APIRouter(prefix="/reminders", tags=["reminders"])


@router.get("", response_model=list[ReminderView])
def list_reminders(request: Request, user: User, include_completed: bool = False) -> list[ReminderView]:
    with request.app.state.sessions.begin() as db:
        return svc.list_reminders(db, user.user_id, include_completed=include_completed)


@router.post("", response_model=ReminderView, status_code=201)
def create_reminder(request: Request, payload: ReminderCreateRequest, user: User) -> ReminderView:
    with request.app.state.sessions.begin() as db:
        return svc.create_reminder(db, user.user_id, payload)


@router.patch("/{reminder_id}", response_model=ReminderView)
def patch_reminder(
    request: Request, reminder_id: UUID, payload: ReminderPatchRequest, user: User
) -> ReminderView:
    with request.app.state.sessions.begin() as db:
        return svc.patch_reminder(db, user.user_id, reminder_id, payload)


@router.delete("/{reminder_id}")
def delete_reminder(request: Request, reminder_id: UUID, user: User) -> dict[str, str]:
    with request.app.state.sessions.begin() as db:
        return svc.delete_reminder(db, user.user_id, reminder_id)
