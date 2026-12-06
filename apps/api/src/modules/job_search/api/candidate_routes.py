"""Authenticated job search and detail endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from hiristai_database.job_models import Job
from src.modules.user.auth import User

from ..catalog import queries
from .schemas import JobDetailView, JobSearchResponse, JobSourceProvenance, JobSummaryView

router = APIRouter()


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
        sliced, total = queries.search_jobs(
            db, q=q, region=region, remote_type=remote_type, seniority=seniority,
            employment_type=employment_type, skill=skill, status=status, sort=sort,
            page=page, page_size=page_size,
        )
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
        result = queries.get_job_detail(db, job_id)
        if result is None:
            raise HTTPException(404, "Job not found.")
        job, mappings = result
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
