"""Tenant-aware internal MCP tool implementations delegating to apps/api services."""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from sqlalchemy.orm import Session
from src.modules.integrations.application import integration_service as integ_svc
from src.modules.response_intelligence.application import response_service as resp_svc


class RecruitmentMCPTools:
    """Authorized recruitment-only MCP tools bound to a specific candidate clerk_id."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    def search_recruitment_emails(
        self, *, clerk_id: str, query: str = "", category: str | None = None, limit: int = 20
    ) -> dict:
        with self._session_factory() as db:
            res = resp_svc.list_messages(
                db, clerk_id, category=category, query=query or None, limit=min(limit, 50)
            )
            return res.model_dump(mode="json")

    def get_recruitment_message(self, *, clerk_id: str, message_id: str) -> dict:
        with self._session_factory() as db:
            res = resp_svc.get_message_detail(db, clerk_id, UUID(message_id))
            return res.model_dump(mode="json")

    def get_application_responses(self, *, clerk_id: str, application_id: str) -> dict:
        with self._session_factory() as db:
            res = resp_svc.list_responses(db, clerk_id, application_id=UUID(application_id))
            return res.model_dump(mode="json")

    def list_unresolved_responses(self, *, clerk_id: str, limit: int = 20) -> dict:
        with self._session_factory() as db:
            res = resp_svc.list_responses(db, clerk_id, needs_review=True, limit=min(limit, 50))
            return res.model_dump(mode="json")

    def get_integration_health(self, *, clerk_id: str) -> dict:
        with self._session_factory() as db:
            ov = integ_svc.list_integrations_overview(db, clerk_id)
            return {
                "connections": [
                    {
                        "id": str(c.id),
                        "provider": c.provider,
                        "account_email": c.account_email,
                        "status": c.status,
                        "health_status": c.health_status,
                        "last_synced_at": c.last_synced_at.isoformat() if c.last_synced_at else None,
                    }
                    for c in ov.connections
                ]
            }

