"""Candidate detail contract for the isolated offline JobSpy test app."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from ..providers.contracts import RawJobPosting
from ..verification.jobspy_pilot import offline_detail
from .schemas import JobApplyPathView, JobDetailView

router = APIRouter()


@router.get("/jobs/{job_id}", response_model=JobDetailView)
def offline_job_detail(request: Request, job_id: UUID):
    """Only fixture apps mount this router and provide offline sessions."""
    with request.app.state.offline_jobspy_sessions() as db:
        detail = offline_detail(db, job_id, now=datetime.now(UTC))
        if detail is None:
            raise HTTPException(404, "Job not found.")
        _, (row, verified_check), selected = detail
        posting = RawJobPosting.model_validate(verified_check.evidence["verified_posting"])
        path_view = None
        if selected:
            path, source = selected
            path_view = JobApplyPathView(
                job_id=job_id, path_id=path.id, source_observation_id=source.id,
                source_board=source.board, destination_label=path.destination_label,
                url=path.url, verified_at=path.verified_at.replace(tzinfo=path.verified_at.tzinfo or UTC),
            )
        return JobDetailView(
            id=job_id, title=posting.title, company_name=posting.company_name,
            canonical_url=posting.source_url, location_raw=posting.location_raw,
            country="India", region="india", remote_type=posting.remote_hint or "unknown",
            employment_type=posting.employment_type_hint or "unknown",
            seniority="unknown", salary_min=posting.salary_min, salary_max=posting.salary_max,
            salary_currency=posting.salary_currency, status="active", verification_status="verified",
            skills=[], ghost_risk_score=0, posted_at=posting.posted_at,
            first_seen_at=row.first_seen_at, last_seen_at=row.last_seen_at,
            apply_url=path_view.url if path_view else None, application_path_managed=True,
            application_path=path_view, description_text=posting.description_html_or_text,
            experience_min_years=None, qualifications=[], ghost_risk_signals=[],
            last_verified_at=verified_check.checked_at, intelligence=None, provenance=[],
        )
