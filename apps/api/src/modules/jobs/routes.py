"""FastAPI routes for job search, detail, source registry, and verification."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from hiristai_database.job_models import Job, JobSource, JobSourceMapping
from sqlalchemy import asc, or_, select
from src.modules.user.auth import User, claims

from .ingestion import run_source_discovery, verify_job_availability
from .schemas import (
    DiscoveryRunView,
    JobDetailView,
    JobSearchResponse,
    JobSourceCreate,
    JobSourceProvenance,
    JobSourceView,
    JobSummaryView,
)
from .security import UnsafeUrlError, validate_outbound_url

router = APIRouter()


def require_admin(token: Annotated[dict, Depends(claims)]) -> dict:
    """Restrict source configuration and operational endpoints to authorized admins."""
    scopes = token.get("scope") or []
    if token.get("role") in {"admin", "operator"} or "admin:jobs" in scopes:
        return token
    raise HTTPException(403, "Administrator authorization is required.")


Admin = Annotated[dict, Depends(require_admin)]


def _to_summary(job: Job) -> JobSummaryView:
    return JobSummaryView(
        id=job.id,
        title=job.title,
        company_name=job.company_name,
        canonical_url=job.canonical_url,
        location_raw=job.location_raw,
        country=job.country,
        region=job.region,
        remote_type=job.remote_type,
        employment_type=job.employment_type,
        seniority=job.seniority,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_currency=job.salary_currency,
        skills=list(job.skills or []),
        status=job.status,
        verification_status=job.verification_status,
        ghost_risk_score=job.ghost_risk_score,
        posted_at=job.posted_at,
        first_seen_at=job.first_seen_at,
        last_seen_at=job.last_seen_at,
    )


@router.get("/jobs", response_model=JobSearchResponse)
def search_jobs(
    request: Request,
    user: User,
    q: str | None = Query(default=None, max_length=200),
    region: str | None = Query(default=None, max_length=64),
    remote_type: str | None = Query(default=None, max_length=24),
    seniority: str | None = Query(default=None, max_length=24),
    employment_type: str | None = Query(default=None, max_length=32),
    skill: str | None = Query(default=None, max_length=64),
    status: str = Query(default="active", max_length=24),
    sort: str = Query(default="newest", pattern="^(newest|posted_at|ghost_risk_asc)$"),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=20, ge=1, le=50),
):
    """Search the shared PostgreSQL job catalog with deterministic filters and pagination."""
    del user
    with request.app.state.sessions.begin() as db:
        stmt = select(Job).where(Job.status == status)
        if q and q.strip():
            term = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Job.title.ilike(term),
                    Job.company_name.ilike(term),
                    Job.description_text.ilike(term),
                )
            )
        if region:
            stmt = stmt.where(Job.region == region)
        if remote_type:
            stmt = stmt.where(Job.remote_type == remote_type)
        if seniority:
            stmt = stmt.where(Job.seniority == seniority)
        if employment_type:
            stmt = stmt.where(Job.employment_type == employment_type)

        rows = db.scalars(stmt).all()
        if skill and skill.strip():
            needle = skill.strip().lower()
            rows = [r for r in rows if any(needle in s.lower() for s in (r.skills or []))]

        if sort == "ghost_risk_asc":
            rows.sort(key=lambda r: (r.ghost_risk_score, r.last_seen_at), reverse=False)
        elif sort == "posted_at":
            rows.sort(key=lambda r: (r.posted_at or r.first_seen_at), reverse=True)
        else:
            rows.sort(key=lambda r: r.last_seen_at, reverse=True)

        total = len(rows)
        start = (page - 1) * page_size
        sliced = rows[start : start + page_size]
        return JobSearchResponse(
            items=[_to_summary(j) for j in sliced],
            total=total,
            page=page,
            page_size=page_size,
        )


@router.get("/jobs/{job_id}", response_model=JobDetailView)
def get_job_detail(request: Request, job_id: UUID, user: User):
    """Return full job intelligence, provenance, and explainable ghost-risk signals."""
    del user
    with request.app.state.sessions.begin() as db:
        job = db.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "Job not found.")
        mappings = db.scalars(
            select(JobSourceMapping).where(JobSourceMapping.job_id == job.id)
        ).all()
        summary = _to_summary(job)
        return JobDetailView(
            **summary.model_dump(),
            apply_url=job.apply_url,
            description_text=job.description_text,
            experience_min_years=job.experience_min_years,
            qualifications=list(job.qualifications or []),
            ghost_risk_signals=list(job.ghost_risk_signals or []),
            last_verified_at=job.last_verified_at,
            intelligence=job.intelligence,
            provenance=[
                JobSourceProvenance(
                    source_id=m.source_id,
                    external_id=m.external_id,
                    source_url=m.source_url,
                    first_seen_at=m.first_seen_at,
                    last_seen_at=m.last_seen_at,
                )
                for m in mappings
            ],
        )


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
