"""AI-powered Celery tasks — resume tailoring, cover letters, job analysis."""
from __future__ import annotations

import httpx
import structlog

from app.celery_app import celery_app
from app.config import settings
from app.task_base import BaseTask

logger = structlog.get_logger(__name__)


@celery_app.task(base=BaseTask, name="ai.generate_resume_tailoring", bind=True)
def generate_resume_tailoring(self, user_id: str, job_id: str) -> dict:
    """
    Use an LLM to tailor the user's resume to a specific job description.

    Args:
        user_id: UUID of the user whose resume to tailor.
        job_id:  UUID of the target job listing.

    Returns:
        dict with keys: tailoring_id, status
    """
    log = logger.bind(task_id=self.request.id, user_id=user_id, job_id=job_id)
    log.info("ai.generate_resume_tailoring.started")

    try:
        payload = {"user_id": user_id, "job_id": job_id}
        with httpx.Client(base_url=settings.API_BASE_URL, timeout=120) as client:
            resp = client.post("/internal/ai/tailor-resume", json=payload)
            resp.raise_for_status()
            result = resp.json()

        log.info("ai.generate_resume_tailoring.done", tailoring_id=result.get("id"))
        return {"tailoring_id": result.get("id"), "status": "completed"}
    except httpx.HTTPError as exc:
        log.warning("ai.generate_resume_tailoring.error", exc=str(exc))
        self.retry_with_backoff(exc)


@celery_app.task(base=BaseTask, name="ai.generate_cover_letter", bind=True)
def generate_cover_letter(self, user_id: str, job_id: str) -> dict:
    """
    Generate a personalised cover letter for a user/job pair via LLM.

    Args:
        user_id: UUID of the user.
        job_id:  UUID of the target job listing.

    Returns:
        dict with keys: cover_letter_id, status
    """
    log = logger.bind(task_id=self.request.id, user_id=user_id, job_id=job_id)
    log.info("ai.generate_cover_letter.started")

    try:
        payload = {"user_id": user_id, "job_id": job_id}
        with httpx.Client(base_url=settings.API_BASE_URL, timeout=120) as client:
            resp = client.post("/internal/ai/cover-letter", json=payload)
            resp.raise_for_status()
            result = resp.json()

        log.info("ai.generate_cover_letter.done", cover_letter_id=result.get("id"))
        return {"cover_letter_id": result.get("id"), "status": "completed"}
    except httpx.HTTPError as exc:
        log.warning("ai.generate_cover_letter.error", exc=str(exc))
        self.retry_with_backoff(exc)


@celery_app.task(base=BaseTask, name="ai.analyze_job_description", bind=True)
def analyze_job_description(self, job_id: str) -> dict:
    """
    Extract structured information from a job description using an LLM.

    Extracted fields: required skills, experience level, salary range (if present),
    tech stack, company culture signals.

    Args:
        job_id: UUID of the job listing to analyse.

    Returns:
        dict with keys: job_id, analysis_id, status
    """
    log = logger.bind(task_id=self.request.id, job_id=job_id)
    log.info("ai.analyze_job_description.started")

    try:
        with httpx.Client(base_url=settings.API_BASE_URL, timeout=90) as client:
            resp = client.post(f"/internal/ai/analyze-job/{job_id}")
            resp.raise_for_status()
            result = resp.json()

        log.info("ai.analyze_job_description.done", analysis_id=result.get("id"))
        return {"job_id": job_id, "analysis_id": result.get("id"), "status": "completed"}
    except httpx.HTTPError as exc:
        log.warning("ai.analyze_job_description.error", exc=str(exc))
        self.retry_with_backoff(exc)
