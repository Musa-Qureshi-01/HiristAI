"""Verify listing availability and record the result."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
from hiristai_database.job_models import Job, JobVerificationLog
from sqlalchemy.orm import Session

from ..security import UnsafeUrlError, safe_http_get
from .ghost_signals import compute_ghost_risk_signals


def verify_job_availability(
    db: Session,
    job: Job,
    *,
    client: httpx.Client | None = None,
) -> JobVerificationLog:
    """Verify job URL availability; never close a job on transient network/5xx errors."""
    now = datetime.now(UTC)
    http_status: int | None = None
    outcome = "unreachable"
    detail = ""

    try:
        response = safe_http_get(job.canonical_url, client=client)
        http_status = response.status_code
        if http_status in {404, 410}:
            outcome = "expired"
            job.status = "expired"
            job.verification_status = "expired"
            detail = f"Source returned HTTP {http_status}."
        elif 200 <= http_status < 400:
            outcome = "active"
            job.status = "active"
            job.verification_status = "verified"
            job.last_verified_at = now
        else:
            outcome = "unreachable"
            job.verification_status = "failed"
            detail = f"Transient HTTP {http_status}; keeping existing job status."
    except (httpx.HTTPError, UnsafeUrlError, RuntimeError, ValueError, TimeoutError, OSError) as exc:
        outcome = "unreachable"
        job.verification_status = "failed"
        detail = f"{type(exc).__name__}: {exc}"

    score, signals = compute_ghost_risk_signals(
        posted_at=job.posted_at,
        first_seen_at=job.first_seen_at,
        last_verified_at=job.last_verified_at,
        description_text=job.description_text,
        now=now,
    )
    job.ghost_risk_score = score
    job.ghost_risk_signals = signals

    log = JobVerificationLog(
        job_id=job.id,
        checked_at=now,
        http_status=http_status,
        outcome=outcome,
        detail=detail or None,
    )
    db.add(log)
    db.flush()
    return log
