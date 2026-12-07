"""FastAPI router for Notification Center, SSE stream & Preferences (TASK-09C)."""

from __future__ import annotations

import asyncio
import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from src.modules.user.auth import User

from .application import notification_service as svc
from .schemas import (
    NotificationListResponse,
    NotificationPreferencePatch,
    NotificationPreferenceView,
    NotificationView,
    UnreadCountResponse,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListResponse)
def list_notifications(
    request: Request,
    user: User,
    unread_only: bool = False,
    include_archived: bool = False,
    category: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> NotificationListResponse:
    with request.app.state.sessions.begin() as db:
        return svc.list_notifications(
            db,
            user.user_id,
            unread_only=unread_only,
            include_archived=include_archived,
            category=category,
            q=q,
            limit=limit,
            offset=offset,
        )


@router.get("/unread-count", response_model=UnreadCountResponse)
def unread_count(request: Request, user: User) -> UnreadCountResponse:
    with request.app.state.sessions.begin() as db:
        return UnreadCountResponse(unread_count=svc.get_unread_count(db, user.user_id))


@router.get("/stream")
async def stream_notifications(request: Request, user: User):
    """Authenticated SSE stream with heartbeat and unread count updates."""

    async def _event_gen():
        last_count: int | None = None
        for _ in range(12):  # bounded connection lifetime (~3 min) so Clerk JWTs refresh cleanly
            if await request.is_disconnected():
                break
            with request.app.state.sessions.begin() as db:
                count = svc.get_unread_count(db, user.user_id)
            if count != last_count:
                last_count = count
                yield f"event: unread_count\ndata: {json.dumps({'unread_count': count})}\n\n"
            else:
                yield ": heartbeat\n\n"
            await asyncio.sleep(15)

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/preferences", response_model=NotificationPreferenceView)
def get_preferences(request: Request, user: User) -> NotificationPreferenceView:
    with request.app.state.sessions.begin() as db:
        return svc.get_preferences(db, user.user_id)


@router.patch("/preferences", response_model=NotificationPreferenceView)
def patch_preferences(
    request: Request, payload: NotificationPreferencePatch, user: User
) -> NotificationPreferenceView:
    with request.app.state.sessions.begin() as db:
        return svc.update_preferences(db, user.user_id, payload)


@router.post("/read-all")
def read_all(request: Request, user: User) -> dict[str, int]:
    with request.app.state.sessions.begin() as db:
        return svc.mark_all_read(db, user.user_id)


@router.get("/{notification_id}", response_model=NotificationView)
def get_notification(request: Request, notification_id: UUID, user: User) -> NotificationView:
    with request.app.state.sessions.begin() as db:
        return svc.get_notification(db, user.user_id, notification_id)


@router.patch("/{notification_id}/read", response_model=NotificationView)
def mark_read(request: Request, notification_id: UUID, user: User) -> NotificationView:
    with request.app.state.sessions.begin() as db:
        return svc.mark_read(db, user.user_id, notification_id)


@router.patch("/{notification_id}/unread", response_model=NotificationView)
def mark_unread(request: Request, notification_id: UUID, user: User) -> NotificationView:
    with request.app.state.sessions.begin() as db:
        return svc.mark_unread(db, user.user_id, notification_id)


@router.post("/{notification_id}/archive", response_model=NotificationView)
def archive(request: Request, notification_id: UUID, user: User) -> NotificationView:
    with request.app.state.sessions.begin() as db:
        return svc.archive_notification(db, user.user_id, notification_id)
