"""SQLAlchemy repository for Candidate Context, Evaluations, and Recommendations."""

from __future__ import annotations

from uuid import UUID

from hiristai_database.job_models import Job, metadata_only_job
from hiristai_database.matching_models import (
    CandidateContextVersion,
    CandidateEmbedding,
    CandidateEvidence,
    CandidatePreferences,
    JobEmbedding,
    MatchEvaluation,
    MatchingRun,
    Recommendation,
    RecommendationFeedback,
)
from hiristai_database.models import Profile, ResumeParse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session


def get_profile_by_clerk_id(db: Session, clerk_id: str) -> Profile | None:
    return db.scalar(select(Profile).where(Profile.clerk_id == clerk_id))


def get_or_create_preferences(db: Session, profile: Profile) -> CandidatePreferences:
    prefs = db.get(CandidatePreferences, profile.id)
    if prefs is not None:
        return prefs
    raw = profile.preferences or {}
    prefs = CandidatePreferences(
        profile_id=profile.id,
        target_roles=list(raw.get("target_roles") or []),
        industries=[],
        preferred_locations=list(raw.get("cities") or []),
        preferred_countries=[raw["remote_country"]] if raw.get("remote_country") else [],
        preferred_seniorities=[],
        preferred_employment_types=[],
        work_modes=[m.lower() for m in (raw.get("arrangements") or [])],
        open_to_relocation=bool(raw.get("open_to_relocation", False)),
        excluded_companies=[],
        mandatory_constraints={},
    )
    db.add(prefs)
    db.flush()
    return prefs


def list_evidence(db: Session, profile_id: UUID, *, include_removed: bool = False) -> list[CandidateEvidence]:
    stmt = select(CandidateEvidence).where(CandidateEvidence.profile_id == profile_id)
    if not include_removed:
        stmt = stmt.where(CandidateEvidence.removed.is_(False))
    return list(db.scalars(stmt.order_by(CandidateEvidence.created_at.asc())).all())


def get_latest_context_version(db: Session, profile_id: UUID) -> CandidateContextVersion | None:
    return db.scalar(
        select(CandidateContextVersion)
        .where(CandidateContextVersion.profile_id == profile_id)
        .order_by(desc(CandidateContextVersion.version))
    )


def get_latest_resume_parse(db: Session, profile: Profile) -> ResumeParse | None:
    if not profile.resume_id:
        return None
    return db.get(ResumeParse, profile.resume_id)


def mark_recommendations_stale(db: Session, profile_id: UUID) -> None:
    recs = db.scalars(select(Recommendation).where(Recommendation.profile_id == profile_id)).all()
    for rec in recs:
        rec.stale = True


def list_active_jobs(db: Session, *, limit: int = 300) -> list[Job]:
    return list(
        db.scalars(
            select(Job).where(Job.status == "active", ~metadata_only_job()).order_by(desc(Job.last_seen_at)).limit(limit)
        ).all()
    )


def get_cached_evaluation(
    db: Session,
    *,
    profile_id: UUID,
    context_version_id: UUID,
    job_id: UUID,
    job_content_hash: str,
    policy_version: str,
    prompt_version: str,
) -> MatchEvaluation | None:
    return db.scalar(
        select(MatchEvaluation).where(
            MatchEvaluation.profile_id == profile_id,
            MatchEvaluation.context_version_id == context_version_id,
            MatchEvaluation.job_id == job_id,
            MatchEvaluation.job_content_hash == job_content_hash,
            MatchEvaluation.policy_version == policy_version,
            MatchEvaluation.prompt_version == prompt_version,
        )
    )


def list_recommendations_with_jobs(
    db: Session,
    *,
    profile_id: UUID,
    bucket: str | None = None,
    status: str | None = None,
) -> list[tuple[Recommendation, Job, MatchEvaluation]]:
    stmt = (
        select(Recommendation, Job, MatchEvaluation)
        .join(Job, Recommendation.job_id == Job.id)
        .join(MatchEvaluation, Recommendation.evaluation_id == MatchEvaluation.id)
        .where(Recommendation.profile_id == profile_id, ~metadata_only_job())
    )
    if status:
        stmt = stmt.where(Recommendation.status == status)
    else:
        stmt = stmt.where(Recommendation.status != "dismissed")
    if bucket == "remote":
        stmt = stmt.where(Job.remote_type == "remote")
    elif bucket == "best_match":
        stmt = stmt.where(Recommendation.rank_score >= 0.5)

    if bucket == "recent":
        stmt = stmt.order_by(desc(Job.posted_at), desc(Job.first_seen_at))
    else:
        stmt = stmt.order_by(desc(Recommendation.rank_score))

    return list(db.execute(stmt).all())


def get_feedback_map(db: Session, profile_id: UUID) -> dict[UUID, float]:
    rows = db.scalars(
        select(RecommendationFeedback).where(RecommendationFeedback.profile_id == profile_id)
    ).all()
    adjustments: dict[UUID, float] = {}
    for row in rows:
        if row.action == "save":
            adjustments[row.job_id] = 0.04
        elif row.action == "dismiss":
            adjustments[row.job_id] = -0.08
        elif row.action == "rate" and row.rating is not None:
            adjustments[row.job_id] = (row.rating - 3) * 0.02
    return adjustments


def get_candidate_embedding(db: Session, profile_id: UUID) -> CandidateEmbedding | None:
    return db.get(CandidateEmbedding, profile_id)


def get_job_embeddings_map(db: Session, job_ids: list[UUID]) -> dict[UUID, JobEmbedding]:
    if not job_ids:
        return {}
    rows = db.scalars(select(JobEmbedding).where(JobEmbedding.job_id.in_(job_ids))).all()
    return {row.job_id: row for row in rows}


def get_pgvector_similarity_scores(
    db: Session,
    candidate_vector: list[float],
    job_ids: list[UUID],
    *,
    limit: int = 100,
) -> dict[UUID, float]:
    """Compute cosine similarity via PostgreSQL pgvector `<=>` operator; returns {} on SQLite."""
    if not job_ids or not candidate_vector:
        return {}
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return {}
    vec_literal = "[" + ",".join(f"{float(v):.8f}" for v in candidate_vector) + "]"
    dist_expr = JobEmbedding.embedding.cosine_distance(vec_literal)
    rows = db.execute(
        select(JobEmbedding.job_id, (1.0 - dist_expr).label("similarity"))
        .where(JobEmbedding.job_id.in_(job_ids))
        .order_by(dist_expr)
        .limit(limit)
    ).all()
    return {job_id: max(0.0, min(1.0, float(sim))) for job_id, sim in rows if sim is not None}


def get_matching_run(db: Session, run_id: UUID, profile_id: UUID) -> MatchingRun | None:
    return db.scalar(
        select(MatchingRun).where(MatchingRun.id == run_id, MatchingRun.profile_id == profile_id)
    )
