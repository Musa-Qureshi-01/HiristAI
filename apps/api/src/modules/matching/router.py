"""Thin FastAPI router for Candidate Context & Personalized Matching APIs."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from src.modules.matching import repository as repo
from src.modules.matching import service
from src.modules.matching.schemas import (
    CandidateContextView,
    CandidateEvidencePatch,
    CandidateEvidenceView,
    CandidatePreferencesPatch,
    FeedbackCreate,
    MatchDetailView,
    MatchingRunView,
    RecommendationFeedResponse,
    SkillGapItem,
)
from src.modules.user.auth import User

router = APIRouter()


@router.get("/context", response_model=CandidateContextView)
def read_candidate_context(request: Request, user: User):
    with request.app.state.sessions.begin() as db:
        return service.get_context_view(db, user.user_id)


@router.patch("/preferences", response_model=CandidateContextView)
def patch_candidate_preferences(
    request: Request, payload: CandidatePreferencesPatch, user: User
):
    with request.app.state.sessions.begin() as db:
        return service.update_preferences(db, user.user_id, payload)


@router.patch("/evidence/{evidence_id}", response_model=CandidateEvidenceView)
def patch_candidate_evidence(
    request: Request, evidence_id: UUID, payload: CandidateEvidencePatch, user: User
):
    with request.app.state.sessions.begin() as db:
        return service.update_evidence_item(db, user.user_id, evidence_id, payload)


@router.post("/context/refresh", response_model=MatchingRunView, status_code=202)
def refresh_candidate_context(request: Request, user: User):
    with request.app.state.sessions.begin() as db:
        return service.enqueue_refresh_run(db, user.user_id)


@router.get("/recommendations", response_model=RecommendationFeedResponse)
def read_recommendations(
    request: Request,
    user: User,
    bucket: str | None = Query(default=None, pattern="^(recommended|best_match|recent|remote)$"),
    status: str | None = Query(default=None, pattern="^(active|saved|dismissed|unavailable)$"),
    q: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1, le=200),
    page_size: int = Query(default=20, ge=1, le=50),
):
    with request.app.state.sessions.begin() as db:
        return service.get_recommendations_feed(
            db, user.user_id, bucket=bucket, status=status, q=q, page=page, page_size=page_size
        )


@router.get("/recommendations/{job_id}", response_model=MatchDetailView)
def read_match_detail(request: Request, job_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        return service.get_match_detail(db, user.user_id, job_id, force_ai=False)


@router.post("/recommendations/{job_id}/evaluate", response_model=MatchDetailView)
def evaluate_job_match(request: Request, job_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        return service.get_match_detail(db, user.user_id, job_id, force_ai=True)


@router.post("/refresh", response_model=MatchingRunView)
def trigger_matching_refresh(
    request: Request,
    user: User,
    use_ai: bool = Query(default=False),
):
    with request.app.state.sessions.begin() as db:
        return service.run_matching_for_user(db, user.user_id, use_ai=use_ai)


@router.get("/runs/{run_id}", response_model=MatchingRunView)
def read_matching_run(request: Request, run_id: UUID, user: User):
    with request.app.state.sessions.begin() as db:
        profile = repo.get_profile_by_clerk_id(db, user.user_id)
        if profile is None:
            raise HTTPException(404, "Matching run not found.")
        run = repo.get_matching_run(db, run_id, profile.id)
        if run is None:
            raise HTTPException(404, "Matching run not found.")
        return MatchingRunView(
            id=run.id,
            status=run.status,
            candidates_evaluated=run.candidates_evaluated,
            recommendations_written=run.recommendations_written,
            ai_used=run.ai_used,
            duration_ms=run.duration_ms,
            error_message=run.error_message,
        )


@router.post("/feedback")
def post_matching_feedback(request: Request, payload: FeedbackCreate, user: User):
    with request.app.state.sessions.begin() as db:
        return service.submit_feedback(db, user.user_id, payload)


@router.get("/skill-gaps", response_model=list[SkillGapItem])
def read_skill_gaps(request: Request, user: User):
    with request.app.state.sessions.begin() as db:
        return service.get_skill_gaps(db, user.user_id)
