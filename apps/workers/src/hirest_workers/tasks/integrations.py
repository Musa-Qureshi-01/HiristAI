"""Celery tasks for Integration Hub incremental mailbox sync (TASK-09A)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from uuid import UUID

from celery import shared_task


def _ensure_api_on_path() -> None:
    api_root = Path(__file__).resolve().parents[4] / "apps" / "api"
    if str(api_root) not in sys.path:
        sys.path.insert(0, str(api_root))


@shared_task(name="hirest_workers.tasks.integrations.sync_connection_task")
def sync_connection_task(clerk_id: str, connection_id: str) -> dict:
    """Run bounded incremental mailbox synchronization for one connected account."""
    _ensure_api_on_path()
    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions
    from src.modules.integrations.application.integration_service import sync_connection

    engine = application_engine(database_url(os.environ))
    sessions = make_sessions(engine)
    try:
        with sessions.begin() as db:
            res = sync_connection(db, clerk_id, UUID(connection_id))
            return res.model_dump(mode="json")
    finally:
        engine.dispose()

