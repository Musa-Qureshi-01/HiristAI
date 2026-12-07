"""Celery tasks for Application Tracker & Response Intelligence consumption (TASK-09B)."""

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


@shared_task(name="hirest_workers.tasks.tracking.consume_response_event_task")
def consume_response_event_task(classification_id: str) -> dict:
    """Idempotently update tracker & propose interviews/assessments from a classified response."""
    _ensure_api_on_path()
    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions
    from src.modules.tracking.application.tracking_service import consume_linked_response

    engine = application_engine(database_url(os.environ))
    sessions = make_sessions(engine)
    try:
        with sessions.begin() as db:
            outcome = consume_linked_response(db, classification_id=UUID(classification_id))
            return {"status": outcome, "classification_id": classification_id}
    finally:
        engine.dispose()
