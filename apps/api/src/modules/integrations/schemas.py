"""Pydantic schemas for Integration Hub API (TASK-09A)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class IntegrationCatalogItem(BaseModel):
    provider: str
    display_name: str
    category: str  # email | calendar | mcp
    enabled: bool
    status_label: str


class IntegrationConnectionView(BaseModel):
    id: UUID
    provider: str
    account_email: str
    scopes: list[str]
    status: str
    health_status: str
    last_synced_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime


class IntegrationsOverviewResponse(BaseModel):
    catalog: list[IntegrationCatalogItem]
    connections: list[IntegrationConnectionView]
    mcp_status: dict[str, object]


class ConnectStartRequest(BaseModel):
    redirect_uri: str | None = None


class ConnectStartResponse(BaseModel):
    provider: str
    auth_url: str
    state: str


class SyncRunResponse(BaseModel):
    run_id: UUID
    connection_id: UUID
    status: str
    messages_fetched: int
    messages_ingested: int
    responses_classified: int
    error_message: str | None = None

