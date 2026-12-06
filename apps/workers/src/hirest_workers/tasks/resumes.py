"""Celery tasks for Resume Studio tailoring and Docling export verification."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from uuid import UUID

from celery import shared_task

logger = logging.getLogger(__name__)


def _ensure_api_on_path() -> None:
    api_root = Path(__file__).resolve().parents[4] / "apps" / "api"
    if str(api_root) not in sys.path:
        sys.path.insert(0, str(api_root))


@shared_task(name="hirest_workers.tasks.resumes.verify_exported_artifact")
def verify_exported_artifact(artifact_id: str) -> dict:
    """Re-parse an exported PDF/DOCX artifact with Docling to verify machine-readability."""
    _ensure_api_on_path()
    from hirest_documents import DocumentParsingService
    from hiristai_database.config import database_url
    from hiristai_database.engine import application_engine, make_sessions
    from hiristai_database.resume_models import DocumentArtifact
    from src.modules.resumes.application.resume_service import read_artifact_bytes

    engine = application_engine(database_url(os.environ))
    sessions = make_sessions(engine)
    try:
        with sessions.begin() as db:
            art = db.get(DocumentArtifact, UUID(artifact_id))
            if art is None:
                return {"status": "not_found"}
            raw = read_artifact_bytes(art)
            parser = DocumentParsingService(enable_ocr=False)
            doc = parser.parse_bytes(raw, filename=f"export.{art.format}")
            text = (doc.plain_text or "").strip()
            art.docling_verified = len(text) > 20
            art.docling_text_ratio = 1.0 if art.docling_verified else 0.0
            return {
                "status": "ok",
                "docling_verified": art.docling_verified,
                "chars_extracted": len(text),
            }
    finally:
        engine.dispose()
