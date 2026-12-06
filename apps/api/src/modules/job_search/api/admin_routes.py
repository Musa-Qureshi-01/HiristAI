"""FastAPI routes for job search, detail, source registry, and verification."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from hiristai_database.job_models import Job, JobSource
from sqlalchemy import asc, select
from src.modules.user.auth import claims

from .. import run_source_discovery, verify_job_availability
from .schemas import (
    DiscoveryRunView,
    JobSourceCreate,
    JobSourceView,
)
from ..security import UnsafeUrlError, validate_outbound_url

router = APIRouter()


def require_admin(token: Annotated[dict, Depends(claims)]) -> dict:
    """Restrict source configuration and operational endpoints to authorized admins."""
    scopes = token.get("scope") or []
    if token.get("role") in {"admin", "operator"} or "admin:jobs" in scopes:
        return token
    raise HTTPException(403, "Administrator authorization is required.")


Admin = Annotated[dict, Depends(require_admin)]


@router.get("/sources", response_model=list[JobSourceView])
def list_sources(request: Request, admin: Admin):
    """List configured job discovery sources and circuit-breaker health."""
    del admin
    with request.app.state.sessions.begin() as db:
        sources = db.scalars(select(JobSource).order_by(asc(JobSource.name))).all()
        return [
            JobSourceView(
                id=s.id,
                name=s.name,
                provider_type=s.provider_type,
                board_token_or_url=s.board_token_or_url,
                region=s.region,
                enabled=s.enabled,
                rate_limit_rpm=s.rate_limit_rpm,
                health_status=s.health_status,
                consecutive_failures=s.consecutive_failures,
                last_success_at=s.last_success_at,
                last_error=s.last_error,
            )
            for s in sources
        ]


@router.post("/sources", response_model=JobSourceView, status_code=201)
def create_source(request: Request, payload: JobSourceCreate, admin: Admin):
    """Register a permitted job source (admin-only, SSRF-validated if URL)."""
    del admin
    if payload.board_token_or_url.startswith(("http://", "https://")):
        try:
            validate_outbound_url(payload.board_token_or_url)
        except UnsafeUrlError as exc:
            raise HTTPException(422, str(exc)) from exc

    with request.app.state.sessions.begin() as db:
        existing = db.scalar(select(JobSource).where(JobSource.name == payload.name))
        if existing is not None:
            raise HTTPException(409, "A job source with this name already exists.")
        source = JobSource(
            name=payload.name,
            provider_type=payload.provider_type,
            board_token_or_url=payload.board_token_or_url,
            region=payload.region,
            rate_limit_rpm=payload.rate_limit_rpm,
            enabled=payload.enabled,
            config=payload.config,
        )
        db.add(source)
        db.flush()
        return JobSourceView(
            id=source.id,
            name=source.name,
            provider_type=source.provider_type,
            board_token_or_url=source.board_token_or_url,
            region=source.region,
            enabled=source.enabled,
            rate_limit_rpm=source.rate_limit_rpm,
            health_status=source.health_status,
            consecutive_failures=source.consecutive_failures,
            last_success_at=source.last_success_at,
            last_error=source.last_error,
        )


@router.post("/sources/{source_id}/discover", response_model=DiscoveryRunView)
def trigger_source_discovery(request: Request, source_id: UUID, admin: Admin):
    """Run synchronous discovery for a source (admin-only)."""
    del admin
    with request.app.state.sessions.begin() as db:
        source = db.get(JobSource, source_id)
        if source is None:
            raise HTTPException(404, "Job source not found.")
        run = run_source_discovery(db, source)
        return DiscoveryRunView(
            id=run.id,
            source_id=run.source_id,
            status=run.status,
            started_at=run.started_at,
            finished_at=run.finished_at,
            jobs_fetched=run.jobs_fetched,
            jobs_created=run.jobs_created,
            jobs_updated=run.jobs_updated,
            jobs_deduped=run.jobs_deduped,
            duration_ms=run.duration_ms,
            error_message=run.error_message,
        )


@router.post("/jobs/{job_id}/verify")
def verify_job_endpoint(request: Request, job_id: UUID, admin: Admin):
    """Trigger availability verification for a specific job (admin-only)."""
    del admin
    with request.app.state.sessions.begin() as db:
        job = db.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "Job not found.")
        log = verify_job_availability(db, job)
        return {
            "job_id": str(job.id),
            "status": job.status,
            "verification_status": job.verification_status,
            "outcome": log.outcome,
            "http_status": log.http_status,
        }
