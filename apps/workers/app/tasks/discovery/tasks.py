"""Discovery Celery tasks — job scraping, processing, and AI matching."""
from __future__ import annotations

import httpx
import structlog

from app.celery_app import celery_app
from app.config import settings
from app.task_base import BaseTask

logger = structlog.get_logger(__name__)


@celery_app.task(base=BaseTask, name="discovery.scrape_job_sources", bind=True)
def scrape_job_sources(
    self,
    source: str,
    query: str,
    location: str | None = None,
) -> dict:
    """
    Trigger a scrape of job listings from a given source (e.g. LinkedIn, Indeed).

    Delegates to the browser-automation microservice which runs Playwright.

    Args:
        source:   Source identifier, e.g. "linkedin", "indeed", "glassdoor".
        query:    Search query / job title.
        location: Optional location filter.

    Returns:
        dict with keys: source, jobs_found, session_id
    """
    log = logger.bind(task_id=self.request.id, source=source, query=query)
    log.info("discovery.scrape_job_sources.started")

    try:
        payload = {"source": source, "query": query, "location": location}
        with httpx.Client(base_url=settings.BROWSER_AUTOMATION_URL, timeout=120) as client:
            resp = client.post("/scrape/jobs", json=payload)
            resp.raise_for_status()
            data = resp.json()

        # Fan out: enqueue a processing task for each job found
        for job in data.get("jobs", []):
            process_job_listing.delay(job)

        log.info("discovery.scrape_job_sources.done", jobs_found=len(data.get("jobs", [])))
        return {
            "source": source,
            "jobs_found": len(data.get("jobs", [])),
            "session_id": data.get("session_id"),
        }
    except httpx.HTTPError as exc:
        log.warning("discovery.scrape_job_sources.http_error", exc=str(exc))
        self.retry_with_backoff(exc)


@celery_app.task(base=BaseTask, name="discovery.process_job_listing", bind=True)
def process_job_listing(self, job_data: dict) -> dict:
    """
    Validate, enrich, and persist a scraped job listing.

    Args:
        job_data: Raw job dict from the scraper (title, url, company, description, …).

    Returns:
        dict with keys: job_id, status
    """
    log = logger.bind(task_id=self.request.id, url=job_data.get("url"))
    log.info("discovery.process_job_listing.started")

    try:
        with httpx.Client(base_url=settings.API_BASE_URL, timeout=30) as client:
            resp = client.post("/internal/jobs", json=job_data)
            resp.raise_for_status()
            result = resp.json()

        log.info("discovery.process_job_listing.done", job_id=result.get("id"))
        return {"job_id": result.get("id"), "status": "created"}
    except httpx.HTTPError as exc:
        log.warning("discovery.process_job_listing.http_error", exc=str(exc))
        self.retry_with_backoff(exc)


@celery_app.task(base=BaseTask, name="discovery.match_jobs_for_user", bind=True)
def match_jobs_for_user(self, user_id: str) -> dict:
    """
    Run AI-powered job matching for a specific user against recently discovered jobs.

    Args:
        user_id: UUID of the user to run matching for.

    Returns:
        dict with keys: user_id, matches_found
    """
    log = logger.bind(task_id=self.request.id, user_id=user_id)
    log.info("discovery.match_jobs_for_user.started")

    try:
        with httpx.Client(base_url=settings.API_BASE_URL, timeout=60) as client:
            resp = client.post(f"/internal/users/{user_id}/match-jobs")
            resp.raise_for_status()
            result = resp.json()

        matches = result.get("matches", [])
        log.info("discovery.match_jobs_for_user.done", matches_found=len(matches))
        return {"user_id": user_id, "matches_found": len(matches)}
    except httpx.HTTPError as exc:
        log.warning("discovery.match_jobs_for_user.http_error", exc=str(exc))
        self.retry_with_backoff(exc)
