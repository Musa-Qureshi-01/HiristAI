"""Authenticated job search and detail endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from hiristai_database.job_models import Job
from sqlalchemy import select
from src.modules.user.auth import User

from ..catalog import jobspy, queries, remote_feeds
from ..discovery.jobspy_technical import technical_degree_requirement
from ..providers.contracts import RawJobPosting
from ..security import sanitize_external_html
from .schemas import (
    JobApplyPathView,
    JobDetailView,
    JobSearchResponse,
    JobSourceProvenance,
    JobSummaryView,
    MetadataJobView,
)

router = APIRouter()


def _remote_detail(observation) -> JobDetailView:
    posting = RawJobPosting.model_validate(observation.payload)
    description = sanitize_external_html(posting.description_html_or_text)
    return JobDetailView(
        id=observation.id, title=posting.title, company_name=posting.company_name,
        canonical_url=posting.source_url, location_raw=posting.location_raw,
        country="India", region="india", remote_type="remote",
        employment_type=posting.employment_type_hint or "unknown", seniority="unknown",
        salary_min=posting.salary_min, salary_max=posting.salary_max, salary_currency=posting.salary_currency,
        skills=[], status="active", verification_status="unverified", ghost_risk_score=0,
        posted_at=posting.posted_at, first_seen_at=observation.first_seen_at, last_seen_at=observation.last_seen_at,
        source_remote=observation.source_id, source_attribution=posting.raw_metadata["source_attribution"],
        external_apply_url=posting.apply_url, apply_url=posting.apply_url, application_path_managed=True,
        excerpt=" ".join(description.split())[:240], description_text=description,
        experience_min_years=None, qualifications=[], ghost_risk_signals=[],
        last_verified_at=None, intelligence=None, provenance=[],
    )


def _board_detail(row) -> JobDetailView:
    opening, path, observation, check = row
    posting = RawJobPosting.model_validate(
        check.evidence["verified_posting"] if check else observation.payload,
    )
    description = sanitize_external_html(posting.description_html_or_text)
    return JobDetailView(
        id=opening.id if opening else observation.id, title=posting.title,
        company_name=posting.company_name,
        canonical_url=(posting.source_url if check else jobspy.original_listing_url(
            observation.board, posting.source_url,
        )),
        location_raw=posting.location_raw, country="India",
        region="india", remote_type=posting.remote_hint or "unknown",
        employment_type=posting.employment_type_hint or "unknown", seniority="unknown",
        salary_min=posting.salary_min, salary_max=posting.salary_max, salary_currency=posting.salary_currency,
        skills=[], status="active", verification_status="verified" if check else "unverified",
        ghost_risk_score=0,
        posted_at=posting.posted_at, first_seen_at=observation.first_seen_at,
        last_seen_at=observation.last_seen_at, source_board=observation.board,
        degree_requirement=technical_degree_requirement(posting) or "unknown",
        excerpt=" ".join(description.split())[:240], description_text=description,
        apply_url=path.url if path else None, application_path_managed=True,
        application_path=JobApplyPathView(
            job_id=opening.id, path_id=path.id, source_observation_id=observation.id,
            source_board=observation.board, destination_label=path.destination_label,
            url=path.url, verified_at=path.verified_at,
        ) if path else None,
        experience_min_years=None, qualifications=[], ghost_risk_signals=[],
        last_verified_at=check.checked_at if check else None, intelligence=None, provenance=[],
    )


def _to_summary(job: Job, score: float | None = None) -> JobSummaryView:
    return JobSummaryView(
        id=job.id,
        excerpt=" ".join((job.description_text or "")[:350].split())[:240],
        match_score=score,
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


def _metadata_view(job: Job) -> MetadataJobView:
    return MetadataJobView(
        metadata_only=True, id=job.id, title=job.title, company_name=job.company_name,
        location_raw=job.location_raw, apply_url=job.apply_url,
    )


@router.get("/jobs", response_model=JobSearchResponse)
def search_jobs(
    request: Request,
    user: User,
    role: Annotated[list[str] | None, Query()] = None,
    q: str | None = Query(default=None, max_length=200),
    region: str | None = Query(default=None, max_length=64),
    remote_type: str | None = Query(default=None, max_length=24),
    seniority: str | None = Query(default=None, max_length=24),
    employment_type: str | None = Query(default=None, max_length=32),
    skill: str | None = Query(default=None, max_length=64),
    status: str = Query(default="active", max_length=24),
    sort: str = Query(
        default="newest", pattern="^(newest|posted_at|match|ghost_risk_asc)$"
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    source: Literal["catalog", "jobspy", "remote_feeds"] = "catalog",
):
    """Search the shared PostgreSQL job catalog with deterministic filters and pagination."""
    roles = [r.strip() for r in role or [] if r.strip()]
    if any(len(r) > 200 for r in roles):
        raise HTTPException(422, "Role is too long.")
    with request.app.state.sessions.begin() as db:
        if source == "remote_feeds":
            rows, total = [], 0
            if remote_feeds.candidate_publication_enabled():
                rows, total = remote_feeds.search_candidates(
                    db, datetime.now(UTC), q=q, roles=roles, region=region, remote_type=remote_type,
                    employment_type=employment_type, seniority=seniority, skill=skill, status=status,
                    sort=sort, page=page, page_size=page_size,
                )
            return JobSearchResponse(items=[_remote_detail(row) for row in rows], total=total,
                                     page=page, page_size=page_size)
        if source == "jobspy":
            rows, total = [], 0
            if jobspy.publication_enabled():
                rows, total = jobspy.search(
                    db, datetime.now(UTC), q=q, roles=roles, region=region,
                    remote_type=remote_type, employment_type=employment_type,
                    seniority=seniority, skill=skill, status=status, sort=sort,
                    page=page, page_size=page_size,
                )
            return JobSearchResponse(
                items=[_board_detail(row) for row in rows], total=total,
                page=page, page_size=page_size,
            )
        sliced, total = queries.search_jobs(
            db,
            q=q,
            region=region,
            remote_type=remote_type,
            seniority=seniority,
            employment_type=employment_type,
            skill=skill,
            status=status,
            sort=sort,
            page=page,
            page_size=page_size,
            clerk_id=user.user_id,
            roles=roles,
        )
        return JobSearchResponse(
            items=[_metadata_view(job) if restricted else _to_summary(job, score)
                   for job, score, restricted in sliced],
            total=total,
            page=page,
            page_size=page_size,
        )


@router.get("/jobs/titles", response_model=list[str])
def suggest_titles(
    request: Request, user: User, q: str = Query(default="", max_length=200)
):
    with request.app.state.sessions.begin() as db:
        stmt = select(Job.title).where(
            Job.status == "active",
            queries.candidate_visible(),
            Job.title.icontains(q.strip(), autoescape=True),
        )
        return list(db.scalars(stmt.distinct().order_by(Job.title).limit(12)))


@router.get("/jobs/{job_id}", response_model=MetadataJobView | JobDetailView)
def get_job_detail(request: Request, job_id: UUID, user: User):
    """Return full job intelligence, provenance, and explainable ghost-risk signals."""
    del user
    with request.app.state.sessions.begin() as db:
        result = queries.get_job_detail(db, job_id)
        if result is None:
            if jobspy.publication_enabled():
                stmt, listing_id, _ = jobspy.candidate_listings(datetime.now(UTC))
                board_row = db.execute(stmt.where(listing_id == job_id)).first()
                if board_row:
                    return _board_detail(board_row)
            if remote_feeds.candidate_publication_enabled():
                from hiristai_database.remote_feed_models import RemoteFeedObservation

                row = db.scalar(remote_feeds.candidate_rows(datetime.now(UTC)).where(RemoteFeedObservation.id == job_id))
                if row is not None:
                    return _remote_detail(row)
            raise HTTPException(404, "Job not found.")
        job, mappings, metadata_only = result
        if metadata_only:
            return _metadata_view(job)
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
