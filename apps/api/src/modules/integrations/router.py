"""FastAPI router for Integration Hub & OAuth callbacks (TASK-09A)."""

from __future__ import annotations

import os
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from src.modules.user.auth import User, claims

from .application import integration_service as svc
from .schemas import (
    ConnectStartRequest,
    ConnectStartResponse,
    IntegrationConnectionView,
    IntegrationsOverviewResponse,
    SyncRunResponse,
)

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("", response_model=IntegrationsOverviewResponse)
def list_integrations(request: Request, user: User) -> IntegrationsOverviewResponse:
    with request.app.state.sessions.begin() as db:
        return svc.list_integrations_overview(db, user.user_id)


@router.post("/{provider}/connect", response_model=ConnectStartResponse)
def start_connect(
    request: Request,
    provider: str,
    user: User,
    payload: ConnectStartRequest | None = None,
) -> ConnectStartResponse:
    with request.app.state.sessions.begin() as db:
        return svc.start_oauth_connect(
            db,
            user.user_id,
            provider,
            redirect_uri=payload.redirect_uri if payload else None,
        )


@router.get("/{provider}/callback")
def oauth_callback(
    request: Request,
    provider: str,
    token: Annotated[dict, Depends(claims)],
    code: str | None = Query(default=None),
    state: str = Query(...),
    error: str | None = Query(default=None),
):
    if "integrations:oauth:callback" not in (token.get("scope") or []):
        raise HTTPException(403, "Invalid service token scope for OAuth callback.")
    web_base = os.getenv("WEB_APP_URL", "http://localhost:3000").rstrip("/")
    if error:
        return RedirectResponse(f"{web_base}/settings/integrations?error={error}")
    if not code:
        raise HTTPException(400, "Missing OAuth authorization code.")
    with request.app.state.sessions.begin() as db:
        conn = svc.complete_oauth_callback(db, provider_raw=provider, code=code, state_token=state)
        return RedirectResponse(f"{web_base}/settings/integrations?connected={conn.provider}")


@router.get("/{connection_id}", response_model=IntegrationConnectionView)
def get_connection(request: Request, connection_id: UUID, user: User) -> IntegrationConnectionView:
    with request.app.state.sessions.begin() as db:
        return svc.get_connection(db, user.user_id, connection_id)


@router.post("/{connection_id}/sync", response_model=SyncRunResponse)
def trigger_sync(request: Request, connection_id: UUID, user: User) -> SyncRunResponse:
    with request.app.state.sessions.begin() as db:
        return svc.sync_connection(db, user.user_id, connection_id)


@router.delete("/{connection_id}")
def disconnect(request: Request, connection_id: UUID, user: User) -> dict[str, str]:
    with request.app.state.sessions.begin() as db:
        return svc.disconnect_connection(db, user.user_id, connection_id)
