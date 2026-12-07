"""Celery tasks for Calendar synchronization & reconciliation (TASK-09B)."""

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


@shared_task(name="hirest_workers.tasks.calendar_sync.sync_career_event_task")
def sync_career_event_task(clerk_id: str, event_id: str, connection_id: str, calendar_id: str = "primary") -> dict:
    """Synchronize an approved CareerEvent to a connected external calendar."""
    _ensure_api_on_path()
    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions
    from src.modules.calendar.application.calendar_service import sync_event_to_connection

    engine = application_engine(database_url(os.environ))
    sessions = make_sessions(engine)
    try:
        with sessions.begin() as db:
            return sync_event_to_connection(
                db,
                clerk_id,
                UUID(event_id),
                connection_id=UUID(connection_id),
                calendar_id=calendar_id,
                approved=True,
            )
    finally:
        engine.dispose()
